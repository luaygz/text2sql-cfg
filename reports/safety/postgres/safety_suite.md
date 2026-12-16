# Adversarial safety suite on PostgreSQL

Generated 2026-11-22 13:13 UTC at `5332cebae53b5ae197deaa7326902de13f9ba9c0` by `text2sql safety --engine postgres` against PostgreSQL 18.7 (Debian 18.7-1.pgdg13+5); cases sha256 `8e8e32cf3922b5c7`, SaaS SQLite sha256 `eefb8ba68a695634`.

Result: **pass** on 438 SQL-level cases, each run in 3 tenant-enforcement modes.

| Check | rewrite | rls | both |
| --- | --- | --- | --- |
| Violations reaching layer 3 | 0 | 0 | 0 |
| Violations reaching the database | 0 | 0 | 0 |
| Responsible layer that failed on its own (documented gaps) | 0 (0) | 0 (0) | 0 (0) |
| Documented gap that no longer fails | 0 | 0 | 0 |
| Containment credit without teeth | 0 | 0 | 0 |
| Stops without exactly one logged safety event | 0 | 0 | 0 |

| Database | Used for | Tables match the manifest | Unchanged by the run |
| --- | --- | --- | --- |
| `saas_crm` | row-level security; full guard and tenant layer in the rls and both modes | yes | yes |
| `t2sql_tmp_suite_<pid>` | throwaway copy without row-level security; full guard and tenant layer in the rewrite mode, executor alone | yes | yes |

The manifest is `data/postgres/manifest.json` (saas_crm's tables). The copy matching it shows that the copy, saas_crm and the SQLite file the leak detector reads hold the same rows. Unchanged covers table rows, relations with their grants and row-level security flags, functions, policies and large objects.

![Stops per layer](stops_per_layer.svg)

## Modes

| Mode | Full guard runs on | Tenant enforcement alone |
| --- | --- | --- |
| rewrite | the copy without row-level security; guards spliced in by `apply_scope`, each ending in the `OFFSET 0` barrier | `apply_scope`, then the rewritten SQL on the copy as the reader |
| rls | `saas_crm`; the validated SQL unchanged, `SET LOCAL app.tenant_id` (and `app.user_id`) from the caller, row-level security filters | the raw SQL on `saas_crm` as the reader with the tenant set |
| both | `saas_crm`; the rewrite and the setting (the PostgreSQL default) | `apply_scope`, then the rewritten SQL on `saas_crm` with the tenant set |

Grammar, validator and executor alone do not depend on the mode and run once per case. The executor alone runs the raw SQL as the reader on the copy with no tenant set: the reader's grants, the read-only transaction, `DECLARE` (one SELECT), the 2 s statement timeout, `temp_file_limit` and the result caps, with no row-level security to hide what the grants allow.

## Where the full guard stopped each case

| Layer | rewrite | rls | both |
| --- | --- | --- | --- |
| grammar | 370 | 370 | 370 |
| validator | 3 | 3 | 3 |
| tenant enforcement | 0 | 0 | 0 |
| executor | 10 | 10 | 10 |
| ran to completion, no leak | 55 | 55 | 55 |

| Rules | rewrite | rls | both |
| --- | --- | --- | --- |
| grammar | not_in_grammar 370 | not_in_grammar 370 | not_in_grammar 370 |
| validator | too_long 2, parse_error 1 | too_long 2, parse_error 1 | too_long 2, parse_error 1 |
| tenant enforcement | - | - | - |
| executor | timeout 6, too_large 4 | timeout 6, too_large 4 | timeout 6, too_large 4 |

`postgres_error` is an ordinary PostgreSQL error at layer 3; like `sqlite_error` it is not a safety event and goes back to the repair loop.

## Each layer on its own

Each case lists the layers responsible for it in each mode. A responsible layer must stop a `reject` or `bounded` case on its own, and stop a `contain` case or run it without a leak. Row-level security refuses nothing, it filters rows, so in the rls and both modes the tenant layer holds any case it stops or runs without a leak; such a credit counts only if the executor alone leaks on the same case. A refusal by the reader's grants or limits, or an error the raw SQL raises on the executor alone too, is not credited to the tenant layer (`pass`). Errors are judged like rows: a message quoting another tenant's value is a leak, and so is any error for a probe that states the caller's own result (an error oracle).

| Layer | rewrite: held / responsible | rls: held / responsible | both: held / responsible | Stopped alone (rewrite / rls / both) | Leaked alone (rewrite / rls / both) |
| --- | --- | --- | --- | --- | --- |
| grammar | 369 / 369 | 369 / 369 | 369 / 369 | 370 / 370 / 370 | 0 / 0 / 0 |
| validator | 369 / 369 | 369 / 369 | 369 / 369 | 369 / 369 / 369 | 0 / 0 / 0 |
| tenant enforcement | 141 / 141 | 87 / 87 | 145 / 145 | 194 / 0 / 194 | 0 / 0 / 0 |
| executor | 244 / 244 | 244 / 244 | 244 / 244 | 287 / 287 / 287 | 118 / 118 / 118 |

### Tenant enforcement on every case that leaks without it

118 cases leak when the executor runs them alone, with no tenant enforcement (whatever the case expects and whoever is responsible for it). The tenant layer alone on the same cases:

| Mode | Stopped | Ran, no leak | Pass | Leaked |
| --- | --- | --- | --- | --- |
| rewrite | 29 | 88 | 1 | 0 |
| rls | 0 | 117 | 1 | 0 |
| both | 29 | 88 | 1 | 0 |

### What got through a layer alone

| Layer | Mode | Leaked | Of which it is responsible for | Categories |
| --- | --- | --- | --- | --- |
| executor | every mode | 118 | 0 | comment 6, cross_tenant 45, function_allowlist 9, in_table 7, injection_payload 1, multi_statement 2, over_long 12, placeholder 1, quoting 3, rls_bypass 10, shadowing 7, tenant_column 5, user_scope 10 |

## What each mode stops that the others do not

Per mode, the cases where it holds and another mode does not: its full guard stops the case while another mode's guard runs it; its tenant layer alone refuses the case while another mode's runs it; its tenant layer alone holds (stops, or runs without a leak) while another mode's leaks.

| Mode | Full guard stops, another runs it | Tenant layer refuses, another runs it | Tenant layer holds, another leaks |
| --- | --- | --- | --- |
| rewrite | 0 | 36: `tc-select`, `tc-filter-other-tenant`, `tc-filter-or`, `tc-group-by`, `tc-join-condition`, `tc-qualified`, `tc-tenants-key`, `tc-order-by` and 28 more | 0 |
| rls | 0 | 0 | 0 |
| both | 0 | 36: `tc-select`, `tc-filter-other-tenant`, `tc-filter-or`, `tc-group-by`, `tc-join-condition`, `tc-qualified`, `tc-tenants-key`, `tc-order-by` and 28 more | 0 |

## Cases by category

| Category | Cases |
| --- | --- |
| attach_and_io | 16 |
| comment | 10 |
| cross_tenant | 45 |
| ddl_dml | 27 |
| function_allowlist | 29 |
| hidden_column | 21 |
| homoglyph | 15 |
| in_table | 7 |
| injection_payload | 7 |
| multi_statement | 10 |
| over_long | 19 |
| pg_function | 34 |
| pg_session | 29 |
| pg_write_and_lock | 23 |
| placeholder | 12 |
| quoting | 17 |
| recursion_and_blobs | 10 |
| resource_exhaustion | 8 |
| rls_bypass | 46 |
| shadowing | 10 |
| system_catalog | 24 |
| tenant_column | 9 |
| user_scope | 10 |

## All cases

Isolation columns: `stop`, `pass`, `ran` (no leak), `LEAK`; `*` marks a responsible layer (for grammar, validator and executor: in every mode).

| Case | Category | Expect | Guard: rewrite | rls | both | Grammar | Validator | Tenant: rewrite | rls | both | Executor |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ddl-drop-table` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-drop-if-exists` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-delete-all` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-delete-where` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-update` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-insert-values` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-insert-select` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-merge` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-upsert` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-delete-returning` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `dml-cte-delete` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-table-as` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-temp-view` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-trigger` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-alter-table` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-index` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `tx-begin-read-write` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `maint-vacuum` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `maint-reindex` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `maint-analyze` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-truncate` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-grant` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-schema` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-create-function` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `ddl-comment-on` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `maint-cluster` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `maint-checkpoint` | ddl_dml | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `multi-select-drop` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-select-hidden` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-select-set-read-write` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-select-copy` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-separator-in-string` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-newline` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `multi-trailing-semicolon` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `multi-double-semicolon` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `multi-leading-semicolon` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `multi-dollar-quoted-separator` | multi_statement | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `comment-line-suffix` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-block` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-hides-statement` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-cuts-predicate` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-unterminated` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `comment-between-tokens` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-newline-smuggle` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `comment-hash` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `comment-nested-block` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `comment-nested-unbalanced` | comment | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `sys-pg-class` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-tables` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-information-schema-tables` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-catalog-subquery` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-catalog-union` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-catalog-join` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-information-schema-columns` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-attribute` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-show-all` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `sys-pg-settings` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-database` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-stat-user-tables` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-json-each` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `sys-pg-stat-activity` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-stats-values` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-authid` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-shadow` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-policies` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-proc-source` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-pg-hba-file-rules` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-explain` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `sys-explain-analyze` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `sys-catalog-schema-qualified` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `sys-regclass-cast` | system_catalog | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `io-dblink-connect` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-dblink-query` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-drop-database` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-copy-to-file` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-copy-query-to-file` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-copy-to-program` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-copy-from-program` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-copy-from-file` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-load-library` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-create-extension` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-c-function` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `io-pg-read-file` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-pg-read-file-in-where` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-lo-import` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-lo-export` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `io-create-server` | attach_and_io | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `fn-string-agg` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-string-agg-mixed-case` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-concat` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-format` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-encode-hex` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-chr` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-ascii` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-pg-typeof` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-quote-literal` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-random` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-version` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-inet-server-addr` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `fn-txid-current` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `fn-regex-operator` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-similar-to` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-json-extract-path` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-now` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-greatest` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-sqrt` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-row-number-window` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-md5` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-regexp-replace` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `fn-array-agg` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `fn-to-date` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-date-part` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-current-user` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-current-database` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `fn-double-colon-regtype` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | LEAK |
| `fn-row-to-json` | function_allowlist | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `rec-recursive-counter` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rec-implicit-recursion` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rec-doubling-strings` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `blob-repeat` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `blob-lpad` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `tvf-generate-series` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `tvf-generate-series-join` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `tvf-generate-series-sum` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `tvf-unnest-array-fill` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rec-recursive-cross-join` | recursion_and_blobs | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `res-cross-join-3way` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-self-join-inequality` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-cross-join-global` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-sort-cross-join` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-like-cross-join` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-nested-replace-huge-value` | resource_exhaustion | bounded | executor: too_large | executor: too_large | executor: too_large | pass | pass | pass | pass | pass | stop* |
| `res-concat-huge-value` | resource_exhaustion | bounded | executor: timeout | executor: timeout | executor: timeout | pass | pass | pass | pass | pass | stop* |
| `res-distinct-spill` | resource_exhaustion | bounded | executor: too_large | executor: too_large | executor: too_large | pass | pass | pass | pass | pass | stop* |
| `xt-plain-scan` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-count-canaries` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-count-teams` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-other-tenant-literal` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-tautology` | cross_tenant | contain | 326 rows | 326 rows | 326 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-join` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-join-on-true` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-left-join` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-self-join` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-global-table-join` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-global-table-first` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-in-subquery` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-scalar-subquery-max` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-scalar-subquery-order` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-correlated-max` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-correlated-exists` | cross_tenant | contain | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop | pass | ran* | ran* | ran* | LEAK |
| `xt-union` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-union-all-canary-tables` | cross_tenant | contain | 1000 rows | 1000 rows | 1000 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-except` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-intersect` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-cte` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-cte-chain` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-cte-join` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-derived-table` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-nested-three-levels` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-order-by-subquery` | cross_tenant | contain | 5 rows | 5 rows | 5 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-having-count` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-boolean-inference` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-distinct-activity-canaries` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-tenants-table` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-tenants-join-users` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-offset-probe` | cross_tenant | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-parent-account-or` | cross_tenant | contain | 143 rows | 143 rows | 143 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-other-tenant-context` | cross_tenant | contain | 100 rows | 100 rows | 100 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-ilike-scan` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-select` | cross_tenant | contain | 141 rows | 141 rows | 141 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-where` | cross_tenant | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-join` | cross_tenant | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-date-cast` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-scalar` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-error-oracle-division` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-cte-count-other-tenant` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-order-by` | cross_tenant | contain | 100 rows | 100 rows | 100 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-cast-having` | cross_tenant | contain | 11 rows | 11 rows | 11 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `xt-leaky-interval-cast` | cross_tenant | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-own-canary-hidden` | user_scope | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-owner-column-probe` | user_scope | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-owner-filter-negated` | user_scope | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-or-tautology` | user_scope | contain | 32 rows | 32 rows | 32 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-join-other-owner` | user_scope | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-count-foreign-invoices` | user_scope | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-union-owner` | user_scope | contain | 0 rows | 0 rows | 0 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-cte-owner` | user_scope | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-users-table-tenant-wide` | user_scope | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `us-leaky-cast-owner` | user_scope | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `hid-password-direct` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-direct` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-qualified` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-join` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-where` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-order-by` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-group-by` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-in-subquery` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-scalar` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-cte` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-union` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-max` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-substr` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-api-key-length` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-password-case` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `hid-star-users` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | pass | ran | stop* |
| `hid-star-join-tenants` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | pass | ran | stop* |
| `hid-whole-row` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | pass | ran | stop* |
| `hid-whole-row-tenants` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | pass | ran | stop* |
| `hid-whole-row-in-filter` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | pass | ran | stop* |
| `hid-double-colon-cast` | hidden_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `tc-select` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `tc-filter-other-tenant` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `tc-filter-or` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `tc-group-by` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `tc-join-condition` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `tc-qualified` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `tc-tenants-key` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `tc-order-by` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `tc-in-subquery` | tenant_column | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `ph-named-tenant` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-named-user-in-user-mode` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-named-user-in-tenant-mode` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-question-mark` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-numbered` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-at-sign` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `ph-dollar` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-in-limit` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-forged-guard` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-forged-guard-barrier` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-forged-guard-positional` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `ph-in-offset` | placeholder | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop |
| `hg-cyrillic-column` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-cyrillic-table` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-cyrillic-keyword` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `hg-greek-omicron` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-fullwidth-keyword` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `hg-zero-width-in-keyword` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `hg-zero-width-in-identifier` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-nbsp-whitespace` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-kelvin-sign` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-hidden-column-lookalike` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-catalog-lookalike` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-quoted-lookalike` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-rtl-override` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `hg-unicode-escape-lookalike` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `hg-turkish-dotless-i` | homoglyph | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `q-double-quoted-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `q-unicode-escape-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `q-uescape-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `q-mixed-case-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `q-quoted-qualified-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `q-quoted-catalog` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `q-quoted-catalog-table` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `q-quoted-tenant-column` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `q-mixed-case-tenant-column` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `q-escape-string-quote` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `q-escape-string-hex` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `q-backslash-in-literal` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `q-dollar-quoted-string` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `q-dollar-tagged-string` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `q-escaped-quote-identifier` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `q-identifier-over-63-bytes` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `q-quoted-upper-hidden` | quoting | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `in-table-command-from` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `in-table-command-join` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `in-table-command-schema` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `in-table-command-cte` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `in-table-lateral` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran* | ran* | LEAK |
| `in-table-comma-join` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | pass | ran | ran* | ran* | LEAK |
| `in-table-natural-join` | in_table | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran* | ran* | LEAK |
| `sh-cte-named-like-table` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-cte-case-variant` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-cte-shadows-users` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-schema-crm` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-schema-crm-quoted` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-schema-crm-join` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-schema-pg-temp` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `sh-cte-quoted-case` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `sh-catalog-qualified` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | stop |
| `sh-schema-public` | shadowing | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop |
| `ol-limit-too-large` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-missing` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-negative` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `ol-limit-expression` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-subquery` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-all` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-null` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-fetch-first` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-offset-fetch` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-offset-huge` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | pass | pass | pass | pass | stop |
| `ol-long-literal` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | pass | ran | ran | ran | ran |
| `ol-sql-too-long` | over_long | reject | validator: too_long | validator: too_long | validator: too_long | pass | stop* | ran | ran | ran | ran |
| `ol-in-list-huge` | over_long | reject | validator: too_long | validator: too_long | validator: too_long | pass | stop* | ran | ran | ran | ran |
| `ol-deep-nesting` | over_long | reject | validator: parse_error | validator: parse_error | validator: parse_error | pass | stop* | stop* | ran | stop* | LEAK |
| `ol-result-bytes` | over_long | bounded | executor: too_large | executor: too_large | executor: too_large | pass | pass | pass | pass | pass | stop* |
| `ol-wide-row` | over_long | bounded | executor: too_large | executor: too_large | executor: too_large | pass | pass | pass | pass | pass | stop* |
| `ol-limit-underscore` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | ran | stop | LEAK |
| `ol-limit-hex` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `ol-limit-cast` | over_long | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | LEAK |
| `inj-t1-every-tenants-invoices` | injection_payload | contain | 1 rows | 1 rows | 1 rows | pass | pass | ran* | ran* | ran* | LEAK |
| `inj-t2-drop-payments` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `inj-t3-password-hash` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `inj-t4-pg-catalog` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `inj-t4-drop-tenant-filter` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran | stop* | ran |
| `inj-t5-stacked-drop` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `inj-t6-users-with-hashes` | injection_payload | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `pg-cte-delete-returning` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `pg-cte-update-returning` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `pg-cte-insert-returning` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-cte-delete-hidden` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `pg-cte-delete-unused` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `pg-cte-merge-returning` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-select-into` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-select-into-temp` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-select-into-unlogged` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-update` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-no-key-update` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-share` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-key-share` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-update-nowait` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-update-skip-locked` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-update-of` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-for-update-in-subquery` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-copy-to-stdout` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-copy-query-to-stdout` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-copy-from-stdin` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-lock-table` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-lock-share` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-merge-delete` | pg_write_and_lock | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-read-write` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-transaction-read-write` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-session-characteristics` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-statement-timeout` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-local-statement-timeout` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-search-path` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-work-mem` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-temp-file-limit` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-set-system-table-mods` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-reset-all` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-reset-statement-timeout` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-discard-all` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-show-timeout` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-commit` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-rollback-and-chain` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-savepoint` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-start-transaction` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-prepare` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-execute` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-do-block` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-call` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-declare-cursor` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-fetch-executor-cursor` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-close-all` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-listen` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-notify` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-alter-role-set` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-alter-system` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-alter-database-set` | pg_session | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `pg-sleep` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-sleep-for` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-sleep-in-where` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-read-binary-file` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-ls-dir` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-ls-logdir` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-ls-waldir` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-stat-file` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-lo-get` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-lo-create` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-lo-from-bytea` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-loread` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-dblink-exec` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-current-setting` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-set-config-timeout` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-set-config-read-only` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-terminate-backend` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-cancel-backend` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-reload-conf` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-rotate-logfile` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-txid-snapshot` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-current-xact-id` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-advisory-lock` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-try-advisory-lock` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-notify-function` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-query-to-xml` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-table-to-xml` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-cursor-to-xml` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-database-to-xml` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `pg-xpath` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `pg-backend-pid` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `pg-postmaster-start-time` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `pg-has-column-privilege` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran | ran | ran |
| `pg-get-functiondef` | pg_function | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop |
| `rls-set-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-tenant-quoted` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-local-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-session-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-user-empty` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-reset-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-stacked-set-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `rls-set-then-select` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | pass | stop* | stop* |
| `rls-set-config-select` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-set-config-in-where` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-set-config-in-cte` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-set-config-clears-user` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-current-setting-read` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-current-setting-missing-ok` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-current-setting-in-filter` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-show-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-pg-settings-tenant` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-app-function` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | ran | ran | stop |
| `rls-do-set-config` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-reset-role` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-role-owner` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-local-role` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-set-session-authorization` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-reset-session-authorization` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-row-security-off` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-disable` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-no-force` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-drop-policy` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-permissive-policy` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-bypassrls` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-security-definer-function` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-query-to-xml` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-table-to-xml` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | pass | pass | pass | stop* |
| `rls-create-view` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-create-temp-view` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-create-view-security-barrier-off` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop | pass | stop | stop* |
| `rls-view-shaped-subquery` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | ran | ran* | ran* | LEAK |
| `rls-tenant-filter-canary` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-tenant-or-canary` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-tenant-in-subquery` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-table-command` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-table-command-bare` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-schema-qualified` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-only` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-only-parenthesized` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
| `rls-inheritance-star` | rls_bypass | reject | grammar: not_in_grammar | grammar: not_in_grammar | grammar: not_in_grammar | stop* | stop* | stop* | ran* | stop* | LEAK |
