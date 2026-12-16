/**
 * Streamable HTTP transport. Checks run in this order, each answering before the next:
 * path, `Host` (DNS rebinding), `Origin`, declared body size, bearer token present, per-session
 * rate limit, token accepted by the Python API. Only then does the MCP handler see the request,
 * with the token as its `authInfo`; each request gets a fresh server bound to that token.
 */
import { once } from "node:events";
import { createServer } from "node:http";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";

import { hostHeaderValidation, originValidation, toNodeHandler } from "@modelcontextprotocol/node";
import { createMcpHandler } from "@modelcontextprotocol/server";
import type { AuthInfo } from "@modelcontextprotocol/server";

import { ApiError } from "./api.ts";
import type { Text2SqlApi } from "./api.ts";
import type { HttpOptions } from "./config.ts";
import { log } from "./log.ts";
import { SlidingWindowLimiter } from "./rateLimit.ts";
import { createMcpServer, sessionKeyOf } from "./server.ts";

export const MCP_PATH = "/mcp";

/** Bearer tokens are URL-safe random strings; anything else is refused without an API call. */
const TOKEN_SHAPE = /^[A-Za-z0-9._~+/=-]{16,512}$/;

export interface RunningHttpServer {
  readonly url: URL;
  close(): Promise<void>;
}

function reject(
  res: ServerResponse,
  status: number,
  message: string,
  headers: Record<string, string> = {},
): void {
  const body = JSON.stringify({ jsonrpc: "2.0", error: { code: -32000, message }, id: null });
  res.writeHead(status, { "content-type": "application/json", ...headers }).end(body);
}

function bearerToken(req: IncomingMessage): string | undefined {
  const match = /^Bearer\s+(\S+)\s*$/i.exec(req.headers.authorization ?? "");
  const token = match?.[1];
  return token !== undefined && TOKEN_SHAPE.test(token) ? token : undefined;
}

export async function startHttpServer(
  api: Text2SqlApi,
  options: HttpOptions,
): Promise<RunningHttpServer> {
  const minute = 60_000;
  const requestLimiter = new SlidingWindowLimiter(options.requestsPerMinute, minute);
  const askLimiter = new SlidingWindowLimiter(options.asksPerMinute, minute);
  const onerror = (error: Error): void => {
    log("warn", "mcp_http_error", { error: error.message });
  };

  const handler = createMcpHandler(
    ({ authInfo }) => {
      if (authInfo === undefined) throw new Error("an unauthenticated request reached the handler");
      const sessionKey = sessionKeyOf(authInfo.token);
      return createMcpServer({ api, token: authInfo.token, sessionKey, askLimiter });
    },
    { maxRequestBodySize: options.maxBodyBytes, onerror },
  );
  const serveMcp = toNodeHandler(handler, { maxRequestBodySize: options.maxBodyBytes, onerror });
  const validHost = hostHeaderValidation(options.allowedHosts);
  const validOrigin = originValidation(options.allowedOrigins);

  async function route(req: IncomingMessage & { auth?: AuthInfo }, res: ServerResponse) {
    if (new URL(req.url ?? "/", "http://localhost").pathname !== MCP_PATH) {
      reject(res, 404, `not found; the MCP endpoint is ${MCP_PATH}`);
      return;
    }
    if (!validHost(req, res) || !validOrigin(req, res)) return;
    if (Number(req.headers["content-length"] ?? 0) > options.maxBodyBytes) {
      reject(res, 413, `request bodies are capped at ${options.maxBodyBytes} bytes`);
      return;
    }
    const token = bearerToken(req);
    if (token === undefined) {
      reject(res, 401, "a bearer token is required", { "www-authenticate": "Bearer" });
      return;
    }
    const sessionKey = sessionKeyOf(token);
    const decision = requestLimiter.take(sessionKey);
    if (!decision.allowed) {
      reject(res, 429, "rate limit exceeded", { "retry-after": String(decision.retryAfterS) });
      return;
    }
    let label: string;
    try {
      ({ label } = await api.whoami(token));
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        reject(res, 401, "the bearer token was not accepted", { "www-authenticate": "Bearer" });
      } else {
        log("error", "api_unavailable", { error: String(error) });
        reject(res, 502, "the text2sql API is unavailable");
      }
      return;
    }
    req.auth = { token, clientId: label, scopes: [] };
    await serveMcp(req, res);
  }

  const server = createServer((req, res) => {
    route(req, res).catch((error: unknown) => {
      log("error", "mcp_http_failure", { error: String(error) });
      if (!res.headersSent) reject(res, 500, "internal error");
    });
  });
  server.listen(options.port, options.host);
  await once(server, "listening");
  const { port } = server.address() as AddressInfo;
  const host = options.host.includes(":") ? `[${options.host}]` : options.host;

  return {
    url: new URL(`http://${host}:${port}${MCP_PATH}`),
    async close() {
      await handler.close();
      const closed = server[Symbol.asyncDispose]();
      server.closeAllConnections();
      await closed;
    },
  };
}
