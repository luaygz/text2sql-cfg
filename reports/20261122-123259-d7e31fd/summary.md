# Run 20261122T123259-782d8a

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_minidev_pg / test, evidence off |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 12:32:59 UTC |
| Status | complete: 149 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.1829 billed, $0.1834 at list price, budget $3.00; 195 calls, 8 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 61.1% (53.0-69.1) [53.1%-68.5%], 91/149 |
| Oracle pass@1 | 61.1% (53.0-69.1) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0012 (total $0.1794) |
| Latency p50 / p95 | 2.8 s / 5.2 s |
| Grammar rejection rate | 0.0% (0 of 149 calls) |
| Grammar coverage of gold SQL | 98.7% (96.6-100.0), 147/149 |
| Gold-suspect failures | 27 of 58 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 44 | 63.6% (50.0-77.3) | 63.6% | $0.0010 |
| moderate | 74 | 63.5% (52.7-74.3) | 63.5% | $0.0012 |
| challenging | 31 | 51.6% (35.5-67.7) | 51.6% | $0.0014 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 9 | 44.4% (11.1-77.8) | 44.4% | $0.0014 |
| card_games | 15 | 53.3% (26.7-80.0) | 53.3% | $0.0014 |
| codebase_community | 15 | 53.3% (26.7-80.0) | 53.3% | $0.0010 |
| debit_card_specializing | 9 | 44.4% (11.1-77.8) | 44.4% | $0.0013 |
| european_football_2 | 15 | 53.3% (26.7-80.0) | 53.3% | $0.0013 |
| financial | 9 | 66.7% (33.3-100.0) | 66.7% | $0.0012 |
| formula_1 | 20 | 65.0% (45.0-85.0) | 65.0% | $0.0013 |
| student_club | 14 | 85.7% (64.3-100.0) | 85.7% | $0.0010 |
| superhero | 16 | 81.2% (62.5-100.0) | 81.2% | $0.0011 |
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
| date_handling | 4 |
| extra_or_missing_output_columns | 4 |
| gold_label_suspect | 16 |
| wrong_aggregation_or_grouping | 9 |
| wrong_filter_value | 13 |
| wrong_join_path | 1 |
| wrong_table_or_column | 11 |
