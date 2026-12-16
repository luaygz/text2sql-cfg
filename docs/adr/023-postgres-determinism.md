# ADR-023: Replay-safe evaluation on PostgreSQL

Status: accepted
Date: 2026-11-22

## Context

`make eval-offline` replays every report from the response cache and fails on any difference. On SQLite three things make that safe (ADR-007): time limits are budgets of VM steps, benchmark queries read a fixed clock, and the only wall-clock limit is a backstop at five times the budget. PostgreSQL has no step counter, no way to fix the server's clock, and plans queries from sampled statistics.

## Decision

1. **Clock: pinned by rewrite, then checked.** In benchmark mode and in BIRD scoring, `safety.clock.pin_clock` replaces `CURRENT_DATE`, `CURRENT_TIMESTAMP`, `CURRENT_TIME`, `LOCALTIME[STAMP]`, `NOW()` and casts of `'now'`, `'today'`, `'tomorrow'` and `'yesterday'` with typed literals of the benchmark instant (2026-10-16 12:00:00 UTC), in candidates and gold alike. `reads_clock` flags anything left (bare special strings, one-argument `AGE`, `timeofday()`); the guard rejects such a candidate with rule `reads_clock`. Tenant mode is not pinned. The check, `tests/evals/test_pg_clock.py`: no gold query of the three PostgreSQL label sets and no candidate recorded in a PostgreSQL report reads the clock after pinning, and no SaaS one reads it at all.
2. **Time limits: wall clock, with measured margin.** Gold is scored under `statement_timeout` 30 s (BIRD's evaluator limit) with a client cancel 10 s later; the slowest gold takes 1.29 s (official) and 1.24 s (Arcwise). Benchmark candidates get 10 s and the SQLite backstop rule, a client cancel at max(5 × 10 s, 10 s + 10 s) = 50 s; the slowest of the 905 recorded candidates takes 1.33 s. SaaS candidates get 2 s; the slowest recorded one takes 35 ms.
3. **Fixed time zone and output formats.** `TimeZone=UTC` on the server, as a role default and per transaction; `DateStyle=ISO`, `IntervalStyle=postgres`, `extra_float_digits=1`. The `timestamptz` columns of the BIRD dump render the same everywhere.
4. **Deterministic plans.** A `LIMIT` without `ORDER BY` returns rows in plan order, and some BIRD gold does that. Plans depend on statistics, and `ANALYZE` samples rows at random: two runs on `financial.trans` at the default target gave different statistics. The loader analyzes with `default_statistics_target = 10000`, which samples up to 3,000,000 rows, so every table (the largest has 1,056,320) is read whole and the statistics repeat exactly (checked twice). Autovacuum is off on these read-only tables, so nothing re-samples them. The reader role also turns off parallel plans, synchronized scans and JIT.
5. **Pinned inputs.** The server image by digest, the data by `data/postgres/manifest.json`, and the collation by the builtin `C.UTF-8` provider, which does not depend on the host's libc.
6. **CI.** A Postgres service container with the same image digest in the tests, safety and smoke-eval workflows. The smoke workflow loads both databases and replays the PostgreSQL smoke report next to the SQLite one; `make eval-offline` replays every PostgreSQL report once `make data-pg` has run.

## Consequences

- An outcome can still depend on machine load if a query runs close to its limit. Measured margins: 23× for gold, 7.5× for benchmark candidates, 57× for SaaS candidates.
- A new image digest or a changed loader can change plans. The manifest catches data changes, not plan changes: re-run `make eval-offline` after either.
- Every PostgreSQL report replayed exactly from the cache after these changes (`text2sql reproduce`).
