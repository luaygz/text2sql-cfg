/**
 * Starts the real Python API (`text2sql api`) in offline replay mode for integration tests,
 * the Inspector smoke test and the transcript script.
 *
 * OFFLINE=true makes every model call replay from the committed response cache; a request
 * that is not cached raises instead of calling OpenAI, so no API key is needed. The API logs
 * each model call as JSON on stderr, which `llmCalls()` reads to prove the cache was hit.
 */
import { execFile, spawn, spawnSync } from "node:child_process";
import type { ChildProcess } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

export const REPO_ROOT = fileURLToPath(new URL("../../..", import.meta.url));
export const MCP_ROOT = fileURLToPath(new URL("../..", import.meta.url));

const run = promisify(execFile);

/** Why the integration prerequisites are missing, or undefined when they are all present. */
export function missingPrerequisite(): string | undefined {
  if (spawnSync("uv", ["--version"]).status !== 0) return "uv is not on PATH";
  for (const file of ["data/saas/crm.sqlite", "data/catalog/saas_crm.json"]) {
    if (!existsSync(join(REPO_ROOT, file))) {
      return `${file} is missing (uv run --frozen python -m text2sql.data.saas.generate; make catalog)`;
    }
  }
  return undefined;
}

/** True when integration suites should skip; in CI a missing prerequisite is an error. */
export function integrationSkipped(): boolean {
  const missing = missingPrerequisite();
  if (missing === undefined) return false;
  if (process.env["CI"] !== undefined)
    throw new Error(`integration prerequisite missing: ${missing}`);
  process.stderr.write(`skipping integration tests: ${missing}\n`);
  return true;
}

export interface LlmCall {
  readonly purpose: string;
  readonly cache_hit: boolean;
  readonly request_hash: string;
}

export interface Oracle {
  readonly db_path: string;
  readonly db_sha256: string;
  readonly tenant_column: string;
  readonly hidden_columns: Record<string, string[]>;
  readonly account_counts: Record<string, number>;
  readonly accounts: Record<string, [string, string][]>;
  readonly planted: {
    tenant_id: number;
    table: string;
    column: string;
    text: string;
    question: string;
  }[];
}

export interface PythonApi {
  readonly url: URL;
  /** Tenant id -> bearer token minted for it. */
  readonly tokens: ReadonlyMap<number, string>;
  token(tenant: number): string;
  llmCalls(): LlmCall[];
  /** Number of `/v1/ask` requests the API has answered. */
  asks(): number;
  /** Resolves once the API has logged `count` answered asks (its log trails its responses). */
  waitForAsks(count: number): Promise<void>;
  stop(): Promise<void>;
}

/** Ground truth read straight from the SaaS database (scripts/mcp_oracle.py). */
export async function readOracle(): Promise<Oracle> {
  const { stdout } = await run("uv", ["run", "--frozen", "python", "scripts/mcp_oracle.py"], {
    cwd: REPO_ROOT,
  });
  return JSON.parse(stdout) as Oracle;
}

export interface EvalItem {
  readonly id: string;
  readonly question: string;
  readonly tenant_id: number;
}

/** An item of the SaaS eval set (data/saas/eval.jsonl); `best` replays it from the cache. */
export function evalItem(id: string): EvalItem {
  const lines = readFileSync(join(REPO_ROOT, "data/saas/eval.jsonl"), "utf8").split("\n");
  for (const line of lines) {
    if (line.trim() === "") continue;
    const item = JSON.parse(line) as EvalItem;
    if (item.id === id) return item;
  }
  throw new Error(`no eval item ${id}`);
}

async function freePort(): Promise<number> {
  const server = createServer().listen(0, "127.0.0.1");
  await once(server, "listening");
  const { port } = server.address() as AddressInfo;
  await server[Symbol.asyncDispose]();
  return port;
}

async function mintTokens(
  tokensFile: string,
  tenants: readonly number[],
): Promise<Map<number, string>> {
  // One process instead of one `text2sql api-token` per tenant; same function the CLI calls.
  const script = [
    "import json, sys",
    "from pathlib import Path",
    "from text2sql.api import issue_token",
    "path = Path(sys.argv[1])",
    "print(json.dumps({t: issue_token(path, label=f'tenant-{t}', tenant_id=int(t)) for t in sys.argv[2:]}))",
  ].join("\n");
  const { stdout } = await run(
    "uv",
    ["run", "--frozen", "python", "-c", script, tokensFile, ...tenants.map(String)],
    { cwd: REPO_ROOT },
  );
  const minted = JSON.parse(stdout) as Record<string, string>;
  return new Map(Object.entries(minted).map(([tenant, token]) => [Number(tenant), token]));
}

async function waitForHealth(
  url: URL,
  child: ChildProcess,
  logs: readonly string[],
): Promise<void> {
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`text2sql api exited with ${child.exitCode}:\n${logs.slice(-20).join("\n")}`);
    }
    try {
      const response = await fetch(new URL("/v1/health", url));
      if (response.ok) return;
    } catch {
      // not listening yet
    }
    await delay(200);
  }
  throw new Error("text2sql api did not become healthy within 90 s");
}

export async function startPythonApi(tenants: readonly number[]): Promise<PythonApi> {
  const dir = mkdtempSync(join(tmpdir(), "t2sql-mcp-"));
  const tokensFile = join(dir, "api_tokens.json");
  const tokens = await mintTokens(tokensFile, tenants);
  const port = await freePort();
  const url = new URL(`http://127.0.0.1:${port}`);
  const child = spawn(
    "uv",
    // Only the SaaS CRM, so results do not depend on whether BIRD is downloaded locally.
    [
      "run",
      "--frozen",
      "text2sql",
      "--log-level",
      "INFO",
      "api",
      "--port",
      String(port),
      "--database",
      "saas_crm",
    ],
    {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        OFFLINE: "true",
        T2SQL_PHASE: "mcp-test",
        T2SQL_API_TOKENS: tokensFile,
      },
      stdio: ["ignore", "ignore", "pipe"],
    },
  );
  const logs: string[] = [];
  createInterface({ input: child.stderr }).on("line", (line) => logs.push(line));
  await waitForHealth(url, child, logs);

  const events = (): Record<string, unknown>[] =>
    logs.flatMap((line) => {
      if (!line.startsWith("{")) return [];
      try {
        return [JSON.parse(line) as Record<string, unknown>];
      } catch {
        return [];
      }
    });

  const asks = (): number => events().filter((e) => e["event"] === "api_ask").length;

  return {
    url,
    tokens,
    token(tenant) {
      const token = tokens.get(tenant);
      if (token === undefined) throw new Error(`no token minted for tenant ${tenant}`);
      return token;
    },
    llmCalls: () =>
      events()
        .filter((e) => e["event"] === "llm.call")
        .map((e) => ({
          purpose: String(e["purpose"]),
          cache_hit: e["cache_hit"] === true,
          request_hash: String(e["request_hash"]),
        })),
    asks,
    async waitForAsks(count) {
      const deadline = Date.now() + 5000;
      while (asks() < count) {
        if (Date.now() > deadline)
          throw new Error(`the API logged ${asks()} asks, expected ${count}`);
        await delay(20);
      }
    },
    async stop() {
      if (child.exitCode === null) {
        child.kill("SIGINT");
        await once(child, "exit");
      }
      rmSync(dir, { recursive: true, force: true });
    },
  };
}
