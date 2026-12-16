# Run 20261122T122535-723369

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_minidev_pg / test, evidence on |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 12:25:35 UTC |
| Status | complete: 149 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.1854 billed, $0.1854 at list price, budget $3.00; 183 calls, 0 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 68.5% (61.1-75.8) [60.6%-75.4%], 102/149 |
| Oracle pass@1 | 68.5% (61.1-75.8) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0012 (total $0.1823) |
| Latency p50 / p95 | 2.7 s / 5.9 s |
| Grammar rejection rate | 0.0% (0 of 149 calls) |
| Grammar coverage of gold SQL | 98.7% (96.6-100.0), 147/149 |
| Gold-suspect failures | 26 of 47 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 44 | 79.5% (68.2-90.9) | 79.5% | $0.0010 |
| moderate | 74 | 71.6% (60.8-81.1) | 71.6% | $0.0013 |
| challenging | 31 | 45.2% (29.0-61.3) | 45.2% | $0.0014 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 9 | 66.7% (33.3-100.0) | 66.7% | $0.0014 |
| card_games | 15 | 66.7% (40.0-86.7) | 66.7% | $0.0013 |
| codebase_community | 15 | 73.3% (46.7-93.3) | 73.3% | $0.0011 |
| debit_card_specializing | 9 | 77.8% (44.4-100.0) | 77.8% | $0.0012 |
| european_football_2 | 15 | 66.7% (40.0-86.7) | 66.7% | $0.0015 |
| financial | 9 | 44.4% (11.1-77.8) | 44.4% | $0.0012 |
| formula_1 | 20 | 60.0% (40.0-80.0) | 60.0% | $0.0014 |
| student_club | 14 | 92.9% (78.6-100.0) | 92.9% | $0.0010 |
| superhero | 16 | 87.5% (68.8-100.0) | 87.5% | $0.0010 |
| thrombosis_prediction | 15 | 46.7% (20.0-73.3) | 46.7% | $0.0012 |
| toxicology | 12 | 66.7% (41.7-91.7) | 66.7% | $0.0011 |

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
| date_handling | 2 |
| extra_or_missing_output_columns | 7 |
| gold_label_suspect | 22 |
| wrong_aggregation_or_grouping | 6 |
| wrong_filter_value | 5 |
| wrong_join_path | 1 |
| wrong_table_or_column | 4 |
