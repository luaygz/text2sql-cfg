import { once } from "node:events";
import { createServer } from "node:http";
import type { IncomingMessage, Server, ServerResponse } from "node:http";
import { mkdtempSync, rmSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import { ApiError, HttpText2SqlApi } from "../../src/api.ts";
import type { ApiTarget } from "../../src/api.ts";
import { ANSWER, DATABASES } from "../support/fakeApi.ts";

interface Seen {
  method: string | undefined;
  url: string | undefined;
  headers: IncomingMessage["headers"];
  body: string;
}

type Reply = (res: ServerResponse) => void;

const json =
  (status: number, body: unknown): Reply =>
  (res) => {
    res.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
  };

let server: Server | undefined;
let socketDir: string | undefined;

async function serve(
  reply: Reply,
  socketPath?: string,
): Promise<{ target: ApiTarget; seen: Seen[] }> {
  const seen: Seen[] = [];
  server = createServer((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => {
      seen.push({
        method: req.method,
        url: req.url,
        headers: req.headers,
        body: Buffer.concat(chunks).toString(),
      });
      reply(res);
    });
  });
  if (socketPath === undefined) server.listen(0, "127.0.0.1");
  else server.listen(socketPath);
  await once(server, "listening");
  const { port } = server.address() as AddressInfo;
  const target: ApiTarget =
    socketPath === undefined
      ? { kind: "tcp", url: new URL(`http://127.0.0.1:${port}`) }
      : { kind: "unix", socketPath };
  return { target, seen };
}

function client(
  target: ApiTarget,
  overrides: { timeoutMs?: number; maxResponseBytes?: number } = {},
) {
  return new HttpText2SqlApi({ target, timeoutMs: 2000, maxResponseBytes: 1 << 20, ...overrides });
}

afterEach(async () => {
  if (server !== undefined) {
    server.closeAllConnections();
    await server[Symbol.asyncDispose]();
    server = undefined;
  }
  if (socketDir !== undefined) rmSync(socketDir, { recursive: true, force: true });
  socketDir = undefined;
});

describe("HttpText2SqlApi", () => {
  it("sends the bearer token and a JSON body, and parses the answer", async () => {
    const { target, seen } = await serve(json(200, ANSWER));
    const api = client(target);
    await expect(api.ask("tok", "How many?", "crm")).resolves.toEqual(ANSWER);
    api.close();
    expect(seen).toHaveLength(1);
    expect(seen[0]).toMatchObject({ method: "POST", url: "/v1/ask" });
    expect(seen[0]?.headers.authorization).toBe("Bearer tok");
    expect(JSON.parse(seen[0]?.body ?? "")).toEqual({ question: "How many?", database: "crm" });
    expect(seen[0]?.headers.origin).toBeUndefined();
  });

  it("reaches the API over a Unix socket with a loopback Host header", async () => {
    socketDir = mkdtempSync(join(tmpdir(), "t2sql-api-"));
    const { target, seen } = await serve(json(200, DATABASES), join(socketDir, "api.sock"));
    const api = client(target);
    await expect(api.listDatabases("tok")).resolves.toEqual(DATABASES);
    api.close();
    expect(seen[0]?.headers.host).toBe("localhost");
  });

  it("turns the API's error body into an ApiError with its code", async () => {
    const { target } = await serve(
      json(401, { error: "unauthorized", detail: "a valid bearer token is required" }),
    );
    const api = client(target);
    await expect(api.whoami("bad")).rejects.toMatchObject({ status: 401, code: "unauthorized" });
    api.close();
  });

  it("refuses responses that do not match the contract", async () => {
    const { target } = await serve(json(200, { databases: [{ name: "crm" }] }));
    const api = client(target);
    await expect(api.listDatabases("tok")).rejects.toMatchObject({ code: "bad_response" });
    api.close();
  });

  it("drops responses over the size cap", async () => {
    const { target } = await serve(json(200, { padding: "x".repeat(4096) }));
    const api = client(target, { maxResponseBytes: 1024 });
    await expect(api.listDatabases("tok")).rejects.toMatchObject({ code: "response_too_large" });
    api.close();
  });

  it("times out instead of waiting forever", async () => {
    const { target } = await serve(() => undefined);
    const api = client(target, { timeoutMs: 100 });
    await expect(api.ask("tok", "q", "crm")).rejects.toMatchObject({ code: "timeout" });
    api.close();
  });

  it("reports an unreachable API", async () => {
    const api = client({ kind: "tcp", url: new URL("http://127.0.0.1:1") });
    const error: unknown = await api.listDatabases("tok").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 0, code: "unreachable" });
    api.close();
  });
});
