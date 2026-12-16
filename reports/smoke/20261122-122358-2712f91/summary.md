# Run 20261122T122358-3f1acf

| Field | Value |
|---|---|
| Config | `best` (overrides: none) |
| Dataset | bird_minidev_pg / dev, evidence on |
| Git SHA | `2712f913b7dd33ba155be3a771257c97b25529d9` |
| Started | 2026-11-22 12:23:58 UTC |
| Status | complete: 10 questions |
| Candidates / effort | 1 / medium |
| Spend | $0.0000 billed, $0.0126 at list price, budget $3.00; 14 calls, 14 cache hits |

## Metrics

Intervals are 95% percentile bootstrap over questions; Wilson intervals in brackets.

| Metric | Value |
|---|---|
| EX | 60.0% (30.0-90.0) [31.3%-83.2%], 6/10 |
| Oracle pass@1 | 60.0% (30.0-90.0) |
| Selection accuracy (EX / pass@N) | 100.0% |
| Cost / question | $0.0012 (total $0.0123) |
| Latency p50 / p95 | 3.0 s / 4.6 s |
| Grammar rejection rate | 0.0% (0 of 10 calls) |
| Grammar coverage of gold SQL | 100.0% (100.0-100.0), 10/10 |
| Gold-suspect failures | 2 of 4 |

## By difficulty

| Difficulty | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| simple | 1 | 100.0% (100.0-100.0) | 100.0% | $0.0011 |
| moderate | 5 | 60.0% (20.0-100.0) | 60.0% | $0.0012 |
| challenging | 4 | 50.0% (0.0-100.0) | 50.0% | $0.0013 |

## By database

| Database | n | EX (95% CI) | pass@N | Cost / q |
|---|---|---|---|---|
| card_games | 1 | 100.0% (100.0-100.0) | 100.0% | $0.0013 |
| debit_card_specializing | 2 | 50.0% (0.0-100.0) | 50.0% | $0.0013 |
| european_football_2 | 1 | 0.0% (0.0-0.0) | 0.0% | $0.0016 |
| formula_1 | 1 | 100.0% (100.0-100.0) | 100.0% | $0.0010 |
| superhero | 1 | 0.0% (0.0-0.0) | 0.0% | $0.0012 |
| thrombosis_prediction | 3 | 66.7% (0.0-100.0) | 66.7% | $0.0012 |
| toxicology | 1 | 100.0% (100.0-100.0) | 100.0% | $0.0011 |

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
| gold_label_suspect | 1 |
| wrong_aggregation_or_grouping | 2 |
| wrong_join_path | 1 |
