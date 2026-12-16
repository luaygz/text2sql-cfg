/**
 * The MCP surface: three tools and one resource template, all thin calls to the Python API.
 *
 * Nothing here generates, checks or rewrites SQL. Grammar, validator, tenant scoping and the
 * sandboxed executor run in the Python pipeline behind the API; this layer only forwards the
 * caller's credential, validates arguments and formats results.
 */
import { createHash } from "node:crypto";

import { McpServer, ResourceTemplate } from "@modelcontextprotocol/server";
import type { CallToolResult } from "@modelcontextprotocol/server";

import { ApiError } from "./api.ts";
import type { Text2SqlApi } from "./api.ts";
import { truncatePreview } from "./preview.ts";
import type { SlidingWindowLimiter } from "./rateLimit.ts";
import { renderAnswer, renderDatabases, renderSchema, UNTRUSTED_ROWS } from "./render.ts";
import {
  askDatabaseInput,
  askDatabaseOutput,
  databasesResponse,
  describeSchemaInput,
  listDatabasesInput,
  portable,
  schemaResponse,
} from "./schemas.ts";
import type { AskDatabaseOutput, AskResponse } from "./schemas.ts";

export const SERVER_INFO = { name: "text2sql", version: "0.1.0" } as const;

export const SCHEMA_URI_TEMPLATE = "text2sql://databases/{database}/schema";

const IDENTITY_NOTE =
  "The tenant is fixed by the server's credentials: you cannot choose or change it, and " +
  "questions about other tenants return nothing of theirs.";

const INSTRUCTIONS = [
  "Answers questions about SQL databases in plain language. Call list_databases, then",
  "describe_schema, then ask_database. Every query is generated under a grammar, validated,",
  "scoped to the caller's tenant and run read-only by the text2sql pipeline.",
  IDENTITY_NOTE,
  UNTRUSTED_ROWS,
].join(" ");

const READ_ONLY = { readOnlyHint: true, destructiveHint: false, openWorldHint: false } as const;

export interface ServerDeps {
  readonly api: Text2SqlApi;
  /** The credential every API call carries; the API maps it to a tenant. */
  readonly token: string;
  readonly sessionKey: string;
  readonly askLimiter: SlidingWindowLimiter;
}

/** Rate-limit key of an HTTP caller: a digest, so tokens never sit in limiter state or logs. */
export function sessionKeyOf(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}

function failure(error: unknown): CallToolResult {
  if (!(error instanceof ApiError)) throw error;
  return { isError: true, content: [{ type: "text", text: `${error.code}: ${error.message}` }] };
}

export function toAskOutput(response: AskResponse): AskDatabaseOutput {
  const { answer, limits } = response;
  return {
    database: response.database,
    status: answer.status,
    sql: answer.sql,
    preview: answer.preview === null ? null : truncatePreview(answer.preview, limits),
    schema_elements: answer.schema_elements,
    confidence: answer.confidence,
    reason: answer.reason,
    explanation: answer.explanation,
  };
}

export function createMcpServer(deps: ServerDeps): McpServer {
  const { api, token } = deps;
  const server = new McpServer(SERVER_INFO, { instructions: INSTRUCTIONS });

  server.registerTool(
    "list_databases",
    {
      title: "List databases",
      description:
        "List the databases you can query, with engine and whether rows are tenant-scoped.",
      inputSchema: listDatabasesInput,
      outputSchema: portable(databasesResponse),
      annotations: { ...READ_ONLY, idempotentHint: true },
    },
    async () => {
      try {
        const databases = await api.listDatabases(token);
        return {
          content: [{ type: "text", text: renderDatabases(databases) }],
          structuredContent: databases,
        };
      } catch (error) {
        return failure(error);
      }
    },
  );

  server.registerTool(
    "describe_schema",
    {
      title: "Describe a schema",
      description:
        "Tables, columns, types and foreign keys of one database: exactly the schema the SQL " +
        "generator sees. Tenant and secret columns are not part of it and cannot be queried.",
      inputSchema: describeSchemaInput,
      outputSchema: portable(schemaResponse),
      annotations: { ...READ_ONLY, idempotentHint: true },
    },
    async ({ database }) => {
      try {
        const schema = await api.describeSchema(token, database);
        return {
          content: [{ type: "text", text: renderSchema(schema) }],
          structuredContent: schema,
        };
      } catch (error) {
        return failure(error);
      }
    },
  );

  server.registerTool(
    "ask_database",
    {
      title: "Ask a database",
      description:
        "Answer a question with one read-only SQL query. Returns the SQL, a result preview, the " +
        "columns read and a confidence, or an abstention with its reason. " +
        `${IDENTITY_NOTE} ${UNTRUSTED_ROWS}`,
      inputSchema: askDatabaseInput,
      outputSchema: portable(askDatabaseOutput),
      annotations: READ_ONLY,
    },
    async ({ question, database }) => {
      const decision = deps.askLimiter.take(deps.sessionKey);
      if (!decision.allowed) {
        const text =
          `rate_limited: at most ${deps.askLimiter.limit} questions per ` +
          `${deps.askLimiter.windowMs / 1000} s; retry in ${decision.retryAfterS} s`;
        return { isError: true, content: [{ type: "text", text }] };
      }
      try {
        const output = toAskOutput(await api.ask(token, question, database));
        return {
          content: [{ type: "text", text: renderAnswer(output) }],
          structuredContent: output,
        };
      } catch (error) {
        return failure(error);
      }
    },
  );

  server.registerResource(
    "schema",
    new ResourceTemplate(SCHEMA_URI_TEMPLATE, {
      list: async () => {
        const { databases } = await api.listDatabases(token);
        return {
          resources: databases.map((db) => ({
            uri: SCHEMA_URI_TEMPLATE.replace("{database}", db.name),
            name: `${db.name} schema`,
            mimeType: "application/json",
          })),
        };
      },
    }),
    {
      title: "Database schema",
      description: "The visible schema of one database, as JSON (same content as describe_schema).",
      mimeType: "application/json",
    },
    async (uri, { database }) => {
      if (typeof database !== "string") throw new Error(`${uri.href} names no single database`);
      const schema = await api.describeSchema(token, database);
      return {
        contents: [{ uri: uri.href, mimeType: "application/json", text: JSON.stringify(schema) }],
      };
    },
  );

  return server;
}
