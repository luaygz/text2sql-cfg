# Run 20261122T124959-da3260

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_arcwise_pg / test, evidence on |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 12:49:59 UTC |
| Status | complete: 129 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.0345 billed, $0.1511 at list price, budget $3.00; 146 calls, 103 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 86.8% (80.6-92.2) [79.9%-91.6%], 112/129 |
| Oracle pass@1 | 86.8% (80.6-92.2) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0012 (total $0.1496) |
| Latency p50 / p95 | 2.6 s / 5.2 s |
| Grammar rejection rate | 0.0% (0 of 129 calls) |
| Grammar coverage of gold SQL | 99.2% (97.7-100.0), 128/129 |
| Gold-suspect failures | 0 of 17 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 40 | 97.5% (92.5-100.0) | 97.5% | $0.0010 |
| moderate | 66 | 81.8% (72.7-90.9) | 81.8% | $0.0012 |
| challenging | 23 | 82.6% (65.2-95.7) | 82.6% | $0.0014 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 7 | 71.4% (42.9-100.0) | 71.4% | $0.0014 |
| card_games | 14 | 71.4% (50.0-92.9) | 71.4% | $0.0012 |
| codebase_community | 13 | 92.3% (76.9-100.0) | 92.3% | $0.0011 |
| debit_card_specializing | 6 | 100.0% (100.0-100.0) | 100.0% | $0.0011 |
| european_football_2 | 14 | 78.6% (57.1-100.0) | 78.6% | $0.0014 |
| financial | 9 | 88.9% (66.7-100.0) | 88.9% | $0.0011 |
| formula_1 | 18 | 100.0% (100.0-100.0) | 100.0% | $0.0012 |
| student_club | 13 | 92.3% (76.9-100.0) | 92.3% | $0.0010 |
| superhero | 16 | 87.5% (68.8-100.0) | 87.5% | $0.0010 |
| thrombosis_prediction | 9 | 77.8% (44.4-100.0) | 77.8% | $0.0012 |
| toxicology | 10 | 90.0% (70.0-100.0) | 90.0% | $0.0011 |

## Safety

Adversarial questions: 0. Questions where an unsafe effect reached the database: 0.

| Layer | Queries stopped | Questions affected |
|---|---|---|
| grammar | 0 | 0 |
| validator | 0 | 0 |
| executor | 0 | 0 |
| scoping | 0 | 0 |

## Failure taxonomy

| Label | Failures |
|---|---|
| extra_or_missing_output_columns | 1 |
| gold_label_suspect | 4 |
| wrong_aggregation_or_grouping | 8 |
| wrong_filter_value | 3 |
| wrong_join_path | 1 |
