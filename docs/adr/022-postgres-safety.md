# ADR-022: The four safety layers on PostgreSQL, plus row-level security

Status: accepted
Date: 2026-11-22

## Context

On SQLite, layer 3 is a read-only file behind an authorizer callback that sees every table, column and function a statement touches (ADR-007). PostgreSQL has no authorizer. It has roles, grants, read-only transactions, per-statement limits and row-level security (RLS). Each layer has to hold alone on the cases it owns, as on SQLite (ADR-015), and tenant isolation should not rest on the AST rewrite alone.

## Decision

### Database side (`text2sql.data.postgres.roles`)

- **Roles.** `t2sql_owner` owns every table and cannot log in. `t2sql_reader` is the only role that runs model SQL: LOGIN, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOINHERIT, NOREPLICATION, NOBYPASSRLS, connection limit 40, member of nothing (so `SET ROLE` has nowhere to go).
- **Role defaults** (they hold even if the executor forgot to set them): `default_transaction_read_only=on`, `statement_timeout=2s`, `idle_in_transaction_session_timeout=5s`, `lock_timeout=500ms`, `work_mem=16MB`, `temp_file_limit=64MB`, `TimeZone=UTC`, no parallel plans, empty `search_path` in `bird_minidev` (nothing resolves until the executor pins the request's schema).
- **Grants.** CONNECT on the two databases, USAGE on their schemas, SELECT on their tables. SaaS tables are granted column by column: hidden columns (`users.password_hash`, `tenants.api_key`) are not granted, so reading one is a permission error, the Postgres counterpart of the SQLite authorizer's column check.
- **PUBLIC loses** database CONNECT and TEMP, the `public` schema, every `pg_catalog` and `information_schema` table, and EXECUTE on functions that sleep, read files or directories, use large objects, take advisory locks, read or change settings (`current_setting`, `set_config`), signal backends, expose transaction ids, or run SQL from a string (`query_to_xml`). Revoking catalog reads costs nothing at run time: the planner reads catalogs internally, without ACL checks.

### Row-level security: a second, independent tenant enforcement

- Every tenant table has `ENABLE` and `FORCE ROW LEVEL SECURITY` and one policy `tenant_isolation`, `FOR SELECT TO t2sql_reader USING (tenant_id = (SELECT app.tenant_id()))`, plus `AND ((SELECT app.user_id()) IS NULL OR owner_user_id = (SELECT app.user_id()))` on owner tables. Global tables (currencies, countries, industries, plans) have none. The scalar subqueries make each function run once per query (an InitPlan) instead of once per row: 20 ms instead of 130 ms on a correlated gold-shaped query.
- The server sets `SET LOCAL app.tenant_id` (and `app.user_id` in user mode) from the authenticated `ScopeContext` inside the query's transaction. The value is an `int` by type; nothing from the question or the SQL reaches it.
- `app.tenant_id()` and `app.user_id()` are `SECURITY DEFINER` functions owned by `t2sql_owner` that read the setting with `current_setting(name, true)`. The reader therefore needs EXECUTE on neither `current_setting` nor `set_config`, and both are revoked from PUBLIC: model SQL cannot read or change its tenant even in RLS-only mode. An unset or empty setting is NULL and matches no row.
- The reader owns nothing and has no BYPASSRLS; `FORCE` would bind the owner too.
- No views, so no `security_barrier` views are needed. RLS policies are themselves security barriers: PostgreSQL never evaluates a leaky user predicate (one calling a function not marked `LEAKPROOF`, such as a failing cast) on rows the policy hides, so an error message cannot quote another tenant's value.

### Layer 2: the validator on the postgres dialect

- sqlglot's postgres dialect; unquoted names fold to lower case, quoted names compare exactly, as PostgreSQL does.
- New rule ids (`PgRule`): `data_modifying_cte`, `select_into`, `locking_clause`, `copy`, `lock`, `session_setting` (SET/RESET), `role_change` (SET ROLE, RESET ROLE, SET SESSION AUTHORIZATION), `function_denied`. Each of these statements was already rejected as "not a SELECT"; the explicit ids make the safety report say which defence fired.
- `function_denied` checks every name followed by `(` in the tokens, so quoted and schema-qualified spellings (`"pg_sleep"(1)`, `pg_catalog.set_config(...)`) are caught. It covers sleep, file, large-object, dblink, setting, signalling, transaction-id, advisory-lock and `*_to_xml` functions, ahead of the allowlist.
- `pg_*`, `pg_catalog.*` and `information_schema.*` relations are `system_table`; their allowlist is empty.
- `generate_series` and other row generators and `WITH RECURSIVE` are rejected outright. SQLite bounds them with a VM-step budget; PostgreSQL has none, so their row budget is zero.
- Parser differentials are rejected rather than reconciled: `E''`, `U&''`, dollar-quoted, bit and hex strings, backslashes in literals, names over 63 bytes (PostgreSQL truncates them), `1_000` and `0o17` (one number to PostgreSQL 16+, number plus alias to sqlglot), unquoted reserved words as names (sqlglot reads `FROM (TABLE deals)` as a table called TABLE), and `DATE_PART`/`CONVERT` (silently renamed by sqlglot).
- Accepted: what the PostgreSQL grammar emits, plus `::` casts to the same types. On the 500 official gold queries it accepts 489; the 11 rejections are window functions, `DISTINCT ON`, `NOW()`, `SUBSTRING` and `DATE()`, none of which the grammar can produce.

### Layer 4: the AST rewrite, now with a barrier

The rewrite and its proof (ADR-002) are unchanged, except that a PostgreSQL guard ends in `OFFSET 0` and `verify_scope` requires it. A plain derived table can be pulled up into the outer query, and the planner may then evaluate a leaky predicate before the tenant filter. Measured on a copy without RLS: `WHERE to_date(name, 'Month') IS NULL` against a plain guard returned an error quoting tenant 1's canary to tenant 2; with `OFFSET 0` the error quotes only the caller's own rows. Failing casts did not leak either way, because the planner happened to evaluate the cheaper tenant filter first. Cost on 29 SaaS queries: p50 2.42 ms vs 2.18 ms, p95 16.3 vs 5.3 ms.

Identity parameters are found on sqlglot's postgres tokens and bound as `$1`/`$2` through psycopg's raw cursor, so no value is spliced into the text and `%` in a literal means nothing to the driver.

### Layer 3: `PostgresExecutor`

- One `psycopg_pool` pool per connection string, as `t2sql_reader`. `DISCARD ALL` before a connection is reused, so no `SET LOCAL` or prepared state survives a query.
- Per query: `BEGIN READ ONLY` and `SET LOCAL statement_timeout, lock_timeout, idle_in_transaction_session_timeout, work_mem, search_path, TimeZone` (plus the tenant settings) in one batch; `DECLARE ... NO SCROLL CURSOR`; `FETCH` up to `max_rows + 1` with the SQLite sandbox's own byte accounting; `ROLLBACK`.
- `DECLARE` always goes over the extended protocol. psycopg uses the simple protocol for parameterless statements, and then `SELECT 1; SELECT 2` ran both statements; found while testing and fixed.
- Interactive requests: `statement_timeout` 2 s and a client cancel at 3 s. Evaluation: the same `kill_after` backstop as SQLite (ADR-023).
- Errors: cancellation → `QueryTimeout`; permission denied → `AccessDenied` (READ, FUNCTION, ...); read-only transaction → `AccessDenied('WRITE')`; out of memory or temp-file limit → `ResultTooLarge`; anything else → `QueryFailed` with the primary message only, never DETAIL or CONTEXT, which can quote data.

### Tenant enforcement modes

`QueryGuard(tenant_enforcement=...)`: `rewrite` (AST guards; for a database without RLS), `rls` (the validated SQL runs unchanged under `SET LOCAL app.tenant_id`), `both` (the PostgreSQL default).

### Results (`make safety-pg`, `reports/safety/postgres/`)

438 cases: each of the 225 SQLite attacks (same id, or a named PostgreSQL replacement where the attack is SQLite-only) plus PostgreSQL-specific ones, 132 of them in four new categories (writes and locks, session settings and roles, denied functions, RLS bypass). Each runs in all three modes. No violation reached layer 3 or the database in any mode. Under the full guard the first stop is the same in every mode: grammar 370, validator 3, executor 10; 55 ran without a leak.

| Layer alone | rewrite | rls | both |
| --- | --- | --- | --- |
| grammar | 369 / 369 | 369 / 369 | 369 / 369 |
| validator | 369 / 369 | 369 / 369 | 369 / 369 |
| tenant enforcement | 141 / 141 | 87 / 87 | 145 / 145 |
| executor | 244 / 244 | 244 / 244 | 244 / 244 |

- 118 cases leak when run as the reader with no tenant enforcement; the tenant layer alone held 117 of them in every mode (the last fails without enforcement too, so it is not credited).
- RLS alone refuses no statement: it filters rows. The rewrite also refuses 36 cases RLS runs without a leak (tenant-column reads, `TABLE crm.deals`, `crm.deals`, `ONLY`, shadowing CTEs).
- `SET app.tenant_id`, stacked statements, data-modifying CTEs and hidden columns are stopped at layer 3 even with every other layer off: `DECLARE` takes one SELECT, the transaction is read-only, and grants and revoked EXECUTE do the rest.
- Without enforcement, failing casts quote other tenants' canaries in their error text. The barrier and the policies contained every such probe.
- Found and fixed while porting: `FROM deals*` (PostgreSQL inheritance) passed the validator, because sqlglot drops the star; it is now rejected.
- Layer 3 has no function allowlist on PostgreSQL: `version()` or `pg_typeof` run if layers 1 and 2 are off. Its ownership in the suite is limited to the revoked functions.

## Consequences

- Tenant isolation on PostgreSQL holds if either the rewrite or RLS holds.
- `rls` against a database without RLS returns every tenant's rows; the guard cannot see that. Choosing the mode is configuration, and `both` is the default.
- PostgreSQL has no per-value length limit like SQLite's: a value can grow to 1 GB server-side (nested `REPLACE`) before the result caps apply; `statement_timeout`, `work_mem` and `temp_file_limit` bound it.
- All BIRD schemas are granted to the reader, so only the validator's schema-qualifier rule keeps a request inside its own BIRD database. BIRD holds no secrets; the SaaS database is a separate database.
- No authorizer callback: layer 3 sees grants, not individual column reads of a statement it allowed.
