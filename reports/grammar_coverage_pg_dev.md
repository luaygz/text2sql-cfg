# Grammar coverage: bird (PostgreSQL) dev

Generated 2026-11-22T11:30:36+00:00 by `python -m text2sql.grammar.coverage`. Grammar options: mode=benchmark, max_rows=1000, full schema, dialect=postgres; split questions without PostgreSQL gold: 120.

| Gold SQL | Queries | Covered | Coverage | lark/llguidance agree | Result unchanged |
| --- | --- | --- | --- | --- | --- |
| bird | 349 | 345 | 98.9% | 349/349 | 349/349 |

## Per database

| Database | Tables | Columns | Grammar chars | Regex atoms | Rule symbols | Est. API load | bird |
| --- | --- | --- | --- | --- | --- | --- | --- |
| california_schools | 3 | 88 | 3291 | 1248 | 93 | 0.62 | 90.5% |
| card_games | 6 | 95 | 3371 | 1330 | 93 | 0.64 | 100.0% |
| codebase_community | 8 | 51 | 2911 | 992 | 93 | 0.57 | 100.0% |
| debit_card_specializing | 5 | 15 | 2500 | 695 | 93 | 0.50 | 100.0% |
| european_football_2 | 7 | 185 | 3707 | 1470 | 93 | 0.71 | 97.2% |
| financial | 8 | 40 | 2593 | 746 | 93 | 0.53 | 100.0% |
| formula_1 | 13 | 49 | 2795 | 878 | 93 | 0.55 | 100.0% |
| student_club | 8 | 42 | 2736 | 860 | 93 | 0.54 | 100.0% |
| superhero | 10 | 23 | 2617 | 777 | 93 | 0.52 | 97.2% |
| thrombosis_prediction | 3 | 61 | 2682 | 785 | 93 | 0.54 | 100.0% |
| toxicology | 4 | 7 | 2373 | 602 | 93 | 0.48 | 100.0% |

## Failures by category

- window function: 4

## Failures

### bird 17 (california_schools): window function

```sql
SELECT charternum, avgscrwrite, RANK() OVER (ORDER BY avgscrwrite DESC NULLS LAST) AS c1 FROM schools AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T2.avgscrwrite > 499 AND NOT charternum IS NULL
```

Detail: `SELECT charternum, avgscrwrite, RANK() OVER (ORDER BY avgscrwrite DESC NULLS LAST) |                                 ^ | `

### bird 41 (california_schools): window function

```sql
SELECT school FROM (SELECT T2.school, T1.avgscrread, RANK() OVER (PARTITION BY T2.county ORDER BY T1.avgscrread DESC NULLS LAST) AS c1 FROM satscores AS T1 INNER JOIN schools AS T2 ON T1.cds = T2.cdscode WHERE T2.virtual = 'F') AS T3 WHERE c1 <= 5
```

Detail: `ECT school FROM (SELECT T2.school, T1.avgscrread, RANK() OVER (PARTITION BY T2.county ORDER BY T1.av |                                                   ^ | `

### bird 726 (superhero): window function

```sql
SELECT superhero_name, height_cm, RANK() OVER (ORDER BY height_cm DESC NULLS LAST) AS c1 FROM superhero AS T1 INNER JOIN publisher AS T2 ON T1.publisher_id = T2.id WHERE T2.publisher_name = 'Marvel Comics'
```

Detail: `SELECT superhero_name, height_cm, RANK() OVER (ORDER BY height_cm DESC NULLS LAST) A |                                   ^ | `

### bird 1116 (european_football_2): window function

```sql
SELECT player_name FROM (SELECT player_name, height, DENSE_RANK() OVER (ORDER BY height DESC) AS c1 FROM player AS T2) AS T1 WHERE c1 = 1
```

Detail: `ECT player_name FROM (SELECT player_name, height, DENSE_RANK() OVER (ORDER BY height DESC) AS c1 FRO |                                                   ^ | `
