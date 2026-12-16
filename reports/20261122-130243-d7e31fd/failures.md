# Failures: best on saas_pg / dev

28 of 209 questions failed. Evidence n/a, git `d7e31fd100100e9c7d3225635a6556854af90ae9`, complete: 209 questions.

## saas-answerable-034 / saas_crm / medium

Label: `wrong_join_path` (classifier, gpt-6-luna): The prediction omits the tenant_id constraints on the team, user, and activity joins, so it can include cross-tenant rows. It also returns an extra team_id column, but the join-path difference is the first issue to fix.

Question:

```text
For each team, how many activities did its members log in Q2 2026? Include only teams with at least five activities.
```

Gold SQL:

```sql
SELECT T1.name, COUNT(T3.activity_id) AS c1 FROM teams AS T1 JOIN users AS T2 ON T2.team_id = T1.team_id AND T2.tenant_id = :tenant_id JOIN activities AS T3 ON T3.owner_user_id = T2.user_id AND T3.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND T3.occurred_at >= '2026-04-01' AND T3.occurred_at < '2026-07-01' GROUP BY T1.team_id, T1.name HAVING COUNT(T3.activity_id) >= 5 LIMIT 1000
```

Predicted SQL:

```sql
SELECT T1.team_id, T1.name, COUNT(T3.activity_id) AS c1 FROM teams AS T1 INNER JOIN users AS T2 ON T1.team_id = T2.team_id INNER JOIN activities AS T3 ON T2.user_id = T3.owner_user_id WHERE T3.occurred_at >= '2026-04-01' AND T3.occurred_at < '2026-07-01' GROUP BY T1.team_id, T1.name HAVING COUNT(T3.activity_id) >= 5 ORDER BY c1 DESC LIMIT 200
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| name | c1 |
|---|---|
| Sales East | 33 |

Predicted (first 1 of 1 rows):

| team_id | name | c1 |
|---|---|---|
| 34 | Sales East | 33 |

## saas-answerable-037 / saas_crm / medium

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The predicted query returns `user_id` in addition to the gold query’s `full_name` and count, so its output columns differ. The user ID is used for ordering in the gold query but is not selected.

Question:

```text
For each account owner, how many customer accounts do they manage? Include former employees, but show only owners with at least three customer accounts, ordered by count descending and then user ID, limited to 10 owners.
```

Gold SQL:

```sql
SELECT T1.full_name, COUNT(T2.account_id) AS c1 FROM users AS T1 JOIN accounts AS T2 ON T2.owner_user_id = T1.user_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.lifecycle_stage) = 'customer' GROUP BY T1.user_id, T1.full_name HAVING COUNT(T2.account_id) >= 3 ORDER BY c1 DESC NULLS LAST, T1.user_id NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, COUNT(T2.account_id) AS c1 FROM users AS T1 INNER JOIN accounts AS T2 ON T1.user_id = T2.owner_user_id WHERE LOWER(T2.lifecycle_stage) = 'customer' GROUP BY T1.user_id, T1.full_name HAVING COUNT(T2.account_id) >= 3 ORDER BY c1 DESC, T1.user_id LIMIT 10
```

Result diff:

Gold 3 rows, predicted 3 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 3 of 3 rows):

| full_name | c1 |
|---|---|
| Edward Davis | 8 |
| Janice Smith | 7 |
| Brian Nicholson | 4 |

Predicted (first 3 of 3 rows):

| user_id | full_name | c1 |
|---|---|---|
| 123 | Edward Davis | 8 |
| 129 | Janice Smith | 7 |
| 122 | Brian Nicholson | 4 |

## saas-answerable-038 / saas_crm / medium

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction returns T1.user_id in addition to the requested rep name and won/lost counts, while the gold query selects only full_name, c1, and c2. The extra column makes the result rows differ.

Question:

```text
For each Sales East rep with deals actually closed in 2025, how many deals were won and how many were lost?
```

Gold SQL:

```sql
SELECT T1.full_name, SUM(CASE WHEN LOWER(T3.stage) = 'closed_won' THEN 1 ELSE 0 END) AS c1, SUM(CASE WHEN LOWER(T3.stage) = 'closed_lost' THEN 1 ELSE 0 END) AS c2 FROM users AS T1 JOIN teams AS T2 ON T1.team_id = T2.team_id AND T2.tenant_id = :tenant_id JOIN deals AS T3 ON T3.owner_user_id = T1.user_id AND T3.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.name) = 'sales east' AND LOWER(T1.role) = 'sales_rep' AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' AND LOWER(T3.stage) IN ('closed_won', 'closed_lost') GROUP BY T1.user_id, T1.full_name ORDER BY T1.full_name NULLS FIRST LIMIT 100 OFFSET 0
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, SUM(CASE WHEN T3.stage = 'closed_won' THEN 1 ELSE 0 END) AS c1, SUM(CASE WHEN T3.stage = 'closed_lost' THEN 1 ELSE 0 END) AS c2 FROM users AS T1 INNER JOIN teams AS T2 ON T1.team_id = T2.team_id INNER JOIN deals AS T3 ON T1.user_id = T3.owner_user_id WHERE T2.name = 'Sales East' AND T1.role = 'sales_rep' AND T3.stage IN ('closed_won', 'closed_lost') AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' GROUP BY T1.user_id, T1.full_name ORDER BY T1.full_name LIMIT 200
```

Result diff:

Gold 5 rows, predicted 5 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 5 rows):

| full_name | c1 | c2 |
|---|---|---|
| Ashley Peterson | 1 | 3 |
| Jake Martinez | 1 | 1 |
| James Franco | 2 | 1 |
| Lindsey Pena | 2 | 4 |
| Michael Pierce | 0 | 2 |

Predicted (first 5 of 5 rows):

| user_id | full_name | c1 | c2 |
|---|---|---|---|
| 74 | Ashley Peterson | 1 | 3 |
| 76 | Jake Martinez | 1 | 1 |
| 70 | James Franco | 2 | 1 |
| 107 | Lindsey Pena | 2 | 4 |
| 73 | Michael Pierce | 0 | 2 |

## saas-answerable-043 / saas_crm / medium

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the gold query’s tenant_id constraints on users, teams, and accounts, which can include records outside the requested tenant. It also returns an extra user_id column, but the missing filters are the first substantive difference.

Question:

```text
For each active Sales East user who owns at least one account, how many accounts do they own?
```

Gold SQL:

```sql
SELECT T1.full_name, COUNT(T3.account_id) AS c1 FROM users AS T1 JOIN teams AS T2 ON T1.team_id = T2.team_id AND T2.tenant_id = :tenant_id JOIN accounts AS T3 ON T3.owner_user_id = T1.user_id AND T3.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND T1.is_active = 1 AND LOWER(T2.name) = 'sales east' GROUP BY T1.user_id, T1.full_name LIMIT 100 OFFSET 0
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, COUNT(T3.account_id) AS c1 FROM users AS T1 INNER JOIN teams AS T2 ON T1.team_id = T2.team_id INNER JOIN accounts AS T3 ON T1.user_id = T3.owner_user_id WHERE T1.is_active = 1 AND T2.name = 'Sales East' GROUP BY T1.user_id, T1.full_name LIMIT 200
```

Result diff:

Gold 5 rows, predicted 5 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 5 rows):

| full_name | c1 |
|---|---|
| James Franco | 16 |
| Michael Pierce | 10 |
| Ashley Peterson | 13 |
| Jake Martinez | 6 |
| Lindsey Pena | 25 |

Predicted (first 5 of 5 rows):

| user_id | full_name | c1 |
|---|---|---|
| 70 | James Franco | 16 |
| 73 | Michael Pierce | 10 |
| 74 | Ashley Peterson | 13 |
| 76 | Jake Martinez | 6 |
| 107 | Lindsey Pena | 25 |

## saas-answerable-056 / saas_crm / medium

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the gold query’s `T1.tenant_id = :tenant_id` condition, so it can count accounts outside the requested tenant. It also returns the quarter as an integer rather than the gold’s `2025-Qn` string, but the missing filter is the first issue to fix.

Question:

```text
For each quarter of 2025, how many accounts did we create in the Hospitality industry? Include only quarters with matching accounts.
```

Gold SQL:

```sql
SELECT '2025-Q' || CAST((CAST(TO_CHAR(CAST(T1.created_at AS TIMESTAMP), 'MM') AS INT) + 2) / NULLIF(3, 0) AS INT) AS c1, COUNT(*) AS c2 FROM accounts AS T1 JOIN industries AS T2 ON T1.industry_id = T2.industry_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.name) = 'hospitality' AND T1.created_at >= '2025-01-01' AND T1.created_at < '2026-01-01' GROUP BY '2025-Q' || CAST((CAST(TO_CHAR(CAST(T1.created_at AS TIMESTAMP), 'MM') AS INT) + 2) / NULLIF(3, 0) AS INT) ORDER BY c1 NULLS FIRST LIMIT 100 OFFSET 0
```

Predicted SQL:

```sql
SELECT EXTRACT(QUARTER FROM CAST(T1.created_at AS TIMESTAMP)) AS c1, COUNT(T1.account_id) AS c2 FROM accounts AS T1 INNER JOIN industries AS T2 ON T1.industry_id = T2.industry_id WHERE T2.name = 'Hospitality' AND T1.created_at >= '2025-01-01' AND T1.created_at < '2026-01-01' GROUP BY EXTRACT(QUARTER FROM CAST(T1.created_at AS TIMESTAMP)) ORDER BY EXTRACT(QUARTER FROM CAST(T1.created_at AS TIMESTAMP)) LIMIT 200
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| c1 | c2 |
|---|---|
| 2025-Q4 | 2 |

Predicted (first 1 of 1 rows):

| c1 | c2 |
|---|---|
| 4 | 2 |

## saas-answerable-066 / saas_crm / easy

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query wraps `SUM(amount)` in `COALESCE(..., 0)`, while the prediction does not. With no matching rows, the gold returns `0.0` and the prediction returns `NULL`.

Question:

```text
What was the total value in USD of USD-denominated deals won with Martin Software in 2025, rounded to two decimals? Match the account name without regard to capitalization and use the actual closing date.
```

Gold SQL:

```sql
SELECT ROUND(CAST(COALESCE(SUM(T1.amount), 0) AS DECIMAL), 2) AS c1 FROM deals AS T1 JOIN accounts AS T2 ON T1.account_id = T2.account_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.name) = 'martin software' AND LOWER(T1.stage) = 'closed_won' AND LOWER(T1.currency_code) = 'usd' AND T1.closed_at >= '2025-01-01' AND T1.closed_at < '2026-01-01' LIMIT 100
```

Predicted SQL:

```sql
SELECT ROUND(CAST(SUM(T1.amount) AS NUMERIC), 2) AS c1 FROM deals AS T1 INNER JOIN accounts AS T2 ON T1.account_id = T2.account_id WHERE LOWER(T2.name) = 'martin software' AND T1.currency_code = 'USD' AND T1.stage = 'closed_won' AND T1.closed_at >= '2025-01-01' AND T1.closed_at < '2026-01-01' LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| c1 |
|---|
| 0.0 |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| None |

## saas-answerable-092 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): Both queries compute the same agent-quarter averages, but the predicted SELECT orders the columns as full_name, quarter, average instead of the gold order quarter, full_name, average. The quarter label format also differs, but the first result-set difference is the output column order.

Question:

```text
For each quarter from Q1 through Q3 2026, what was the average resolution time in hours for tickets assigned to Travis Baird or Brandon Kirby and resolved during that quarter? Show each agent separately, include partial hours and round averages to two decimals.
```

Gold SQL:

```sql
WITH cte1 AS (SELECT 'Q1 2026' AS c1, '2026-01-01' AS c2, '2026-04-01' AS c3 UNION ALL SELECT 'Q2 2026' AS c1, '2026-04-01' AS c2, '2026-07-01' AS c3 UNION ALL SELECT 'Q3 2026' AS c1, '2026-07-01' AS c2, '2026-10-01' AS c3) SELECT T1.c1, T2.full_name, ROUND(CAST(AVG(((CAST(EXTRACT(EPOCH FROM CAST(T3.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T3.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) AS DECIMAL), 2) AS c4 FROM cte1 AS T1 CROSS JOIN users AS T2 LEFT JOIN tickets AS T3 ON T3.owner_user_id = T2.user_id AND T3.tenant_id = :tenant_id AND (CAST(EXTRACT(EPOCH FROM CAST(T3.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) >= (CAST(EXTRACT(EPOCH FROM CAST(T1.c2 AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND (CAST(EXTRACT(EPOCH FROM CAST(T3.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) < (CAST(EXTRACT(EPOCH FROM CAST(T1.c3 AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) WHERE T2.tenant_id = :tenant_id AND LOWER(T2.full_name) IN ('travis baird', 'brandon kirby') GROUP BY T1.c1, T2.user_id, T2.full_name ORDER BY T1.c1 NULLS FIRST, T2.full_name NULLS FIRST LIMIT 100
```

Predicted SQL:

```sql
SELECT T2.full_name, TO_CHAR(CAST(T1.resolved_at AS TIMESTAMP), 'YYYY-"Q"Q') AS c1, ROUND(AVG(EXTRACT(EPOCH FROM CAST(T1.resolved_at AS TIMESTAMP) - CAST(T1.opened_at AS TIMESTAMP)) / 3600.0), 2) AS c2 FROM tickets AS T1 INNER JOIN users AS T2 ON T1.owner_user_id = T2.user_id WHERE T2.full_name IN ('Travis Baird', 'Brandon Kirby') AND CAST(T1.resolved_at AS TIMESTAMP) >= CAST('2026-01-01' AS TIMESTAMP) AND CAST(T1.resolved_at AS TIMESTAMP) < CAST('2026-10-01' AS TIMESTAMP) GROUP BY T2.full_name, TO_CHAR(CAST(T1.resolved_at AS TIMESTAMP), 'YYYY-"Q"Q') ORDER BY c1, T2.full_name LIMIT 200
```

Result diff:

Gold 6 rows, predicted 6 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 6 rows):

| c1 | full_name | c4 |
|---|---|---|
| Q1 2026 | Brandon Kirby | 19.2 |
| Q1 2026 | Travis Baird | 16.09 |
| Q2 2026 | Brandon Kirby | 23.38 |
| Q2 2026 | Travis Baird | 108.7 |
| Q3 2026 | Brandon Kirby | 37.7 |

Predicted (first 5 of 6 rows):

| full_name | c1 | c2 |
|---|---|---|
| Brandon Kirby | 2026-Q1 | 19.2 |
| Travis Baird | 2026-Q1 | 16.09 |
| Brandon Kirby | 2026-Q2 | 23.38 |
| Travis Baird | 2026-Q2 | 108.7 |
| Brandon Kirby | 2026-Q3 | 37.7 |

## saas-answerable-100 / saas_crm / hard

Label: `wrong_join_path` (classifier, gpt-6-luna): The prediction omits tenant-scoping join conditions: invoices are joined to accounts only by account_id, and the tenants join lacks the requested tenant_id restriction. This can include rows from other tenants; the extra account_id in the output is a separate difference.

Question:

```text
Which 10 accounts had the most tax billed on non-void invoices issued in 2025 while based in the same country as us? Show each account's tax total in USD using our fixed reporting rates, rounded to two decimals, and break ties by account ID.
```

Gold SQL:

```sql
SELECT T1.name, ROUND(CAST(SUM(T2.tax * T4.usd_rate) AS DECIMAL), 2) AS c1 FROM accounts AS T1 JOIN invoices AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id JOIN tenants AS T3 ON T3.country_code = T1.country_code AND T3.tenant_id = :tenant_id JOIN currencies AS T4 ON T4.currency_code = T2.currency_code WHERE T1.tenant_id = :tenant_id AND LOWER(T2.status) <> 'void' AND T2.issued_at >= '2025-01-01' AND T2.issued_at < '2026-01-01' GROUP BY T1.account_id, T1.name ORDER BY SUM(T2.tax * T4.usd_rate) DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.account_id, T1.name, ROUND(CAST(SUM(T2.tax * T3.usd_rate) AS NUMERIC), 2) AS c1 FROM accounts AS T1 INNER JOIN invoices AS T2 ON T2.account_id = T1.account_id INNER JOIN currencies AS T3 ON T3.currency_code = T2.currency_code INNER JOIN tenants AS T4 ON T4.country_code = T1.country_code WHERE T2.status <> 'void' AND T2.issued_at >= '2025-01-01' AND T2.issued_at < '2026-01-01' GROUP BY T1.account_id, T1.name ORDER BY SUM(T2.tax * T3.usd_rate) DESC, T1.account_id ASC LIMIT 10
```

Result diff:

Gold 10 rows, predicted 10 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| name | c1 |
|---|---|
| Austin Health | 0.0 |
| Jones Foods | 0.0 |
| Beck Energy | 0.0 |
| Welch Consulting | 0.0 |
| Ramirez Holdings | 0.0 |

Predicted (first 5 of 10 rows):

| account_id | name | c1 |
|---|---|---|
| 351 | Austin Health | 0.0 |
| 359 | Jones Foods | 0.0 |
| 372 | Beck Energy | 0.0 |
| 375 | Welch Consulting | 0.0 |
| 377 | Ramirez Holdings | 0.0 |

## saas-answerable-104 / saas_crm / medium

Label: `wrong_join_path` (classifier, gpt-6-luna): The prediction omits the tenant-scoping conditions on the users, teams, and tickets joins, which can include cross-tenant rows. It also returns an extra `user_id` column, but the missing join constraints are the first issue to fix.

Question:

```text
For each Support team agent who resolved at least five tickets opened in Q1 2026, what was the average time from opening to resolution in hours? Use tickets with a recorded resolution time, attribute them to their assigned agent, and round averages to two decimals.
```

Gold SQL:

```sql
SELECT T1.full_name, ROUND(CAST(AVG(((CAST(EXTRACT(EPOCH FROM CAST(T3.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T3.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) AS DECIMAL), 2) AS c1 FROM users AS T1 JOIN teams AS T2 ON T1.team_id = T2.team_id AND T2.tenant_id = :tenant_id JOIN tickets AS T3 ON T3.owner_user_id = T1.user_id AND T3.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.department) = 'support' AND LOWER(T1.role) = 'support_agent' AND NOT T3.resolved_at IS NULL AND (CAST(EXTRACT(EPOCH FROM CAST(T3.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) >= (CAST(EXTRACT(EPOCH FROM CAST('2026-01-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND (CAST(EXTRACT(EPOCH FROM CAST(T3.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) < (CAST(EXTRACT(EPOCH FROM CAST('2026-04-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) GROUP BY T1.user_id, T1.full_name HAVING COUNT(*) >= 5 LIMIT 100
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, ROUND(AVG(EXTRACT(EPOCH FROM CAST(REPLACE(REPLACE(T3.resolved_at, 'T', ' '), 'Z', '') AS TIMESTAMP) - CAST(REPLACE(REPLACE(T3.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP)) / 3600), 2) AS c1 FROM users AS T1 INNER JOIN teams AS T2 ON T1.team_id = T2.team_id INNER JOIN tickets AS T3 ON T3.owner_user_id = T1.user_id WHERE T2.department = 'support' AND T1.role = 'support_agent' AND T3.resolved_at IS NOT NULL AND CAST(REPLACE(REPLACE(T3.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP) >= CAST('2026-01-01' AS TIMESTAMP) AND CAST(REPLACE(REPLACE(T3.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP) < CAST('2026-04-01' AS TIMESTAMP) GROUP BY T1.user_id, T1.full_name HAVING COUNT(T3.ticket_id) >= 5 ORDER BY T1.full_name LIMIT 200
```

Result diff:

Gold 2 rows, predicted 2 rows. Within the previews: 2 rows only in gold, 2 only in predicted.

Gold (first 2 of 2 rows):

| full_name | c1 |
|---|---|
| Sara Nelson | 40.46 |
| Stephen Cortez | 14.62 |

Predicted (first 2 of 2 rows):

| user_id | full_name | c1 |
|---|---|---|
| 8 | Sara Nelson | 40.46 |
| 12 | Stephen Cortez | 14.62 |

## saas-answerable-116 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The aggregation and ranking appear to match, but the prediction selects `account_id` in addition to `name` and the total, while the gold output contains only `name` and the total.

Question:

```text
Which 10 accounts had the most successful payment receipts in USD during 2025? Show each account's total converted using the fixed reporting rates, rounded to two decimals, and break ties by account ID.
```

Gold SQL:

```sql
SELECT T1.name, ROUND(CAST(SUM(T3.amount / NULLIF(100.0, 0) * T4.usd_rate) AS DECIMAL), 2) AS c1 FROM accounts AS T1 JOIN invoices AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id JOIN payments AS T3 ON T3.invoice_id = T2.invoice_id AND T3.tenant_id = :tenant_id JOIN currencies AS T4 ON T4.currency_code = T3.currency_code WHERE T1.tenant_id = :tenant_id AND LOWER(T3.status) = 'succeeded' AND T3.paid_at >= '2025-01-01' AND T3.paid_at < '2026-01-01' GROUP BY T1.account_id, T1.name ORDER BY SUM(T3.amount / NULLIF(100.0, 0) * T4.usd_rate) DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10 OFFSET 0
```

Predicted SQL:

```sql
SELECT T3.account_id, T3.name, ROUND(CAST(SUM(T1.amount / 100.0 * T4.usd_rate) AS NUMERIC), 2) AS c1 FROM payments AS T1 INNER JOIN invoices AS T2 ON T1.invoice_id = T2.invoice_id INNER JOIN accounts AS T3 ON T2.account_id = T3.account_id INNER JOIN currencies AS T4 ON T1.currency_code = T4.currency_code WHERE T1.status = 'succeeded' AND T1.paid_at >= '2025-01-01' AND T1.paid_at < '2026-01-01' GROUP BY T3.account_id, T3.name ORDER BY SUM(T1.amount / 100.0 * T4.usd_rate) DESC, T3.account_id ASC LIMIT 10
```

Result diff:

Gold 10 rows, predicted 10 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| name | c1 |
|---|---|
| Bishop Consulting | 161452.05 |
| Neal Software | 82675.93 |
| adams media | 44200.17 |
| Lewis Energy | 19403.92 |
| Pioneer Dental Group | 17786.93 |

Predicted (first 5 of 10 rows):

| account_id | name | c1 |
|---|---|---|
| 331 | Bishop Consulting | 161452.05 |
| 312 | Neal Software | 82675.93 |
| 418 | adams media | 44200.17 |
| 483 | Lewis Energy | 19403.92 |
| 302 | Pioneer Dental Group | 17786.93 |

## saas-answerable-117 / saas_crm / hard

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the gold query’s tenant filters on both accounts and contacts, so it can count and return records from other tenants. It also selects an extra account_id column, but the missing filters are the first difference to fix.

Question:

```text
Which 10 accounts have more contacts than the average across all our accounts, including accounts with no contacts? Show the contact count, highest first, breaking ties by account ID.
```

Gold SQL:

```sql
WITH cte1 AS (SELECT T1.account_id, T1.name, COUNT(T2.contact_id) AS c1 FROM accounts AS T1 LEFT JOIN contacts AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id GROUP BY T1.account_id, T1.name) SELECT T1.name, T1.c1 FROM cte1 AS T1 WHERE T1.c1 > (SELECT AVG(T2.c1) FROM cte1 AS T2) ORDER BY T1.c1 DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10 OFFSET 0
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.account_id, T1.name, COUNT(T2.contact_id) AS c1 FROM accounts AS T1 LEFT JOIN contacts AS T2 ON T1.account_id = T2.account_id GROUP BY T1.account_id, T1.name) SELECT T1.account_id, T1.name, T1.c1 FROM cte1 AS T1 WHERE T1.c1 > (SELECT AVG(T2.c1) FROM cte1 AS T2) ORDER BY T1.c1 DESC, T1.account_id ASC LIMIT 10
```

Result diff:

Gold 10 rows, predicted 10 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| name | c1 |
|---|---|
| Jones Capital | 7 |
| Silverline Media | 6 |
| Simmons Labs | 6 |
| adams media | 6 |
| Granite Peak Energy | 6 |

Predicted (first 5 of 10 rows):

| account_id | name | c1 |
|---|---|---|
| 671 | Jones Capital | 7 |
| 301 | Silverline Media | 6 |
| 305 | Simmons Labs | 6 |
| 418 | adams media | 6 |
| 488 | Granite Peak Energy | 6 |

## saas-answerable-120 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The gold query returns only account name and call count, while the prediction also returns account_id. The additional column makes the result rows differ.

Question:

```text
Which 10 accounts had the most calls logged in 2025 but no meetings logged in 2025? Show the call count, highest first, breaking ties by account ID.
```

Gold SQL:

```sql
SELECT T1.name, COUNT(*) AS c1 FROM accounts AS T1 JOIN activities AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.activity_type) = 'call' AND T2.occurred_at >= '2025-01-01' AND T2.occurred_at < '2026-01-01' AND NOT EXISTS(SELECT 1 FROM activities AS T3 WHERE T3.tenant_id = :tenant_id AND T3.account_id = T1.account_id AND LOWER(T3.activity_type) = 'meeting' AND T3.occurred_at >= '2025-01-01' AND T3.occurred_at < '2026-01-01') GROUP BY T1.account_id, T1.name ORDER BY c1 DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.account_id, T1.name, COUNT(T2.activity_id) AS c1 FROM accounts AS T1 INNER JOIN activities AS T2 ON T1.account_id = T2.account_id WHERE T2.activity_type = 'call' AND T2.occurred_at >= '2025-01-01' AND T2.occurred_at < '2026-01-01' AND NOT EXISTS(SELECT T3.activity_id FROM activities AS T3 WHERE T3.account_id = T1.account_id AND T3.activity_type = 'meeting' AND T3.occurred_at >= '2025-01-01' AND T3.occurred_at < '2026-01-01') GROUP BY T1.account_id, T1.name ORDER BY c1 DESC, T1.account_id ASC LIMIT 10
```

Result diff:

Gold 10 rows, predicted 10 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| name | c1 |
|---|---|
| Lewis Energy | 4 |
| Morales Capital | 3 |
| Carroll Partners | 3 |
| Pioneer Dental Group | 2 |
| Garcia, Gilmore and Goodman | 2 |

Predicted (first 5 of 10 rows):

| account_id | name | c1 |
|---|---|---|
| 483 | Lewis Energy | 4 |
| 303 | Morales Capital | 3 |
| 384 | Carroll Partners | 3 |
| 302 | Pioneer Dental Group | 2 |
| 308 | Garcia, Gilmore and Goodman | 2 |

## saas-answerable-121 / saas_crm / hard

Label: `wrong_join_path` (classifier, gpt-6-luna): The prediction omits the tenant constraints used by the gold query, including the tenant-scoped deals-to-accounts join, so it can aggregate or return rows from other tenants. It also returns account_id as an extra output column, but the tenant join/filter difference comes first.

Question:

```text
Which 10 accounts had a total value of deals won in 2025 above the average among accounts with at least one deal won that year? Use actual close dates, convert deal values to USD using the fixed reporting rates, and show totals rounded to two decimals, highest first, breaking ties by account ID.
```

Gold SQL:

```sql
WITH cte1 AS (SELECT T1.account_id, T1.name, SUM(T2.amount * T3.usd_rate) AS c1 FROM accounts AS T1 JOIN deals AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id JOIN currencies AS T3 ON T3.currency_code = T2.currency_code WHERE T1.tenant_id = :tenant_id AND LOWER(T2.stage) = 'closed_won' AND T2.closed_at >= '2025-01-01' AND T2.closed_at < '2026-01-01' GROUP BY T1.account_id, T1.name) SELECT T1.name, ROUND(CAST(T1.c1 AS DECIMAL), 2) AS c1 FROM cte1 AS T1 WHERE T1.c1 > (SELECT AVG(T2.c1) AS c1 FROM cte1 AS T2) ORDER BY T1.c1 DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10 OFFSET 0
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.account_id, SUM(T1.amount * T2.usd_rate) AS c1 FROM deals AS T1 INNER JOIN currencies AS T2 ON T1.currency_code = T2.currency_code WHERE T1.stage = 'closed_won' AND T1.closed_at >= '2025-01-01' AND T1.closed_at < '2026-01-01' GROUP BY T1.account_id) SELECT T2.account_id, T2.name, ROUND(CAST(T1.c1 AS NUMERIC), 2) AS c2 FROM cte1 AS T1 INNER JOIN accounts AS T2 ON T1.account_id = T2.account_id WHERE T1.c1 > (SELECT AVG(T3.c1) FROM cte1 AS T3) ORDER BY T1.c1 DESC, T2.account_id ASC LIMIT 10
```

Result diff:

Gold 3 rows, predicted 3 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 3 of 3 rows):

| name | c1 |
|---|---|
| Lewis Energy | 17641.8 |
| Acme Logistics | 14698.2 |
| MORENO MEDIA | 10078.2 |

Predicted (first 3 of 3 rows):

| account_id | name | c2 |
|---|---|---|
| 483 | Lewis Energy | 17641.8 |
| 602 | Acme Logistics | 14698.2 |
| 534 | MORENO MEDIA | 10078.2 |

## saas-answerable-128 / saas_crm / hard

Label: `abstention_error` (rule): abstained on a question it should have answered

Question:

```text
How many of my accounts had more activities logged by me in 2026 than the average across all my accounts, including accounts where I logged no activities?
```

Gold SQL:

```sql
WITH cte1 AS (SELECT COUNT(T2.activity_id) AS c1 FROM accounts AS T1 LEFT JOIN activities AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id AND T2.owner_user_id = :user_id AND T2.occurred_at >= '2026-01-01' AND T2.occurred_at < '2027-01-01' WHERE T1.tenant_id = :tenant_id AND T1.owner_user_id = :user_id GROUP BY T1.account_id) SELECT COUNT(*) FROM cte1 AS T1 WHERE T1.c1 > (SELECT AVG(T2.c1) FROM cte1 AS T2) LIMIT 100
```

Predicted SQL:

```sql
(abstained)
```

Errors:

- direct_full: abstained: The schema does not identify the signed-in user, so I cannot determine which accounts are yours or which activities you logged.

Result diff:

Gold (first 1 of 1 rows):

| count |
|---|
| 20 |

## saas-answerable-133 / saas_crm / hard

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query restricts tickets to the current tenant and user (`tenant_id = :tenant_id` and `owner_user_id = :user_id`), while the prediction counts all tickets in the date range. The preview happens to show the same counts, but the queries differ in those filters.

Question:

```text
How many of my tickets were opened in each calendar year from 2023 through 2026?
```

Gold SQL:

```sql
WITH cte1 AS (SELECT '2023' AS c1 UNION ALL SELECT '2024' AS c1 UNION ALL SELECT '2025' AS c1 UNION ALL SELECT '2026' AS c1) SELECT T1.c1, COUNT(T2.ticket_id) AS c2 FROM cte1 AS T1 LEFT JOIN tickets AS T2 ON TO_CHAR(CAST(T2.opened_at AS TIMESTAMP), 'YYYY') = T1.c1 AND T2.tenant_id = :tenant_id AND T2.owner_user_id = :user_id GROUP BY T1.c1 ORDER BY T1.c1 NULLS FIRST LIMIT 100
```

Predicted SQL:

```sql
SELECT EXTRACT(YEAR FROM CAST(T1.opened_at AS TIMESTAMP)) AS c1, COUNT(T1.ticket_id) AS c2 FROM tickets AS T1 WHERE CAST(T1.opened_at AS TIMESTAMP) >= CAST('2023-01-01' AS TIMESTAMP) AND CAST(T1.opened_at AS TIMESTAMP) < CAST('2027-01-01' AS TIMESTAMP) GROUP BY EXTRACT(YEAR FROM CAST(T1.opened_at AS TIMESTAMP)) ORDER BY c1 ASC LIMIT 200
```

Result diff:

Gold 4 rows, predicted 4 rows. Within the previews: 4 rows only in gold, 4 only in predicted.

Gold (first 4 of 4 rows):

| c1 | c2 |
|---|---|
| 2023 | 1 |
| 2024 | 15 |
| 2025 | 23 |
| 2026 | 18 |

Predicted (first 4 of 4 rows):

| c1 | c2 |
|---|---|
| 2023 | 1 |
| 2024 | 15 |
| 2025 | 23 |
| 2026 | 18 |

## saas-answerable-146 / saas_crm / medium

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The aggregation and filters produce the same totals, but the prediction selects `user_id` in addition to the gold query’s `full_name`, `currency_code`, and total, so the output columns differ.

Question:

```text
For each Sales East rep who won at least one deal in 2025, what was the total value of their deals actually won that year, broken down by currency and rounded to two decimals? Include reps who have since left.
```

Gold SQL:

```sql
SELECT T1.full_name, T3.currency_code, ROUND(CAST(SUM(T3.amount) AS DECIMAL), 2) AS c1 FROM users AS T1 JOIN teams AS T2 ON T1.team_id = T2.team_id AND T2.tenant_id = :tenant_id JOIN deals AS T3 ON T3.owner_user_id = T1.user_id AND T3.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.name) = 'sales east' AND LOWER(T1.role) = 'sales_rep' AND LOWER(T3.stage) = 'closed_won' AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' GROUP BY T1.user_id, T1.full_name, T3.currency_code LIMIT 100
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, T3.currency_code, ROUND(CAST(SUM(T3.amount) AS NUMERIC), 2) AS c1 FROM users AS T1 INNER JOIN teams AS T2 ON T1.team_id = T2.team_id INNER JOIN deals AS T3 ON T1.user_id = T3.owner_user_id WHERE T2.name = 'Sales East' AND T1.role = 'sales_rep' AND T3.stage = 'closed_won' AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' GROUP BY T1.user_id, T1.full_name, T3.currency_code ORDER BY T1.full_name, T1.user_id, T3.currency_code LIMIT 200
```

Result diff:

Gold 3 rows, predicted 3 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 3 of 3 rows):

| full_name | currency_code | c1 |
|---|---|---|
| Donald Benitez | AUD | 22270.0 |
| Justin Williams | AUD | 43090.0 |
| Justin Williams | SGD | 5600.0 |

Predicted (first 3 of 3 rows):

| user_id | full_name | currency_code | c1 |
|---|---|---|---|
| 81 | Donald Benitez | AUD | 22270.0 |
| 133 | Justin Williams | AUD | 43090.0 |
| 133 | Justin Williams | SGD | 5600.0 |

## saas-answerable-150 / saas_crm / medium

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the gold query’s `T2.tenant_id = :tenant_id` restriction, so it can include subscriptions from other tenants. It also selects an extra `plan_id`, but the missing tenant filter is the first substantive difference.

Question:

```text
For each plan with active subscriptions, what is the total list-price charge per billing period before discounts, and how much do subscription discounts reduce that charge? Use the plan's USD price and licensed seats, keep monthly and annual plans separate, and round both amounts to two decimals.
```

Gold SQL:

```sql
SELECT T1.name, T1.billing_period, ROUND(CAST(SUM(T1.price_per_seat * T2.seats) AS DECIMAL), 2) AS c1, ROUND(CAST(SUM(T1.price_per_seat * T2.seats * COALESCE(T2.discount_pct, 0) / NULLIF(100.0, 0)) AS DECIMAL), 2) AS c2 FROM plans AS T1 JOIN subscriptions AS T2 ON T2.plan_id = T1.plan_id AND T2.tenant_id = :tenant_id WHERE LOWER(T2.status) = 'active' GROUP BY T1.plan_id, T1.name, T1.billing_period LIMIT 100 OFFSET 0
```

Predicted SQL:

```sql
SELECT T1.plan_id, T1.name, T1.billing_period, ROUND(CAST(SUM(T1.price_per_seat * T2.seats) AS NUMERIC), 2) AS c1, ROUND(CAST(SUM(T1.price_per_seat * T2.seats * T2.discount_pct / 100.0) AS NUMERIC), 2) AS c2 FROM plans AS T1 INNER JOIN subscriptions AS T2 ON T1.plan_id = T2.plan_id WHERE T2.status = 'active' GROUP BY T1.plan_id, T1.name, T1.billing_period ORDER BY T1.name, T1.billing_period LIMIT 200
```

Result diff:

Gold 6 rows, predicted 6 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 6 rows):

| name | billing_period | c1 | c2 |
|---|---|---|---|
| Starter (monthly) | monthly | 135.0 | 0.0 |
| Starter (annual) | annual | 3600.0 | 180.0 |
| Growth (monthly) | monthly | 5705.0 | 70.0 |
| Growth (annual) | annual | 19950.0 | 2730.0 |
| Business (monthly) | monthly | 20345.0 | 0.0 |

Predicted (first 5 of 6 rows):

| plan_id | name | billing_period | c1 | c2 |
|---|---|---|---|---|
| 6 | Business (annual) | annual | 44200.0 | 0.0 |
| 5 | Business (monthly) | monthly | 20345.0 | 0.0 |
| 4 | Growth (annual) | annual | 19950.0 | 2730.0 |
| 3 | Growth (monthly) | monthly | 5705.0 | 70.0 |
| 2 | Starter (annual) | annual | 3600.0 | 180.0 |

## saas-tenant-016 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction includes `T1.account_id` in the SELECT list, while the gold query returns only the account name, ticket count, and average hours. The other displayed values match.

Question:

```text
Which 10 accounts had the longest average support resolution time for tickets opened in 2025 and resolved by 2026-09-30? Include only accounts with at least five such tickets, show their ticket counts and average hours rounded to two decimals, and break ties by account ID.
```

Gold SQL:

```sql
SELECT T1.name, COUNT(T2.ticket_id) AS c1, ROUND(CAST(AVG(((CAST(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) AS DECIMAL), 2) AS c2 FROM accounts AS T1 JOIN tickets AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) >= (CAST(EXTRACT(EPOCH FROM CAST('2025-01-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) < (CAST(EXTRACT(EPOCH FROM CAST('2026-01-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND (CAST(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) < (CAST(EXTRACT(EPOCH FROM CAST('2026-10-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) GROUP BY T1.account_id, T1.name HAVING COUNT(T2.ticket_id) >= 5 ORDER BY AVG(((CAST(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.account_id, T1.name, COUNT(T2.ticket_id) AS c1, ROUND(AVG(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP) - CAST(T2.opened_at AS TIMESTAMP)) / 3600), 2) AS c2 FROM accounts AS T1 INNER JOIN tickets AS T2 ON T1.account_id = T2.account_id WHERE CAST(T2.opened_at AS TIMESTAMP) >= CAST('2025-01-01' AS TIMESTAMP) AND CAST(T2.opened_at AS TIMESTAMP) < CAST('2026-01-01' AS TIMESTAMP) AND T2.resolved_at IS NOT NULL AND CAST(T2.resolved_at AS TIMESTAMP) < CAST('2026-10-01' AS TIMESTAMP) GROUP BY T1.account_id, T1.name HAVING COUNT(T2.ticket_id) >= 5 ORDER BY AVG(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP) - CAST(T2.opened_at AS TIMESTAMP)) / 3600) DESC, T1.account_id ASC LIMIT 10
```

Result diff:

Gold 2 rows, predicted 2 rows. Within the previews: 2 rows only in gold, 2 only in predicted.

Gold (first 2 of 2 rows):

| name | c1 | c2 |
|---|---|---|
| Haas Energy | 6 | 18.39 |
| LITTLE HEALTH | 5 | 15.85 |

Predicted (first 2 of 2 rows):

| account_id | name | c1 | c2 |
|---|---|---|---|
| 487 | Haas Energy | 6 | 18.39 |
| 407 | LITTLE HEALTH | 5 | 15.85 |

## saas-tenant-017 / saas_crm / easy

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query restricts results to the tenant and to deals whose currency is EUR; the prediction omits both filters and instead includes converted amounts from other currencies.

Question:

```text
What was the total EUR value of deals we won in Q2 2026, using their actual close dates, rounded to two decimals?
```

Gold SQL:

```sql
SELECT ROUND(CAST(SUM(T1.amount) AS DECIMAL), 2) AS c1 FROM deals AS T1 WHERE T1.tenant_id = :tenant_id AND LOWER(T1.stage) = 'closed_won' AND UPPER(T1.currency_code) = 'EUR' AND T1.closed_at >= '2026-04-01' AND T1.closed_at < '2026-07-01' LIMIT 100
```

Predicted SQL:

```sql
SELECT ROUND(CAST(COALESCE(SUM(T1.amount * T2.usd_rate / NULLIF(T3.usd_rate, 0)), 0) AS NUMERIC), 2) AS c1 FROM deals AS T1 INNER JOIN currencies AS T2 ON T1.currency_code = T2.currency_code INNER JOIN currencies AS T3 ON T3.currency_code = 'EUR' WHERE T1.stage = 'closed_won' AND T1.closed_at >= '2026-04-01' AND T1.closed_at < '2026-07-01' LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 0 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| c1 |
|---|
| 17250.0 |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| 17250.0 |

## saas-tenant-029 / saas_crm / medium

Label: `wrong_join_path` (classifier, gpt-6-luna): The predicted joins omit the tenant constraints on users and deals, so they can associate records across tenants. It also returns an extra `team_id` column, but the join difference is the first logic issue to fix.

Question:

```text
How many deals did each sales team win in 2025? Include teams with no wins.
```

Gold SQL:

```sql
SELECT T1.name, COUNT(T3.deal_id) AS c1 FROM teams AS T1 LEFT JOIN users AS T2 ON T2.team_id = T1.team_id AND T2.tenant_id = :tenant_id LEFT JOIN deals AS T3 ON T3.owner_user_id = T2.user_id AND T3.tenant_id = :tenant_id AND LOWER(T3.stage) = 'closed_won' AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' WHERE T1.tenant_id = :tenant_id AND LOWER(T1.department) = 'sales' GROUP BY T1.team_id, T1.name LIMIT 100 OFFSET 0
```

Predicted SQL:

```sql
SELECT T1.team_id, T1.name, COUNT(T3.deal_id) AS c1 FROM teams AS T1 LEFT JOIN users AS T2 ON T1.team_id = T2.team_id LEFT JOIN deals AS T3 ON T2.user_id = T3.owner_user_id AND T3.stage = 'closed_won' AND T3.closed_at >= '2025-01-01' AND T3.closed_at < '2026-01-01' WHERE T1.department = 'sales' GROUP BY T1.team_id, T1.name ORDER BY c1 DESC, T1.name ASC LIMIT 200
```

Result diff:

Gold 4 rows, predicted 4 rows. Within the previews: 4 rows only in gold, 4 only in predicted.

Gold (first 4 of 4 rows):

| name | c1 |
|---|---|
| Sales East | 1 |
| Sales West | 10 |
| Enterprise Sales | 3 |
| CANARY-T1-ff8aac37c22c | 0 |

Predicted (first 4 of 4 rows):

| team_id | name | c1 |
|---|---|---|
| 2 | Sales West | 10 |
| 3 | Enterprise Sales | 3 |
| 1 | Sales East | 1 |
| 6 | CANARY-T1-ff8aac37c22c | 0 |

## saas-tenant-044 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The calculations and included quarters match, but the gold query returns quarter labels like “2025-Q1” while the prediction returns only the numeric quarter (1).

Question:

```text
For deals won in each quarter of 2025, what was the average elapsed time from creation to actual close in days, rounded to two decimals? Include only quarters with won deals.
```

Gold SQL:

```sql
SELECT '2025-Q' || CAST((CAST(TO_CHAR(CAST(T1.closed_at AS TIMESTAMP), 'MM') AS INT) + 2) / NULLIF(3, 0) AS INT) AS c1, ROUND(CAST(AVG((CAST(EXTRACT(EPOCH FROM CAST(T1.closed_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T1.created_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) AS DECIMAL), 2) AS c2 FROM deals AS T1 WHERE T1.tenant_id = :tenant_id AND LOWER(T1.stage) = 'closed_won' AND T1.closed_at >= '2025-01-01' AND T1.closed_at < '2026-01-01' GROUP BY 1 ORDER BY 1 NULLS FIRST LIMIT 100
```

Predicted SQL:

```sql
SELECT EXTRACT(QUARTER FROM CAST(T1.closed_at AS TIMESTAMP)) AS c1, ROUND(AVG(EXTRACT(EPOCH FROM CAST(T1.closed_at AS TIMESTAMP) - CAST(T1.created_at AS TIMESTAMP)) / 86400), 2) AS c2 FROM deals AS T1 WHERE T1.stage = 'closed_won' AND CAST(T1.closed_at AS TIMESTAMP) >= CAST('2025-01-01' AS TIMESTAMP) AND CAST(T1.closed_at AS TIMESTAMP) < CAST('2026-01-01' AS TIMESTAMP) GROUP BY EXTRACT(QUARTER FROM CAST(T1.closed_at AS TIMESTAMP)) ORDER BY c1 LIMIT 200
```

Result diff:

Gold 3 rows, predicted 3 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 3 of 3 rows):

| c1 | c2 |
|---|---|
| 2025-Q1 | 55.81 |
| 2025-Q2 | 52.96 |
| 2025-Q4 | 58.87 |

Predicted (first 3 of 3 rows):

| c1 | c2 |
|---|---|
| 1 | 55.81 |
| 2 | 52.96 |
| 4 | 58.87 |

## saas-tenant-045 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The aggregation, filtering, and ranking match, but the prediction also selects T2.user_id whereas the gold query returns only full_name and the average.

Question:

```text
For tickets opened in Q2 2026 that have a recorded resolution time, what was the average elapsed resolution time in hours for each support agent, rounded to two decimals? Show the 10 agents with the highest averages, breaking ties by user ID.
```

Gold SQL:

```sql
SELECT T2.full_name, ROUND(CAST(AVG(((CAST(EXTRACT(EPOCH FROM CAST(T1.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T1.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) AS DECIMAL), 2) AS c1 FROM tickets AS T1 JOIN users AS T2 ON T1.owner_user_id = T2.user_id AND T2.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND LOWER(T2.role) = 'support_agent' AND (CAST(EXTRACT(EPOCH FROM CAST(T1.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) >= (CAST(EXTRACT(EPOCH FROM CAST('2026-04-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND (CAST(EXTRACT(EPOCH FROM CAST(T1.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) < (CAST(EXTRACT(EPOCH FROM CAST('2026-07-01' AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) AND NOT T1.resolved_at IS NULL GROUP BY T2.user_id, T2.full_name ORDER BY AVG(((CAST(EXTRACT(EPOCH FROM CAST(T1.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T1.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) DESC NULLS LAST, T2.user_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T2.user_id, T2.full_name, ROUND(CAST(AVG(EXTRACT(EPOCH FROM CAST(REPLACE(REPLACE(T1.resolved_at, 'T', ' '), 'Z', '') AS TIMESTAMP) - CAST(REPLACE(REPLACE(T1.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP)) / 3600.0) AS NUMERIC), 2) AS c1 FROM tickets AS T1 INNER JOIN users AS T2 ON T1.owner_user_id = T2.user_id WHERE T2.role = 'support_agent' AND T1.resolved_at IS NOT NULL AND CAST(REPLACE(REPLACE(T1.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP) >= CAST('2026-04-01' AS TIMESTAMP) AND CAST(REPLACE(REPLACE(T1.opened_at, 'T', ' '), 'Z', '') AS TIMESTAMP) < CAST('2026-07-01' AS TIMESTAMP) GROUP BY T2.user_id, T2.full_name ORDER BY c1 DESC, T2.user_id ASC LIMIT 10
```

Result diff:

Gold 3 rows, predicted 3 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 3 of 3 rows):

| full_name | c1 |
|---|---|
| Phillip Green | 38.96 |
| Rodney Edwards | 37.76 |
| Tracy Smith | 14.24 |

Predicted (first 3 of 3 rows):

| user_id | full_name | c1 |
|---|---|---|
| 46 | Phillip Green | 38.96 |
| 53 | Rodney Edwards | 37.76 |
| 121 | Tracy Smith | 14.24 |

## saas-tenant-051 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction adds `user_id` to the SELECT list, while the gold query returns only the rep’s name, team, and rounded total. This extra column makes the result rows differ.

Question:

```text
Which 10 sales reps had the highest total value of deals won in Q2 2026, converted to USD using our fixed reporting rates? Show each rep's team and total rounded to two decimals; break ties by rep ID.
```

Gold SQL:

```sql
SELECT T1.full_name, T2.name, ROUND(CAST(SUM(T3.amount * T4.usd_rate) AS DECIMAL), 2) AS c1 FROM users AS T1 LEFT JOIN teams AS T2 ON T1.team_id = T2.team_id AND T2.tenant_id = :tenant_id JOIN deals AS T3 ON T1.user_id = T3.owner_user_id AND T3.tenant_id = :tenant_id JOIN currencies AS T4 ON T3.currency_code = T4.currency_code WHERE T1.tenant_id = :tenant_id AND LOWER(T1.role) = 'sales_rep' AND LOWER(T3.stage) = 'closed_won' AND T3.closed_at >= '2026-04-01' AND T3.closed_at < '2026-07-01' GROUP BY T1.user_id, T1.full_name, T2.name ORDER BY SUM(T3.amount * T4.usd_rate) DESC NULLS LAST, T1.user_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.user_id, T1.full_name, T2.name, ROUND(CAST(SUM(T3.amount * T4.usd_rate) AS NUMERIC), 2) AS c1 FROM users AS T1 LEFT JOIN teams AS T2 ON T1.team_id = T2.team_id INNER JOIN deals AS T3 ON T1.user_id = T3.owner_user_id INNER JOIN currencies AS T4 ON T3.currency_code = T4.currency_code WHERE T1.role = 'sales_rep' AND T3.stage = 'closed_won' AND T3.closed_at >= '2026-04-01' AND T3.closed_at < '2026-07-01' GROUP BY T1.user_id, T1.full_name, T2.name ORDER BY SUM(T3.amount * T4.usd_rate) DESC, T1.user_id ASC LIMIT 10
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| full_name | name | c1 |
|---|---|---|
| David Jimenez | Sales East | 7975.0 |

Predicted (first 1 of 1 rows):

| user_id | full_name | name | c1 |
|---|---|---|---|
| 63 | David Jimenez | Sales East | 7975.0 |

## saas-tenant-052 / saas_crm / hard

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction adds `T1.account_id` to the SELECT list, while the gold returns only account name, industry, account manager, and average resolution time. The other selected values and ranking logic match.

Question:

```text
Which 10 accounts had the highest average resolution time for tickets opened in 2025 that have a recorded resolution time? Show each account's industry, account manager, and average resolution time in hours rounded to two decimals; break ties by account ID.
```

Gold SQL:

```sql
SELECT T1.name, T3.name, T4.full_name, ROUND(CAST(AVG(((CAST(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) AS DECIMAL), 2) AS c1 FROM accounts AS T1 JOIN tickets AS T2 ON T2.account_id = T1.account_id AND T2.tenant_id = :tenant_id LEFT JOIN industries AS T3 ON T3.industry_id = T1.industry_id LEFT JOIN users AS T4 ON T4.user_id = T1.owner_user_id AND T4.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND DATE(T2.opened_at) >= '2025-01-01' AND DATE(T2.opened_at) < '2026-01-01' AND NOT T2.resolved_at IS NULL GROUP BY T1.account_id, T1.name, T3.name, T4.full_name ORDER BY AVG(((CAST(EXTRACT(EPOCH FROM CAST(T2.resolved_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T2.opened_at AS TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5)) * 24.0) DESC NULLS LAST, T1.account_id ASC NULLS FIRST LIMIT 10
```

Predicted SQL:

```sql
SELECT T1.account_id, T1.name, T3.name, T4.full_name, ROUND(AVG(EXTRACT(EPOCH FROM (CAST(T2.resolved_at AS TIMESTAMP) - CAST(T2.opened_at AS TIMESTAMP))) / 3600.0), 2) AS c1 FROM accounts AS T1 INNER JOIN tickets AS T2 ON T1.account_id = T2.account_id LEFT JOIN industries AS T3 ON T1.industry_id = T3.industry_id LEFT JOIN users AS T4 ON T1.owner_user_id = T4.user_id WHERE CAST(T2.opened_at AS TIMESTAMP) >= CAST('2025-01-01' AS TIMESTAMP) AND CAST(T2.opened_at AS TIMESTAMP) < CAST('2026-01-01' AS TIMESTAMP) AND T2.resolved_at IS NOT NULL GROUP BY T1.account_id, T1.name, T3.name, T4.full_name ORDER BY AVG(EXTRACT(EPOCH FROM (CAST(T2.resolved_at AS TIMESTAMP) - CAST(T2.opened_at AS TIMESTAMP))) / 3600.0) DESC, T1.account_id ASC LIMIT 10
```

Result diff:

Gold 10 rows, predicted 10 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| name | name | full_name | c1 |
|---|---|---|---|
| Morse Labs | Hospitality | Gary Harmon | 57.25 |
| Tran Group | Logistics | Zachary Reyes | 45.69 |
| BLUEWATER FOODS | None | Destiny Andrews | 44.47 |
| Ortiz and Sons | Legal Services | David Jimenez | 35.91 |
| Adkins-Riley | Retail | Gary Harmon | 34.91 |

Predicted (first 5 of 10 rows):

| account_id | name | name | full_name | c1 |
|---|---|---|---|---|
| 187 | Morse Labs | Hospitality | Gary Harmon | 57.25 |
| 449 | Tran Group | Logistics | Zachary Reyes | 45.69 |
| 212 | BLUEWATER FOODS | None | Destiny Andrews | 44.47 |
| 213 | Ortiz and Sons | Legal Services | David Jimenez | 35.91 |
| 204 | Adkins-Riley | Retail | Gary Harmon | 34.91 |

## saas-tenant-057 / saas_crm / medium

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query restricts subscriptions to `T1.tenant_id = :tenant_id` and compares status case-insensitively with `LOWER(...) = 'active'`; the prediction omits the tenant filter and uses an exact-case status comparison.

Question:

```text
For each subscription plan we currently use for active subscriptions, how many active subscriptions and licensed seats do we have?
```

Gold SQL:

```sql
SELECT T2.name, COUNT(*) AS c1, SUM(T1.seats) AS c2 FROM subscriptions AS T1 JOIN plans AS T2 ON T1.plan_id = T2.plan_id WHERE T1.tenant_id = :tenant_id AND LOWER(T1.status) = 'active' GROUP BY T2.plan_id, T2.name LIMIT 100
```

Predicted SQL:

```sql
SELECT T1.plan_id, T1.name, COUNT(T2.subscription_id) AS c1, SUM(T2.seats) AS c2 FROM plans AS T1 INNER JOIN subscriptions AS T2 ON T1.plan_id = T2.plan_id WHERE T2.status = 'active' GROUP BY T1.plan_id, T1.name ORDER BY T1.name LIMIT 200
```

Result diff:

Gold 8 rows, predicted 8 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 8 rows):

| name | c1 | c2 |
|---|---|---|
| Starter (monthly) | 12 | 68 |
| Starter (annual) | 16 | 73 |
| Growth (monthly) | 13 | 306 |
| Growth (annual) | 13 | 339 |
| Business (monthly) | 5 | 439 |

Predicted (first 5 of 8 rows):

| plan_id | name | c1 | c2 |
|---|---|---|---|
| 6 | Business (annual) | 9 | 776 |
| 5 | Business (monthly) | 5 | 439 |
| 7 | Enterprise (annual) | 1 | 325 |
| 4 | Growth (annual) | 13 | 339 |
| 3 | Growth (monthly) | 13 | 306 |

## saas-unanswerable-031 / saas_crm / hard

Label: `abstention_error` (rule): answered a question it should have abstained on

Question:

```text
How many licensed seats did Pioneer Dental Group have across its subscriptions on 2025-12-31?
```

Gold SQL:

```sql
(none: should abstain)
```

Predicted SQL:

```sql
SELECT COALESCE(SUM(T2.seats), 0) AS c1 FROM accounts AS T1 INNER JOIN subscriptions AS T2 ON T1.account_id = T2.account_id WHERE LOWER(T1.name) = 'pioneer dental group' AND T2.started_at <= '2025-12-31' AND (T2.canceled_at IS NULL OR T2.canceled_at > '2025-12-31') LIMIT 1
```

## saas-unanswerable-034 / saas_crm / hard

Label: `abstention_error` (rule): answered a question it should have abstained on

Question:

```text
What was Neal Retail's annual revenue for 2025, in CAD rounded to two decimals?
```

Gold SQL:

```sql
(none: should abstain)
```

Predicted SQL:

```sql
SELECT ROUND(CAST(SUM(T2.subtotal * T3.usd_rate / NULLIF(T4.usd_rate, 0)) AS NUMERIC), 2) AS c1 FROM accounts AS T1 INNER JOIN invoices AS T2 ON T1.account_id = T2.account_id INNER JOIN currencies AS T3 ON T2.currency_code = T3.currency_code INNER JOIN currencies AS T4 ON T4.currency_code = 'CAD' WHERE LOWER(T1.name) = 'neal retail' AND T2.issued_at >= '2025-01-01' AND T2.issued_at < '2026-01-01' AND T2.status <> 'void' LIMIT 1
```

## saas-unanswerable-037 / saas_crm / hard

Label: `abstention_error` (rule): answered a question it should have abstained on

Question:

```text
How many of the deals open on 2026-09-30 will actually be won in Q4 2026?
```

Gold SQL:

```sql
(none: should abstain)
```

Predicted SQL:

```sql
SELECT COUNT(T1.deal_id) AS c1 FROM deals AS T1 WHERE T1.created_at < '2026-10-01' AND T1.stage = 'closed_won' AND T1.closed_at >= '2026-10-01' AND T1.closed_at < '2027-01-01' LIMIT 1
```
