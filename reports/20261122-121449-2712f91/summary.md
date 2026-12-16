# Run 20261122T121449-4f1a21

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_minidev_pg / dev, evidence on |
| Git SHA | `2712f913b7dd33ba155be3a771257c97b25529d9` |
| Started | 2026-11-22 12:14:49 UTC |
| Status | complete: 349 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.4919 billed, $0.4948 at list price, budget $3.00; 419 calls, 35 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 71.6% (66.8-76.2) [66.7%-76.1%], 250/349 |
| Oracle pass@1 | 71.6% (66.8-76.2) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0014 (total $0.4887) |
| Latency p50 / p95 | 2.8 s / 5.4 s |
| Grammar rejection rate | 0.0% (0 of 351 calls) |
| Grammar coverage of gold SQL | 98.9% (97.7-99.7), 345/349 |
| Gold-suspect failures | 53 of 99 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 104 | 84.6% (77.9-91.3) | 84.6% | $0.0014 |
| moderate | 174 | 70.1% (63.2-77.0) | 70.1% | $0.0014 |
| challenging | 71 | 56.3% (45.1-67.6) | 56.3% | $0.0014 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 21 | 66.7% (47.6-85.7) | 66.7% | $0.0018 |
| card_games | 37 | 67.6% (51.4-81.1) | 67.6% | $0.0014 |
| codebase_community | 34 | 79.4% (64.7-91.2) | 79.4% | $0.0013 |
| debit_card_specializing | 21 | 52.4% (33.3-71.4) | 52.4% | $0.0014 |
| european_football_2 | 36 | 75.0% (61.1-88.9) | 75.0% | $0.0018 |
| financial | 21 | 66.7% (47.6-85.7) | 66.7% | $0.0016 |
| formula_1 | 46 | 73.9% (60.9-87.0) | 73.9% | $0.0014 |
| student_club | 34 | 88.2% (76.5-97.1) | 88.2% | $0.0012 |
| superhero | 36 | 86.1% (75.0-97.2) | 86.1% | $0.0011 |
| thrombosis_prediction | 35 | 54.3% (37.1-71.4) | 54.3% | $0.0013 |
| toxicology | 28 | 64.3% (46.4-82.1) | 64.3% | $0.0013 |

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
| extra_or_missing_output_columns | 7 |
| float_or_rounding | 2 |
| gold_label_suspect | 46 |
| other | 3 |
| wrong_aggregation_or_grouping | 14 |
| wrong_filter_value | 4 |
| wrong_join_path | 7 |
| wrong_table_or_column | 13 |
