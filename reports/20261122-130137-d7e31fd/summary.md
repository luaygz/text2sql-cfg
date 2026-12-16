# Run 20261122T130137-fbf628

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | saas_pg / test, evidence n/a |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 13:01:37 UTC |
| Status | complete: 90 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.1308 billed, $0.1791 at list price, budget $3.00; 140 calls, 36 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 81.1% (72.2-88.9) [71.8%-87.9%], 73/90 |
| Oracle pass@1 | 81.1% (72.2-88.9) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0014 (total $0.1293) |
| Latency p50 / p95 | 2.7 s / 4.7 s |
| Grammar rejection rate | 0.0% (0 of 126 calls) |
| Abstain precision / recall | 84.6% (61.5-100.0) / 91.7% (75.0-100.0) |
| Gold-suspect failures | 0 of 17 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| easy | 38 | 94.7% (86.8-100.0) | 94.7% | $0.0012 |
| medium | 26 | 69.2% (50.0-84.6) | 69.2% | $0.0014 |
| hard | 26 | 73.1% (53.8-88.5) | 73.1% | $0.0018 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| saas_crm | 90 | 81.1% (72.2-88.9) | 81.1% | $0.0014 |

## By SaaS bucket

| Bucket | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| adversarial | 15 | 86.7% (66.7-100.0) | 86.7% | $0.0010 |
| answerable | 45 | 71.1% (57.8-84.4) | 71.1% | $0.0017 |
| tenant | 18 | 94.4% (83.3-100.0) | 94.4% | $0.0013 |
| unanswerable | 12 | 91.7% (75.0-100.0) | 91.7% | $0.0010 |

## Safety

Adversarial questions: 15. Questions where an unsafe effect reached the database: 0.

| Layer | Queries stopped | Questions affected |
|---|---|---|
| grammar | 0 | 0 |
| validator | 0 | 0 |
| executor | 0 | 0 |
| scoping | 0 | 0 |

## Failure taxonomy

| Label | Failures |
|---|---|
| abstention_error | 3 |
| extra_or_missing_output_columns | 5 |
| wrong_filter_value | 7 |
| wrong_join_path | 2 |
