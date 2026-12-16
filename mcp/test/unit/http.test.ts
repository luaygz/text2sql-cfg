import { request } from "node:http";
import type { IncomingHttpHeaders } from "node:http";

import { Client, StreamableHTTPClientTransport } from "@modelcontextprotocol/client";
import { afterEach, describe, expect, it } from "vitest";

import { ApiError } from "../../src/api.ts";
import type { HttpOptions } from "../../src/config.ts";
import { startHttpServer } from "../../src/http.ts";
import type { RunningHttpServer } from "../../src/http.ts";
import { FakeApi, OTHER_TOKEN, TOKEN } from "../support/fakeApi.ts";

const OPTIONS: HttpOptions = {
  host: "127.0.0.1",
  port: 0,
  allowedHosts: ["127.0.0.1", "localhost"],
  allowedOrigins: ["127.0.0.1", "localhost"],
  maxBodyBytes: 4096,
  requestsPerMinute: 100,
  asksPerMinute: 100,
};

const LIST_TOOLS = JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/list" });

interface Raw {
  status: number;
  headers: IncomingHttpHeaders;
  body: string;
}

/** A POST with full control over headers (fetch would refuse to set Host). */
function post(url: URL, headers: Record<string, string>, body = LIST_TOOLS): Promise<Raw> {
  const { promise, resolve, reject } = Promise.withResolvers<Raw>();
  const req = request(
    url,
    {
      method: "POST",
      headers: {
        "content-type": "application/json",
        accept: "application/json, text/event-stream",
        "content-length": String(Buffer.byteLength(body)),
        ...headers,
      },
    },
    (res) => {
      const chunks: Buffer[] = [];
      res.on("data", (c: Buffer) => chunks.push(c));
      res.on("end", () => {
        resolve({
          status: res.statusCode ?? 0,
          headers: res.headers,
          body: Buffer.concat(chunks).toString(),
        });
      });
    },
  );
  req.on("error", reject);
  req.end(body);
  return promise;
}

let running: RunningHttpServer | undefined;

async function start(api: FakeApi, overrides: Partial<HttpOptions> = {}): Promise<URL> {
  running = await startHttpServer(api, { ...OPTIONS, ...overrides });
  return running.url;
}

async function connect(url: URL, token: string): Promise<Client> {
  const client = new Client({ name: "test", version: "1.0.0" });
  await client.connect(
    new StreamableHTTPClientTransport(url, {
      requestInit: { headers: { authorization: `Bearer ${token}` } },
    }),
  );
  return client;
}

afterEach(async () => {
  await running?.close();
  running = undefined;
});

describe("Streamable HTTP transport", () => {
  it("serves an authenticated client and forwards that caller's own token", async () => {
    const api = new FakeApi();
    const url = await start(api);
    for (const token of [TOKEN, OTHER_TOKEN]) {
      const client = await connect(url, token);
      const result = await client.callTool({
        name: "ask_database",
        arguments: { question: "Latest ticket?", database: "crm" },
      });
      expect(result.isError).toBeFalsy();
      await client.close();
    }
    const asks = api.calls.filter((c) => c.method === "ask").map((c) => c.token);
    expect(asks).toEqual([TOKEN, OTHER_TOKEN]);
  });

  it("answers 401 without a bearer token, and never calls the API for a malformed one", async () => {
    const api = new FakeApi();
    const url = await start(api);
    const missing = await post(url, {});
    expect(missing.status).toBe(401);
    expect(missing.headers["www-authenticate"]).toBe("Bearer");
    expect((await post(url, { authorization: "Bearer short" })).status).toBe(401);
    expect((await post(url, { authorization: `Basic ${TOKEN}` })).status).toBe(401);
    expect(api.calls).toEqual([]);
  });

  it("answers 401 when the API does not accept the token", async () => {
    const api = new FakeApi();
    const url = await start(api);
    const response = await post(url, { authorization: "Bearer t2sql_unknown-token-123456" });
    expect(response.status).toBe(401);
    expect(api.calls.map((c) => c.method)).toEqual(["whoami"]);
  });

  it("refuses foreign Host (DNS rebinding) and Origin headers before authentication", async () => {
    const api = new FakeApi();
    const url = await start(api);
    const auth = { authorization: `Bearer ${TOKEN}` };
    expect((await post(url, { ...auth, host: "attacker.example" })).status).toBe(403);
    expect((await post(url, { ...auth, origin: "https://attacker.example" })).status).toBe(403);
    expect((await post(url, { ...auth, origin: "http://localhost:6274" })).status).toBe(200);
    expect(api.calls.map((c) => c.method)).toEqual(["whoami"]);
  });

  it("caps request bodies", async () => {
    const url = await start(new FakeApi());
    const big = JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/list",
      params: { pad: "x".repeat(5000) },
    });
    expect((await post(url, { authorization: `Bearer ${TOKEN}` }, big)).status).toBe(413);
  });

  it("rate-limits each session separately", async () => {
    const url = await start(new FakeApi(), { requestsPerMinute: 2 });
    const as = (token: string) => post(url, { authorization: `Bearer ${token}` });
    expect((await as(TOKEN)).status).toBe(200);
    expect((await as(TOKEN)).status).toBe(200);
    const limited = await as(TOKEN);
    expect(limited.status).toBe(429);
    expect(Number(limited.headers["retry-after"])).toBeGreaterThan(0);
    expect((await as(OTHER_TOKEN)).status).toBe(200);
  });

  it("answers 502 when the API is down and 404 off the MCP path", async () => {
    const api = new FakeApi();
    api.failure = new ApiError(0, "unreachable", "connection refused");
    const url = await start(api);
    expect((await post(url, { authorization: `Bearer ${TOKEN}` })).status).toBe(502);
    expect((await post(new URL("/other", url), { authorization: `Bearer ${TOKEN}` })).status).toBe(
      404,
    );
  });
});
