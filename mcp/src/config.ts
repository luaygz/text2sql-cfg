/** Configuration from environment variables and command-line flags, validated once at start. */
import { parseArgs } from "node:util";

import * as z from "zod";

import type { ApiClientOptions } from "./api.ts";

const LOOPBACK = ["127.0.0.1", "localhost", "[::1]"];

const csv = z.string().transform((value) =>
  value
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean),
);

const env = z.object({
  T2SQL_API_URL: z.url({ protocol: /^http$/ }).default("http://127.0.0.1:8765"),
  T2SQL_API_SOCKET: z.string().min(1).optional(),
  T2SQL_API_TOKEN: z.string().min(1).optional(),
  T2SQL_API_TIMEOUT_MS: z.coerce.number().int().positive().default(120_000),
  MCP_HTTP_HOST: z.string().min(1).default("127.0.0.1"),
  MCP_HTTP_PORT: z.coerce.number().int().min(0).max(65_535).default(8766),
  MCP_ALLOWED_HOSTS: csv.optional(),
  MCP_ALLOWED_ORIGINS: csv.optional(),
  MCP_MAX_BODY_BYTES: z.coerce
    .number()
    .int()
    .positive()
    .default(64 * 1024),
  MCP_REQUESTS_PER_MINUTE: z.coerce.number().int().positive().default(120),
  MCP_ASKS_PER_MINUTE: z.coerce.number().int().positive().default(10),
});

export interface HttpOptions {
  readonly host: string;
  readonly port: number;
  /** `Host` header names accepted (DNS-rebinding guard). */
  readonly allowedHosts: string[];
  /** `Origin` hostnames accepted; requests without `Origin` (non-browser clients) pass. */
  readonly allowedOrigins: string[];
  readonly maxBodyBytes: number;
  readonly requestsPerMinute: number;
  readonly asksPerMinute: number;
}

export interface Config {
  readonly transport: "stdio" | "http";
  readonly api: ApiClientOptions;
  /** stdio credential; over HTTP each caller sends its own. */
  readonly token: string | undefined;
  readonly http: HttpOptions;
}

export const USAGE = `Usage: node src/index.ts [--stdio | --http] [--host H] [--port P]

  --stdio   serve one client over stdin/stdout (default); needs T2SQL_API_TOKEN
  --http    serve Streamable HTTP on MCP_HTTP_HOST:MCP_HTTP_PORT (127.0.0.1:8766);
            every request needs "Authorization: Bearer <token>"
  The text2sql API must be running: uv run text2sql api (see mcp/README.md).`;

export class ConfigError extends Error {
  override readonly name = "ConfigError";
}

export function loadConfig(argv: readonly string[], environment: NodeJS.ProcessEnv): Config {
  const { values } = parseArgs({
    args: [...argv],
    options: {
      stdio: { type: "boolean" },
      http: { type: "boolean" },
      host: { type: "string" },
      port: { type: "string" },
    },
    strict: true,
  });
  if (values.stdio === true && values.http === true) {
    throw new ConfigError("choose one transport: --stdio or --http");
  }
  const parsed = env.safeParse(environment);
  if (!parsed.success) throw new ConfigError(z.prettifyError(parsed.error));
  const e = parsed.data;

  const url = new URL(e.T2SQL_API_URL);
  if (!LOOPBACK.includes(url.hostname) || url.pathname !== "/") {
    // The token travels in clear over HTTP, so it may only go to the local API.
    throw new ConfigError(
      "T2SQL_API_URL must be http://127.0.0.1:<port> or http://localhost:<port>",
    );
  }

  const host = values.host ?? e.MCP_HTTP_HOST;
  const port = values.port === undefined ? e.MCP_HTTP_PORT : Number(values.port);
  if (!Number.isInteger(port) || port < 0 || port > 65_535) {
    throw new ConfigError(`--port must be an integer from 0 to 65535, got ${String(values.port)}`);
  }
  const allowedHosts = e.MCP_ALLOWED_HOSTS ?? (LOOPBACK.includes(host) ? LOOPBACK : undefined);
  if (allowedHosts === undefined) {
    throw new ConfigError(`set MCP_ALLOWED_HOSTS to the host names clients use for ${host}`);
  }

  return {
    transport: values.http === true ? "http" : "stdio",
    api: {
      target:
        e.T2SQL_API_SOCKET === undefined
          ? { kind: "tcp", url }
          : { kind: "unix", socketPath: e.T2SQL_API_SOCKET },
      timeoutMs: e.T2SQL_API_TIMEOUT_MS,
      maxResponseBytes: 32 * 1024 * 1024,
    },
    token: e.T2SQL_API_TOKEN,
    http: {
      host,
      port,
      allowedHosts,
      allowedOrigins: e.MCP_ALLOWED_ORIGINS ?? LOOPBACK,
      maxBodyBytes: e.MCP_MAX_BODY_BYTES,
      requestsPerMinute: e.MCP_REQUESTS_PER_MINUTE,
      asksPerMinute: e.MCP_ASKS_PER_MINUTE,
    },
  };
}
