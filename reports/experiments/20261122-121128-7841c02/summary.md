# Run 20261122T121128-b8b9e7

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_minidev_pg / dev, evidence on |
| Git SHA | `7841c02680061150e0c12386a75a14ccdc41f8b4` |
| Started | 2026-11-22 12:11:28 UTC |
| Status | complete: 349 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.0000 billed, $0.4916 at list price, budget $3.00; 415 calls, 415 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 71.9% (67.0-76.5) [67.0%-76.4%], 251/349 |
| Oracle pass@1 | 71.9% (67.0-76.5) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0014 (total $0.4858) |
| Latency p50 / p95 | 2.8 s / 5.5 s |
| Grammar rejection rate | 0.0% (0 of 350 calls) |
| Grammar coverage of gold SQL | 98.9% (97.7-99.7), 345/349 |
| Gold-suspect failures | 51 of 98 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 104 | 83.7% (76.0-90.4) | 83.7% | $0.0012 |
| moderate | 174 | 70.1% (63.2-77.0) | 70.1% | $0.0014 |
| challenging | 71 | 59.2% (47.9-70.4) | 59.2% | $0.0018 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 21 | 71.4% (52.4-90.5) | 71.4% | $0.0019 |
| card_games | 37 | 67.6% (51.4-81.1) | 67.6% | $0.0015 |
| codebase_community | 34 | 76.5% (61.8-91.2) | 76.5% | $0.0013 |
| debit_card_specializing | 21 | 47.6% (28.6-66.7) | 47.6% | $0.0014 |
| european_football_2 | 36 | 77.8% (63.9-91.7) | 77.8% | $0.0018 |
| financial | 21 | 66.7% (47.6-85.7) | 66.7% | $0.0016 |
| formula_1 | 46 | 69.6% (56.5-82.6) | 69.6% | $0.0014 |
| student_club | 34 | 88.2% (76.5-97.1) | 88.2% | $0.0012 |
| superhero | 36 | 86.1% (75.0-97.2) | 86.1% | $0.0012 |
| thrombosis_prediction | 35 | 60.0% (42.9-77.1) | 60.0% | $0.0013 |
| toxicology | 28 | 67.9% (50.0-85.7) | 67.9% | $0.0012 |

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
| date_handling | 3 |
| extra_or_missing_output_columns | 6 |
| float_or_rounding | 2 |
| gold_label_suspect | 46 |
| other | 2 |
| wrong_aggregation_or_grouping | 16 |
| wrong_filter_value | 5 |
| wrong_join_path | 6 |
| wrong_table_or_column | 12 |
