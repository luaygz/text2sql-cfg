# text2sql MCP server

A TypeScript MCP server for text2sql-cfg. It forwards to the Python pipeline's internal API (`text2sql api`), which runs every safety layer. Design and trust boundary: [ADR-020](../docs/adr/020-mcp-server.md). A recorded session: [docs/mcp-transcript.md](../docs/mcp-transcript.md).

| Tool                                | Returns                                                                         |
| ----------------------------------- | ------------------------------------------------------------------------------- |
| `list_databases`                    | name, engine, tenant-scoped or not                                              |
| `describe_schema {database}`        | the schema the SQL generator sees (no tenant or secret columns)                 |
| `ask_database {question, database}` | SQL, result preview, columns read, confidence, or an abstention with its reason |

Schemas are also resources: `text2sql://databases/{database}/schema`. The tenant comes from the token, never from arguments.

## Run

Node 24 (`.nvmrc`) runs the TypeScript directly; there is no build step.

```bash
# repo root: mint a token for tenant 3, then start the API (OFFLINE=true replays the cache)
uv run text2sql api-token --tenant 3 --label claude-desktop   # prints the token once
OFFLINE=true uv run text2sql api                              # 127.0.0.1:8765, or --uds PATH

cd mcp && npm ci
T2SQL_API_TOKEN=t2sql_... node src/index.ts --stdio           # one client over stdio
node src/index.ts --http                                      # Streamable HTTP on 127.0.0.1:8766/mcp
```

| Variable                                          | Default                 | Meaning                                                    |
| ------------------------------------------------- | ----------------------- | ---------------------------------------------------------- |
| `T2SQL_API_URL`                                   | `http://127.0.0.1:8765` | the API; loopback only                                     |
| `T2SQL_API_SOCKET`                                | unset                   | Unix socket of the API (overrides the URL)                 |
| `T2SQL_API_TOKEN`                                 | unset                   | stdio credential; HTTP callers send their own bearer token |
| `MCP_HTTP_HOST` / `MCP_HTTP_PORT`                 | `127.0.0.1` / `8766`    | HTTP bind address                                          |
| `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS`       | loopback names          | `Host` and `Origin` allow-lists (required beyond loopback) |
| `MCP_REQUESTS_PER_MINUTE` / `MCP_ASKS_PER_MINUTE` | `120` / `10`            | per-session rate limits                                    |
| `MCP_MAX_BODY_BYTES`                              | `65536`                 | HTTP request body cap                                      |

## Develop

```bash
npm run lint && npm run typecheck
npm test                  # unit + integration (starts the Python API, OFFLINE=true)
npm run smoke:inspector   # MCP Inspector CLI against the stdio server
npm run transcript        # regenerates ../docs/mcp-transcript.md
```

Integration tests need `uv`, `data/saas/crm.sqlite` and its catalog (`uv run --frozen python -m text2sql.data.saas.generate && make catalog`). They skip locally without them and fail in CI.

| File                              | Role                                                       |
| --------------------------------- | ---------------------------------------------------------- |
| `src/index.ts`                    | entry point, transport choice                              |
| `src/server.ts`                   | tools and resource, one server per credential              |
| `src/http.ts`                     | Streamable HTTP: Host/Origin, body cap, auth, rate limit   |
| `src/api.ts`                      | API client (TCP or Unix socket), responses parsed with zod |
| `src/schemas.ts`                  | API and tool schemas                                       |
| `src/preview.ts`, `src/render.ts` | preview caps, text renderings                              |
