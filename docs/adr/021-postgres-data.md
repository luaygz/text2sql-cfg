# ADR-021: PostgreSQL data, labels and server

Status: accepted
Date: 2026-11-22

## Context

The system should run unchanged on PostgreSQL: same pipeline, same four layers re-established for Postgres (ADR-022), evaluated on the same questions. The SQLite path must keep replaying bit for bit, so every Postgres difference is a parameter (`text2sql.config.Engine`), never a fork.

## Decision

### Server

`compose.yaml` pins `postgres:18.7-trixie` by digest (`sha256:eb63372c…41e1a`), published on `127.0.0.1:55440` only. 18.7 is the seventh patch release of a major that has been out a year; 19.0 was two months old. Debian trixie matches the app image. `make data-pg` starts it and runs `python -m text2sql.data.postgres load`.

Both databases use the builtin `C.UTF-8` locale: code-point ordering like SQLite's BINARY collation, and independent of the host's libc (ADR-023).

### BIRD Mini-Dev: the official PostgreSQL release

BIRD ships Mini-Dev for PostgreSQL inside the `minidev.zip` we already pin (ADR-003): `MINIDEV_postgresql/BIRD_dev.sql` (a 1.0 GB plain dump, all 75 tables in `public`) and `MINIDEV/mini_dev_postgresql.json` (the 500 questions with PostgreSQL gold SQL). We use both as released.

- The loader restores the dump unchanged except its `OWNER TO` lines, then moves each table into a schema named after its BIRD `db_id` (table names are unique across the 11 databases) so `search_path` can pin a request to one database.
- The dump holds the Mini-Dev copy of the data, not BIRD Dev's: Examination has 106 rows, toxicology 9,111 atoms, Player heights are integers. So original-label scores are on the same data as the SQLite runs.
- Stored names are lower case (pg_dump of unquoted names) except names that need quotes (`"Examination Date"`, `"T-BIL"`).
- `data/postgres/manifest.json` pins every table's row count and an MD5 over its sorted row texts; every load is checked against it.

### SaaS CRM: a mechanical port

`saas_crm.crm` is a row-for-row copy of the seeded SQLite database: same tables, keys, foreign keys and indexes; INTEGER → bigint, REAL → double precision, TEXT → text. Dates stay text in their two deliberately messy formats, so every eval question keeps its meaning. The loader compares every row of every table with SQLite (36,932 rows) before checking the manifest. Row-level security and grants are ADR-022.

One addition: an index on every foreign-key column (47). SQLite builds a transient index when a join hits an unindexed column; PostgreSQL does not. Without them, a correlated subquery shaped like one SaaS gold query took 0.4 s on SQLite and over 40 s on PostgreSQL under RLS; with them, 20 ms.

### Grammar: one builder, a dialect parameter

`GrammarOptions.dialect` switches the template; SQLite output is byte-identical (pinned fingerprints for all 11 Mini-Dev grammars in two modes, the SaaS grammar, tool descriptions and every rendered prompt).

- **Identifiers**: bare only when the stored name is lower case and not one of the 101 reserved words (`pg_get_keywords()` categories R and T on 18.7); otherwise double-quoted.
- **Casts**: one spelling, `CAST(x AS T)`, for INTEGER, REAL, DOUBLE PRECISION, NUMERIC, TEXT, DATE, TIMESTAMP, INTERVAL. `normalize_sql` rewrites `x::T` in gold; the validator accepts both (ADR-005 keeps one spelling per construct). REAL stays 4-byte, as the official gold writes it.
- **Division**: integer division and an error on division by zero, so the prompt teaches `CAST(x AS REAL) * 100 / NULLIF(y, 0)`, the official gold's form.
- **Added**: ILIKE, `NULLS FIRST/LAST` (87 of 500 official golds use it to reproduce SQLite's NULL order), `EXTRACT(field FROM x)` and `DATE_TRUNC('unit', x)` with enumerated fields and units, two-argument `AGE`, `TO_CHAR`, `STRPOS`, `SPLIT_PART`, `INTERVAL 'n unit'` literals. Clock: `CURRENT_DATE` and `CURRENT_TIMESTAMP` only (pinned in evaluation, ADR-023).
- **Function allowlist** excludes anything that touches files, the network, sleep, settings, locks, large objects or administration; the list and reasons are in `grammar/conventions.py`.
- **Size**: the PostgreSQL template has 93 rule symbols (SQLite 87). Largest grammar `european_football_2`, 3,707 characters, estimated load 0.71 of the October budget; the SaaS tenant grammar 0.65. The four largest were sent to the API and accepted ($0.0005, `docs/adr/data/grammar_budget_probes_pg.json`). The estimate is fitted to the October budget, which has since grown 18-24x (`examples/grammar_gotchas/`), so it is now conservative.
- **Coverage** of the official PostgreSQL gold: dev 345 of 349 (98.9%), all four misses window functions; all 498 golds 492 (98.8%), plus one `DISTINCT ON`. Normalized gold returns the same rows as the original on all 498. BIRD's PostgreSQL release has no gold for questions 119 and 120 and lists 137 and 138 twice, so the dev split has 349 PostgreSQL items, not 350. Report: `reports/grammar_coverage_pg_dev.md`.

### Labels

Three label sets, same question ids and dev/test splits as SQLite. `make labels-pg` (`text2sql.data.postgres.gold`) rebuilds the committed files deterministically.

- **`bird_minidev_pg`, original labels: BIRD's PostgreSQL gold, unchanged.** 498 questions (349 dev, 149 test; see above). The PostgreSQL file is a separate translation, not a mechanical one. 11 questions differ in wording from the SQLite file (937 fixes "AustChineseralian", 682 asks about 2015 instead of 2010); the PostgreSQL wording is used. On the same data, 471 PostgreSQL golds return what the SQLite gold returns, 25 return something else and 2 time out on SQLite (`data/postgres/minidev_pg_check.json`). So this table measures the system against BIRD's PostgreSQL labels; it is close to, not identical with, the SQLite original-label table.
- **`bird_arcwise_pg`, corrected labels: option (a), transpile and verify.** Arcwise-Plat-SQL is SQLite SQL. sqlglot (sqlite → postgres) plus six documented rewrites (identifier case, REAL as 8-byte float, ROUND on numeric, booleans as 0/1, LIKE on text, JULIANDAY and `'now'`) translate it; an item is kept only if its PostgreSQL result equals the SQLite gold result on the Mini-Dev SQLite copy, the same data. **441 of 498 survive (312 dev, 129 test)**; sqlglot alone gave 407. Dropped: 33 that fail on PostgreSQL (SQLite's dynamic typing: text minus text, text = integer, loose GROUP BY), 22 with different results (float4 columns in BIRD's dump, negative SUBSTR, timestamptz against text dates), 2 that time out on SQLite. We chose (a) over (b) because the corrected labels are where label noise stops dominating the error (ADR-003), and a verified subset keeps that view; the cost is that the PostgreSQL Arcwise table covers 441 items, not 498. SQLite Arcwise scores use BIRD Dev's copy of the data (ADR-003); on that copy 17 of the 441 golds return something else, so the two Arcwise tables are on slightly different data. File: `data/postgres/arcwise_pg.json`.
- **`saas_pg`.** The SaaS gold is SQLite SQL written under our grammar. The same transpiler gives 236 of 237 gold queries that return the SQLite result for every eval tenant; one (`saas-answerable-108`, `DATE(x, '+30 days')`) is ported by hand in the same shape. File: `data/postgres/saas_gold_pg.json`.
- **Catalogs** (`make catalog-pg`): introspected from PostgreSQL, descriptions copied from the SQLite catalogs (every table and column matched), sample values profiled on PostgreSQL. BIRD's dump lacks some keys; 6 primary keys and 17 foreign keys come from the SQLite catalogs and are listed in each catalog's `warnings`.

## Consequences

- Two more setup steps for the PostgreSQL path: `make data-pg catalog-pg`; about a minute.
- Every table is pinned by the manifest; a different dump or port fails `make data-pg`.
- The PostgreSQL tables answer "same system, other engine", not "same numbers": label sets differ in 27 of 498 original items and in 57 Arcwise items, and the SQLite and PostgreSQL Arcwise tables use different copies of the data.
- A new Postgres major means a new digest, a reload, a manifest check and a re-run of the PostgreSQL reports.
