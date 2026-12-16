/**
 * Client of the internal Python API (src/text2sql/api, `text2sql api`).
 *
 * Every call carries one bearer token and nothing else about the caller. The API maps the token
 * to a tenant on its side; this process never learns, chooses or sends a tenant.
 */
import { Agent, request } from "node:http";
import type { IncomingMessage } from "node:http";
import type * as z from "zod";

import {
  apiErrorBody,
  askResponse,
  databasesResponse,
  schemaResponse,
  whoAmIResponse,
} from "./schemas.ts";
import type { AskResponse, DatabasesResponse, SchemaResponse } from "./schemas.ts";

export type ApiTarget =
  | { readonly kind: "tcp"; readonly url: URL }
  | { readonly kind: "unix"; readonly socketPath: string };

export interface ApiClientOptions {
  readonly target: ApiTarget;
  readonly timeoutMs: number;
  /** Responses above this are dropped; an answer's preview is capped well below it. */
  readonly maxResponseBytes: number;
}

/** A failed API call. `status` is 0 when no HTTP response arrived. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

/** What the MCP server needs from the API; an interface so tests can substitute a fake. */
export interface Text2SqlApi {
  whoami(token: string): Promise<{ label: string }>;
  listDatabases(token: string): Promise<DatabasesResponse>;
  describeSchema(token: string, database: string): Promise<SchemaResponse>;
  ask(token: string, question: string, database: string): Promise<AskResponse>;
}

export class HttpText2SqlApi implements Text2SqlApi {
  readonly #options: ApiClientOptions;
  readonly #agent = new Agent({ keepAlive: true });

  constructor(options: ApiClientOptions) {
    this.#options = options;
  }

  whoami(token: string): Promise<{ label: string }> {
    return this.#call("GET", "/v1/whoami", token, whoAmIResponse);
  }

  listDatabases(token: string): Promise<DatabasesResponse> {
    return this.#call("GET", "/v1/databases", token, databasesResponse);
  }

  describeSchema(token: string, database: string): Promise<SchemaResponse> {
    const path = `/v1/databases/${encodeURIComponent(database)}/schema`;
    return this.#call("GET", path, token, schemaResponse);
  }

  ask(token: string, question: string, database: string): Promise<AskResponse> {
    return this.#call("POST", "/v1/ask", token, askResponse, { question, database });
  }

  close(): void {
    this.#agent.destroy();
  }

  async #call<T>(
    method: "GET" | "POST",
    path: string,
    token: string,
    schema: z.ZodType<T>,
    body?: unknown,
  ): Promise<T> {
    const payload = body === undefined ? undefined : Buffer.from(JSON.stringify(body));
    const headers: Record<string, string> = {
      accept: "application/json",
      authorization: `Bearer ${token}`,
    };
    if (payload !== undefined) {
      headers["content-type"] = "application/json";
      headers["content-length"] = String(payload.length);
    }
    const { target, timeoutMs } = this.#options;
    const common = { method, headers, agent: this.#agent, signal: AbortSignal.timeout(timeoutMs) };
    const { promise, resolve, reject } = Promise.withResolvers<IncomingMessage>();
    const req =
      target.kind === "tcp"
        ? request(new URL(path, target.url), common, resolve)
        : request({ ...common, socketPath: target.socketPath, path, host: "localhost" }, resolve);
    req.on("error", reject);
    req.end(payload);
    let res: IncomingMessage;
    let text: string;
    try {
      res = await promise;
      text = await this.#read(res);
    } catch (error) {
      throw error instanceof ApiError ? error : transportError(error, timeoutMs);
    }
    return parse(res.statusCode ?? 0, text, schema);
  }

  async #read(res: IncomingMessage): Promise<string> {
    const chunks: Buffer[] = [];
    let size = 0;
    for await (const chunk of res as AsyncIterable<Buffer>) {
      size += chunk.length;
      if (size > this.#options.maxResponseBytes) {
        res.destroy();
        throw new ApiError(0, "response_too_large", "the API response exceeded the size cap");
      }
      chunks.push(chunk);
    }
    return Buffer.concat(chunks).toString("utf8");
  }
}

function transportError(error: unknown, timeoutMs: number): ApiError {
  const name = error instanceof Error ? error.name : "";
  if (name === "AbortError" || name === "TimeoutError") {
    return new ApiError(0, "timeout", `the text2sql API did not answer within ${timeoutMs} ms`);
  }
  const message = error instanceof Error ? error.message : String(error);
  return new ApiError(0, "unreachable", `cannot reach the text2sql API: ${message}`);
}

function parse<T>(status: number, text: string, schema: z.ZodType<T>): T {
  let json: unknown;
  try {
    json = JSON.parse(text);
  } catch {
    throw new ApiError(status, "bad_response", `the API answered ${status} with non-JSON content`);
  }
  if (status < 200 || status >= 300) {
    const failure = apiErrorBody.safeParse(json);
    throw failure.success
      ? new ApiError(status, failure.data.error, failure.data.detail)
      : new ApiError(status, "http_error", `the API answered ${status}`);
  }
  const parsed = schema.safeParse(json);
  if (!parsed.success) {
    throw new ApiError(status, "bad_response", `unexpected API response: ${parsed.error.message}`);
  }
  return parsed.data;
}
