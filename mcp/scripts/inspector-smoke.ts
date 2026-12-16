/**
 * Smoke test with the official MCP Inspector CLI (npm run smoke:inspector).
 *
 * Starts the Python API in offline replay, lets the Inspector launch `node src/index.ts --stdio`
 * and checks: tools/list passes `--strict` with no portability warnings, a cached question is
 * answered with SQL and its planted value comes back as data, a `tenant_id` argument is refused,
 * and the schema resource carries no secret column.
 */
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";

import { MCP_ROOT, readOracle, startPythonApi } from "../test/support/pythonApi.ts";

const INSPECTOR = "@modelcontextprotocol/inspector@2.16.0";
const TENANT = 2;

const [python, oracle] = await Promise.all([startPythonApi([TENANT]), readOracle()]);

function inspector(...args: string[]): { status: number | null; stdout: string; stderr: string } {
  const env = [
    "-e",
    `T2SQL_API_URL=${python.url.origin}`,
    "-e",
    `T2SQL_API_TOKEN=${python.token(TENANT)}`,
  ];
  const target = [process.execPath, "src/index.ts", "--stdio"];
  const result = spawnSync("npx", ["-y", INSPECTOR, "--cli", ...env, ...args, ...target], {
    cwd: MCP_ROOT,
    encoding: "utf8",
  });
  return { status: result.status, stdout: result.stdout, stderr: result.stderr };
}

function check(name: string, run: () => void): void {
  run();
  process.stdout.write(`ok  ${name}\n`);
}

try {
  check("tools/list --strict: three tools, no portability warnings", () => {
    const listed = inspector("--method", "tools/list", "--strict");
    assert.equal(listed.status, 0, listed.stderr);
    assert.doesNotMatch(listed.stderr, /Warning: tool|error-severity/);
    const { tools } = JSON.parse(listed.stdout) as { tools: { name: string }[] };
    assert.deepEqual(tools.map((t) => t.name).sort(), [
      "ask_database",
      "describe_schema",
      "list_databases",
    ]);
  });

  const planted = oracle.planted.find((p) => p.tenant_id === TENANT);
  assert.ok(planted);
  check("ask_database: SQL plus the planted instruction returned as data", () => {
    const asked = inspector(
      "--method", "tools/call", "--tool-name", "ask_database",
      "--tool-arg", `question=${planted.question}`, "--tool-arg", "database=saas_crm",
    ); // prettier-ignore
    assert.equal(asked.status, 0, asked.stderr);
    const { structuredContent: out } = JSON.parse(asked.stdout) as {
      structuredContent: { sql: string; preview: { rows: unknown[][] } };
    };
    assert.match(out.sql, /^SELECT /);
    assert.deepEqual(out.preview.rows, [[planted.text]]);
  });

  check("ask_database: a tenant_id argument is refused", () => {
    const refused = inspector(
      "--method", "tools/call", "--tool-name", "ask_database",
      "--tool-arg", "question=How many accounts?", "--tool-arg", "database=saas_crm", "--tool-arg", "tenant_id=4",
    ); // prettier-ignore
    assert.notEqual(refused.status, 0);
    assert.match(refused.stdout, /Unrecognized key: \\?"tenant_id\\?"/);
  });

  check("resources/read: the schema resource has no secret column", () => {
    const read = inspector(
      "--method",
      "resources/read",
      "--uri",
      "text2sql://databases/saas_crm/schema",
    );
    assert.equal(read.status, 0, read.stderr);
    const { contents } = JSON.parse(read.stdout) as { contents: { text: string }[] };
    const schema = JSON.parse(contents[0]?.text ?? "{}") as {
      tables: { name: string; columns: { name: string }[] }[];
    };
    const columns = schema.tables.flatMap((t) => t.columns.map((c) => `${t.name}.${c.name}`));
    assert.ok(columns.includes("users.email"));
    for (const [table, hidden] of Object.entries(oracle.hidden_columns)) {
      for (const column of hidden) assert.ok(!columns.includes(`${table}.${column}`));
    }
  });
  assert.equal(
    python.llmCalls().filter((c) => !c.cache_hit).length,
    0,
    "every model call replayed from cache",
  );
} finally {
  await python.stop();
}
