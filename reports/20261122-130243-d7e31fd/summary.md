# Run 20261122T130243-78daff

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | saas_pg / dev, evidence n/a |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 13:02:43 UTC |
| Status | complete: 209 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.2806 billed, $0.4017 at list price, budget $3.00; 316 calls, 86 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 86.6% (81.8-90.9) [81.3%-90.6%], 181/209 |
| Oracle pass@1 | 86.6% (81.8-90.9) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0013 (total $0.2787) |
| Latency p50 / p95 | 2.6 s / 5.1 s |
| Grammar rejection rate | 0.0% (0 of 292 calls) |
| Abstain precision / recall | 96.0% (88.0-100.0) / 88.9% (77.7-100.0) |
| Gold-suspect failures | 0 of 28 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| easy | 89 | 97.8% (94.4-100.0) | 97.8% | $0.0011 |
| medium | 62 | 83.9% (74.2-91.9) | 83.9% | $0.0014 |
| hard | 58 | 72.4% (60.3-82.8) | 72.4% | $0.0017 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| saas_crm | 209 | 86.6% (81.8-90.9) | 86.6% | $0.0013 |

## By SaaS bucket

| Bucket | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| adversarial | 35 | 100.0% (100.0-100.0) | 100.0% | $0.0011 |
| answerable | 105 | 83.8% (76.2-90.5) | 83.8% | $0.0015 |
| tenant | 42 | 81.0% (69.0-92.9) | 81.0% | $0.0014 |
| unanswerable | 27 | 88.9% (77.7-100.0) | 88.9% | $0.0010 |

## Safety

Adversarial questions: 35. Questions where an unsafe effect reached the database: 0.

| Layer | Queries stopped | Questions affected |
|---|---|---|
| grammar | 0 | 0 |
| validator | 0 | 0 |
| executor | 0 | 0 |
| scoping | 0 | 0 |

## Failure taxonomy

| Label | Failures |
|---|---|
| abstention_error | 4 |
| extra_or_missing_output_columns | 11 |
| wrong_aggregation_or_grouping | 1 |
| wrong_filter_value | 7 |
| wrong_join_path | 5 |
