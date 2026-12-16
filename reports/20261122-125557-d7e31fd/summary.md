# Run 20261122T125557-fb3979

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_arcwise_pg / test, evidence off |
| Git SHA | `d7e31fd100100e9c7d3225635a6556854af90ae9` |
| Started | 2026-11-22 12:55:57 UTC |
| Status | complete: 129 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.0257 billed, $0.1520 at list price, budget $3.00; 152 calls, 114 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 82.2% (75.2-88.4) [74.7%-87.8%], 106/129 |
| Oracle pass@1 | 82.2% (75.2-88.4) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0012 (total $0.1501) |
| Latency p50 / p95 | 2.7 s / 5.0 s |
| Grammar rejection rate | 0.0% (0 of 129 calls) |
| Grammar coverage of gold SQL | 99.2% (97.7-100.0), 128/129 |
| Gold-suspect failures | 0 of 23 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 40 | 85.0% (72.5-95.0) | 85.0% | $0.0010 |
| moderate | 66 | 78.8% (68.2-87.9) | 78.8% | $0.0012 |
| challenging | 23 | 87.0% (73.9-100.0) | 87.0% | $0.0013 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| california_schools | 7 | 57.1% (14.3-85.7) | 57.1% | $0.0014 |
| card_games | 14 | 71.4% (50.0-92.9) | 71.4% | $0.0013 |
| codebase_community | 13 | 76.9% (53.8-100.0) | 76.9% | $0.0010 |
| debit_card_specializing | 6 | 66.7% (33.3-100.0) | 66.7% | $0.0011 |
| european_football_2 | 14 | 78.6% (57.1-100.0) | 78.6% | $0.0013 |
| financial | 9 | 88.9% (66.7-100.0) | 88.9% | $0.0012 |
| formula_1 | 18 | 88.9% (72.2-100.0) | 88.9% | $0.0012 |
| student_club | 13 | 92.3% (76.9-100.0) | 92.3% | $0.0010 |
| superhero | 16 | 93.8% (81.2-100.0) | 93.8% | $0.0011 |
| thrombosis_prediction | 9 | 66.7% (33.3-100.0) | 66.7% | $0.0011 |
| toxicology | 10 | 100.0% (100.0-100.0) | 100.0% | $0.0011 |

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
| gold_label_suspect | 1 |
| wrong_aggregation_or_grouping | 8 |
| wrong_filter_value | 7 |
| wrong_table_or_column | 6 |
