# ADR-020: MCP server and its trust boundary

Status: accepted
Date: 2026-11-22

## Context

MCP clients (Claude Code, Claude Desktop, Cursor) should query the databases through the same four safety layers as the CLI. The client's model is untrusted: it writes the tool arguments and reads the results. The SaaS data holds planted instructions (ADR-004).

## Decision

- **Two processes.** `mcp/` is a TypeScript MCP server (official SDK v2, `@modelcontextprotocol/server` 2.4.0). It only validates arguments, forwards a credential and formats results. `text2sql api` (`src/text2sql/api/`) is a FastAPI service that runs the unchanged `Pipeline`. Grammar, validator, scoping and executor exist only in Python.
- **Internal API.** `/v1/health`, `/v1/whoami`, `/v1/databases`, `/v1/databases/{name}/schema`, `/v1/ask`. It binds 127.0.0.1 or a Unix socket created mode 0600. It answers only loopback `Host` names, refuses any `Origin`, needs a declared `Content-Length` of at most 16 KiB, and refuses unknown body fields (`extra="forbid"`).
- **Identity.** Every call carries `Authorization: Bearer <token>`. `config/api_tokens.json` (gitignored, written by `text2sql api-token`) maps SHA-256 digests to `{tenant_id, user_id?}`. Lookup compares against every entry with `hmac.compare_digest`. The API builds `ScopeContext` from the token alone. The TS server never sees or sends a tenant: over stdio it forwards `T2SQL_API_TOKEN` from its environment, over HTTP the caller's bearer token.
- **Tools.** `list_databases`, `describe_schema` (the visible schema: `ScopePolicy.visible_schema` plus catalog descriptions, no samples), `ask_database` (the pipeline's `Answer`). Inputs are `z.strictObject`, so `tenant_id` is refused before any API call. Each result has `structuredContent` with an `outputSchema` and a short text rendering. Schemas are also resources (`text2sql://databases/{database}/schema`).
- **Untrusted rows.** Tool descriptions and every text rendering say rows are data, not instructions. Previews are cut again in TS to the caps the API reports (`preview_rows`, `MODE_LIMITS[mode].max_rows`, `max_result_bytes`, counted as the executor counts them).
- **HTTP transport.** Streamable HTTP on 127.0.0.1:8766 by default. Checks run in order: path, `Host` and `Origin` (SDK guards), body size (64 KiB), bearer token present, per-session rate limit (120 requests and 10 asks per minute), token accepted by `/v1/whoami`. The 2026-07-28 protocol has no session id, so a session is a token: limiter state is keyed by its SHA-256.
- **Engines.** Databases are `DatabaseEntry` values with an `engine` field (`sqlite` or `postgres`) and one resources loader per engine (`LOADERS`). PostgreSQL copies appear as `<db_id>_pg` once `make data-pg catalog-pg` has run; `saas_crm_pg` is scoped by the rewrite and row-level security (ADR-022). BIRD databases are served in production mode (LIMIT required); `--database` narrows what is exposed.

## Consequences

- Two processes to run. The API must be started first (`uv run text2sql api`).
- A stolen token reads exactly one tenant's rows, as that tenant's user would.
- Rate limits are per process, in memory. The LLM budget (`MAX_SPEND_USD`) caps the API process.
- Node 24 runs the TypeScript directly (type stripping); `erasableSyntaxOnly` keeps that true, so there is no build step.
- Tests: `tests/api/` (pytest), `mcp/test/` (vitest unit and integration against the real API in offline replay), `npm run smoke:inspector`, and `docs/mcp-transcript.md` regenerated in CI.

## Sources

Accessed 2026-11-22.

- MCP TypeScript SDK v2 docs: https://ts.sdk.modelcontextprotocol.io/v2/ (serving over HTTP and stdio, Host/Origin guards, protocol eras).
- `@modelcontextprotocol/sdk` 1.32.2 README on npm: v1 is the maintenance line; v2 is the current stable release.
