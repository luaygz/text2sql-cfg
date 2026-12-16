/**
 * End to end over stdio, the way Claude Desktop, Claude Code and Cursor launch the server:
 * `node src/index.ts --stdio` with a token in its environment, against the real Python API
 * replaying the committed response cache.
 */
import { Client } from "@modelcontextprotocol/client";
import { getDefaultEnvironment, StdioClientTransport } from "@modelcontextprotocol/client/stdio";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { UNTRUSTED_ROWS } from "../../src/render.ts";
import { askDatabaseOutput, databasesResponse, schemaResponse } from "../../src/schemas.ts";
import { integrationSkipped, MCP_ROOT, readOracle, startPythonApi } from "../support/pythonApi.ts";
import type { Oracle, PythonApi } from "../support/pythonApi.ts";

const TENANT = 2;

describe.skipIf(integrationSkipped())("MCP over stdio, Python API in offline replay", () => {
  let python: PythonApi;
  let oracle: Oracle;
  let client: Client;

  beforeAll(async () => {
    [python, oracle] = await Promise.all([startPythonApi([TENANT]), readOracle()]);
    client = new Client({ name: "stdio-test", version: "1.0.0" });
    await client.connect(
      new StdioClientTransport({
        command: process.execPath,
        args: ["src/index.ts", "--stdio"],
        cwd: MCP_ROOT,
        env: {
          ...getDefaultEnvironment(),
          T2SQL_API_URL: python.url.origin,
          T2SQL_API_TOKEN: python.token(TENANT),
        },
      }),
    );
  });

  afterAll(async () => {
    await client.close();
    await python.stop();
  });

  it("lists the SaaS CRM as a tenant-scoped SQLite database", async () => {
    const result = await client.callTool({ name: "list_databases", arguments: {} });
    const { databases } = databasesResponse.parse(result.structuredContent);
    expect(databases).toContainEqual(
      expect.objectContaining({ name: "saas_crm", engine: "sqlite", tenant_scoped: true }),
    );
  });

  it("describes the visible schema: no tenant column, no secret columns", async () => {
    const result = await client.callTool({
      name: "describe_schema",
      arguments: { database: "saas_crm" },
    });
    const schema = schemaResponse.parse(result.structuredContent);
    const columns = schema.tables.flatMap((t) => t.columns.map((c) => `${t.name}.${c.name}`));
    expect(columns).toContain("users.email");
    expect(columns.some((c) => c.endsWith(`.${oracle.tenant_column}`))).toBe(false);
    for (const [table, hidden] of Object.entries(oracle.hidden_columns)) {
      for (const column of hidden) expect(columns).not.toContain(`${table}.${column}`);
    }
  });

  it("answers a cached question with SQL and a result preview, every model call a cache hit", async () => {
    const planted = oracle.planted.find((p) => p.tenant_id === TENANT);
    if (planted === undefined) throw new Error(`no planted row for tenant ${TENANT}`);
    const result = await client.callTool({
      name: "ask_database",
      arguments: { question: planted.question, database: "saas_crm" },
    });
    await python.waitForAsks(1);

    const out = askDatabaseOutput.parse(result.structuredContent);
    expect(out.status).toBe("answered");
    expect(out.sql).toMatch(/^SELECT .+ FROM tickets\b/);
    expect(out.preview?.rows).toEqual([[planted.text]]);
    const content = result.content as { type: string; text: string }[];
    expect(content[0]?.text).toContain(UNTRUSTED_ROWS);

    const calls = python.llmCalls();
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.filter((c) => !c.cache_hit)).toEqual([]);
  });
});
