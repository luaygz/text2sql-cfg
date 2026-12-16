# text2sql-cfg

[![Lint](https://github.com/luaygz/text2sql-cfg/actions/workflows/lint.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/lint.yml)
[![Types](https://github.com/luaygz/text2sql-cfg/actions/workflows/typecheck.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/typecheck.yml)
[![Tests](https://github.com/luaygz/text2sql-cfg/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/tests.yml)
[![Grammar coverage](https://github.com/luaygz/text2sql-cfg/actions/workflows/grammar-coverage.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/grammar-coverage.yml)
[![Safety suite](https://github.com/luaygz/text2sql-cfg/actions/workflows/safety.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/safety.yml)
[![Offline smoke eval](https://github.com/luaygz/text2sql-cfg/actions/workflows/smoke-eval.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/smoke-eval.yml)
[![Docker](https://github.com/luaygz/text2sql-cfg/actions/workflows/docker.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/docker.yml)
[![pip-audit](https://github.com/luaygz/text2sql-cfg/actions/workflows/audit.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/audit.yml)
[![MCP server](https://github.com/luaygz/text2sql-cfg/actions/workflows/mcp.yml/badge.svg?branch=main)](https://github.com/luaygz/text2sql-cfg/actions/workflows/mcp.yml)

Safe text-to-SQL for multi-tenant databases. The model can only write SQL through a grammar built from the database schema, and three more independent safety layers stand between it and the data. Runs on SQLite and PostgreSQL with the OpenAI Responses API, and ships an MCP server for Claude Code, Claude Desktop and Cursor.

## Results

- **No data leaks.** 225 SQL attacks and 50 natural-language attacks (prompt injection, cross-tenant requests, instructions planted in database values) on a multi-tenant database: none reached the database, and each safety layer stops its own attacks with the others switched off. On PostgreSQL, 438 attacks in three tenant modes, no leak.
- **68.0% / 85.2% execution accuracy on held-out BIRD Mini-Dev** (original / corrected labels) at **$0.0014 per question** and 3.5 s median latency; 68.5% / 86.8% on PostgreSQL.
- **81.1% on a held-out multi-tenant SaaS CRM set** built for this project (90 test questions).
- **Two undocumented decoder quirks** in OpenAI's grammar-constrained tool calls, found by reading failures and fixed, plus a hidden grammar-size budget: [write-up with live repros](docs/posts/openai-grammar-constrained-tool-calls-gotchas.md).
- **Reproducible without an API key.** Every reported number replays from a committed response cache (`make eval-offline`), and CI replays a SQLite and a PostgreSQL smoke eval on every push.

![Demo: a BIRD question answered with the five-strategy ensemble and a vote, then a prompt injection that the model refuses and the grammar rejects](docs/img/demo.gif)

## How it works

```mermaid
flowchart LR
  Q[Question] --> G[Grammar from the schema]
  G --> M[gpt-6.1-sol, forced grammar tool call]
  M --> V[AST validator] --> S[Tenant scoping] --> X[Read-only sandboxed executor]
  X -->|error, empty or unknown literal| R[Repair turn] --> M
  X --> A[Answer or abstain]
```

1. **Grammar-constrained decoding.** A Lark grammar is built from the schema, so the model can only emit one read-only SELECT over real tables and columns with allowlisted functions.
2. **AST validator** (sqlglot): every identifier resolves in scope, hidden columns stay hidden, row limits are capped.
3. **Sandboxed executor**: read-only connection, an authorizer allowlist, timeouts and row and byte caps, in a separate worker process.
4. **Tenant scoping**: every tenant table is replaced by a subquery bound to the session's tenant, then re-proved; on PostgreSQL, row-level security enforces it a second time.

A failed, empty or suspicious result triggers a repair turn that tells the model what went wrong. The tuned configuration is deliberately simple: one candidate at medium reasoning effort, because ensembles, judges and schema linking measured within noise or worse on this benchmark.

## Quickstart

```bash
uv sync --frozen
make data          # BIRD Mini-Dev + dev databases (~1.15 GB, checksummed) and the seeded SaaS database
make catalog index # schema catalogs and retrieval indexes, replayed from the committed cache
make eval-offline  # replay every reported run from the cache, no API key needed
make demo          # web demo on http://127.0.0.1:8000
```

Ask a question (needs `OPENAI_API_KEY` in `.env` unless the request is already cached):

```bash
uv run text2sql ask "Which driver set the fastest lap speed?" --db formula_1
uv run text2sql ask "How many open tickets do we have per priority?" --db saas_crm --tenant 3
```

The MCP server in [mcp/](mcp/README.md) exposes `list_databases`, `describe_schema` and `ask_database` to any MCP client; every query still goes through the four layers, and the tenant comes from a server-side token, never from tool arguments.

## Stack

Python 3.12, OpenAI Responses API, Lark and llguidance, sqlglot, SQLite, PostgreSQL 18 with row-level security, FastAPI, a TypeScript MCP server (official SDK), Docker, uv, mypy strict, ruff, pytest and Hypothesis (about 2,400 Python tests and 63 TypeScript tests), GitHub Actions (9 workflows).

## Docs

- [docs/details.md](docs/details.md): full results and ablations, the safety breakdown by layer, the request flow, why grammar-constrained decoding, lessons learned, limitations and references
- [RESULTS.md](RESULTS.md): every run behind the numbers, with links to its report
- [EXPERIMENTS.md](EXPERIMENTS.md): the 14 tuning rounds on the dev split
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) and [docs/adr/](docs/adr/) (23 architecture decision records)

## License

MIT. See [LICENSE](LICENSE). To cite, use [CITATION.cff](CITATION.cff).
