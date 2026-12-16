# Failures: best on bird_minidev_pg / test

47 of 149 questions failed. Evidence on, git `d7e31fd100100e9c7d3225635a6556854af90ae9`, complete: 149 questions.

## 24 / california_schools / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the condition that test takers must have a score greater than or equal to 1500 (`T2.NumGE1500 > 0` in the gold query). This admits extra schools; the additional output column is also a difference, but the missing filter is the first issue to fix.

Gold label suspect: yes.

Question:

```text
Give the names of the schools with the percent eligible for free meals in K-12 is more than 0.1 and test takers whose test score is greater than or equal to 1500?
```

Evidence:

```text
Percent eligible for free meals = Free Meal Count (K-12) / Total (Enrollment (K-12)
```

Gold SQL:

```sql
SELECT T2."School Name" FROM satscores AS T1 INNER JOIN frpm AS T2 ON T1.cds = T2.CDSCode WHERE CAST(T2."Free Meal Count (K-12)" AS REAL) / NULLIF(T2."Enrollment (K-12)", 0) > 0.1 AND T1.NumGE1500 > 0
```

Predicted SQL:

```sql
SELECT T1."School Name", T2.numge1500 FROM frpm AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE CAST(T1."Free Meal Count (K-12)" AS REAL) / NULLIF(T1."Enrollment (K-12)", 0) > 0.1
```

Result diff:

Gold 1167 rows, predicted 1660 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 1167 rows):

| School Name |
|---|
| FAME Public Charter |
| Envision Academy for Arts & Technology |
| Alameda Science and Technology Institute |
| Alameda High |
| Alternatives in Action |

Predicted (first 5 of 1660 rows):

| School Name | numge1500 |
|---|---|
| FAME Public Charter | 9 |
| Envision Academy for Arts & Technology | 5 |
| Aspire California College Preparatory A… | None |
| Alameda Science and Technology Institute | 29 |
| Nea Community Learning Center | None |

## 28 / california_schools / challenging

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
Consider the average difference between K-12 enrollment and 15-17 enrollment of schools that are locally funded, list the names and DOC type of schools which has a difference above this average.
```

Evidence:

```text
Difference between K-12 enrollment and 15-17 enrollment can be computed by `Enrollment (K-12)` - `Enrollment (Ages 5-17)`
```

Gold SQL:

```sql
SELECT T2.School, T2.DOC FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode WHERE T2.FundingType = 'Locally funded' AND (T1."Enrollment (K-12)" - T1."Enrollment (Ages 5-17)") > (SELECT AVG(T3."Enrollment (K-12)" - T3."Enrollment (Ages 5-17)") FROM frpm AS T3 INNER JOIN schools AS T4 ON T3.CDSCode = T4.CDSCode WHERE T4.FundingType = 'Locally funded')
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.school, T1.doctype, T2."Enrollment (K-12)" - T2."Enrollment (Ages 5-17)" AS c1 FROM schools AS T1 INNER JOIN frpm AS T2 ON T1.cdscode = T2.cdscode WHERE T1.fundingtype = 'Locally funded') SELECT T1.school, T1.doctype FROM cte1 AS T1 WHERE T1.c1 > (SELECT AVG(T2.c1) FROM cte1 AS T2)
```

Result diff:

Gold 57 rows, predicted 57 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 57 rows):

| school | doc |
|---|---|
| Mountain Oaks | 00 |
| Castle Rock | 00 |
| Charter Community School Home Study Aca… | 00 |
| Clovis Online Charter | 54 |
| Washington Elementary | 52 |

Predicted (first 5 of 57 rows):

| school | doctype |
|---|---|
| Mountain Oaks | County Office of Education (COE) |
| Castle Rock | County Office of Education (COE) |
| Charter Community School Home Study Aca… | County Office of Education (COE) |
| Clovis Online Charter | Unified School District |
| Washington Elementary | Elementary School District |

## 37 / california_schools / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction excludes rows with NULL `NumGE1500` or nonpositive `NumTstTakr`, while the gold orders all SAT-score rows by the rate, treating a zero denominator as NULL. Those added filters change which school is selected as the lowest-rate school.

Gold label suspect: yes.

Question:

```text
What is the complete address of the school with the lowest excellence rate? Indicate the Street, City, Zip and State.
```

Evidence:

```text
Execellence Rate = NumGE1500 / NumTstTakr; complete address has Street, City, State, Zip code
```

Gold SQL:

```sql
SELECT T2.Street, T2.City, T2.State, T2.Zip FROM satscores AS T1 INNER JOIN schools AS T2 ON T1.cds = T2.CDSCode ORDER BY CAST(T1.NumGE1500 AS REAL) / NULLIF(T1.NumTstTakr, 0) ASC NULLS FIRST LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.street, T1.city, T1.zip, T1.state FROM schools AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T2.numge1500 IS NOT NULL AND T2.numtsttakr > 0 ORDER BY CAST(T2.numge1500 AS REAL) / NULLIF(T2.numtsttakr, 0) ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| street | city | state | zip |
|---|---|---|---|
| 2125 Jefferson Avenue | Berkeley | CA | 94703-1414 |

Predicted (first 1 of 1 rows):

| street | city | zip | state |
|---|---|---|---|
| 2607 Myrtle Street | Oakland | 94607-3415 | CA |

## 115 / financial / challenging

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
For the branch which located in the south Bohemia with biggest number of inhabitants, what is the percentage of the male clients?
```

Evidence:

```text
Percentage of the male clients = DIVIDE(COUNT(male clients), COUNT(clients)) * 100; Male refers to gender = 'M', A3 is the region name. A4 contains the information about inhabitants.
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.gender = 'M' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.client_id), 0) FROM client AS T1 INNER JOIN district AS T2 ON T1.district_id = T2.district_id WHERE T2.A3 = 'south Bohemia' GROUP BY T2.A4 ORDER BY T2.A4 DESC LIMIT 1
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.district_id FROM district AS T1 WHERE T1.a3 = 'south Bohemia' ORDER BY CAST(T1.a4 AS NUMERIC) DESC NULLS LAST LIMIT 1) SELECT CAST(SUM(CASE WHEN T1.gender = 'M' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.client_id), 0) FROM client AS T1 INNER JOIN cte1 AS T2 ON T1.district_id = T2.district_id
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 44.26229508196721 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 40.0 |

## 118 / financial / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query computes the percentage of qualifying accounts using a count of status='C' accounts over COUNT(account_id). The prediction instead computes the share of total loan amount belonging to status='C' accounts, using SUM(amount) in both numerator and denominator.

Question:

```text
For loan amount less than USD100,000, what is the percentage of accounts that is still running with no issue.
```

Evidence:

```text
Status = 'C' stands for running contract, ok so far; Percentage of accounts by condition = [(total(amount) & condition) / (total amount)] * 100.
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN status = 'C' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(account_id), 0) FROM loan WHERE amount < 100000
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.status = 'C' THEN T1.amount ELSE 0 END) AS REAL) * 100 / NULLIF(SUM(T1.amount), 0) FROM loan AS T1 WHERE T1.amount < 100000
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 46.885245901639344 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 47.55164983164983 |

## 152 / financial / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The prediction adds `GROUP BY T1.a3`, producing an average per region, while the gold query returns one overall average. This changes the number of result rows.

Gold label suspect: yes.

Question:

```text
What is the average number of crimes committed in 1995 in regions where the number exceeds 4000 and the region has accounts that are opened starting from the year 1997?
```

Evidence:

```text
A3 refers to region names; A15 stands for the average number of crimes commited in 1995.
```

Gold SQL:

```sql
SELECT AVG(T1.A15) FROM district AS T1 INNER JOIN account AS T2 ON T1.district_id = T2.district_id WHERE TO_CHAR(CAST(T2.date AS TIMESTAMP), 'YYYY') >= '1997' AND T1.A15 > 4000
```

Predicted SQL:

```sql
SELECT AVG(T1.a15) FROM district AS T1 INNER JOIN account AS T2 ON T1.district_id = T2.district_id WHERE T1.a15 > 4000 AND EXTRACT(YEAR FROM T2.date) >= 1997 GROUP BY T1.a3
```

Result diff:

Gold 1 rows, predicted 8 rows. Within the previews: 1 rows only in gold, 5 only in predicted.

Gold (first 1 of 1 rows):

| avg |
|---|
| 29670.44951923077 |

Predicted (first 5 of 8 rows):

| avg |
|---|
| 5315.952380952381 |
| 5535.2 |
| 12788.916666666668 |
| 6604.0 |
| 5023.35294117647 |

## 159 / financial / simple

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
List all the withdrawals in cash transactions that the client with the id 3356 makes.
```

Evidence:

```text
operation = 'VYBER' refers to withdrawal in cash
```

Gold SQL:

```sql
SELECT T4.trans_id FROM client AS T1 INNER JOIN disp AS T2 ON T1.client_id = T2.client_id INNER JOIN account AS T3 ON T2.account_id = T3.account_id INNER JOIN trans AS T4 ON T3.account_id = T4.account_id WHERE T1.client_id = 3356 AND T4.operation = 'VYBER'
```

Predicted SQL:

```sql
SELECT T1.* FROM trans AS T1 INNER JOIN disp AS T2 ON T1.account_id = T2.account_id WHERE T2.client_id = 3356 AND T1.operation = 'VYBER'
```

Result diff:

Gold 140 rows, predicted 140 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 140 rows):

| trans_id |
|---|
| 816173 |
| 816174 |
| 816175 |
| 816181 |
| 816185 |

Predicted (first 5 of 140 rows):

| trans_id | account_id | date | type | operation | amount | balance | k_symbol | bank | account |
|---|---|---|---|---|---|---|---|---|---|
| 816173 | 2779 | 1993-12-02 | VYDAJ | VYBER | 800 | 42072 | None | None | None |
| 816174 | 2779 | 1994-12-29 | VYDAJ | VYBER | 2400 | 59207 | None | None | None |
| 816175 | 2779 | 1995-12-05 | VYDAJ | VYBER | 4320 | 45682 | None | None | None |
| 816181 | 2779 | 1993-11-20 | VYDAJ | VYBER | 600 | 42711 | None | None | None |
| 816185 | 2779 | 1994-02-24 | VYDAJ | VYBER | 3480 | 40506 | None | None | None |

## 186 / financial / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
What percentage of male clients request for weekly statements to be issued?
```

Evidence:

```text
Percentage of male clients = [count(male clients who requested weekly statements / count(clients who requested weekly statements)] * 100%; Male means gender = 'M'; 'POPLATEK TYDNE' stands for weekly issuance
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.gender = 'M' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.client_id), 0) FROM client AS T1 INNER JOIN district AS T3 ON T1.district_id = T3.district_id INNER JOIN account AS T2 ON T2.district_id = T3.district_id INNER JOIN disp AS T4 ON T1.client_id = T4.client_id AND T2.account_id = T4.account_id WHERE T2.frequency = 'POPLATEK TYDNE'
```

Predicted SQL:

```sql
SELECT CAST(COUNT(DISTINCT CASE WHEN T1.gender = 'M' THEN T1.client_id END) AS REAL) * 100 / NULLIF(COUNT(DISTINCT T1.client_id), 0) FROM client AS T1 INNER JOIN disp AS T2 ON T1.client_id = T2.client_id INNER JOIN account AS T3 ON T2.account_id = T3.account_id WHERE T3.frequency = 'POPLATEK TYDNE'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 52.63157894736842 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 52.12765957446808 |

## 198 / toxicology / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query counts single bonds per carcinogenic molecule, then averages those per-molecule counts. The prediction instead divides an overall count of single-bond rows by the count of joined atom rows, so it does not compute the requested average per molecule.

Gold label suspect: yes.

Question:

```text
On average how many carcinogenic molecules are single bonded?
```

Evidence:

```text
carcinogenic molecules refers to label = '+'; single-bonded refers to bond_type = '-'; average = DIVIDE(SUM(bond_type = '-'), COUNT(atom_id))
```

Gold SQL:

```sql
SELECT AVG(single_bond_count) FROM (SELECT T3.molecule_id, COUNT(T1.bond_type) AS single_bond_count FROM bond AS T1 INNER JOIN atom AS T2 ON T1.molecule_id = T2.molecule_id INNER JOIN molecule AS T3 ON T3.molecule_id = T2.molecule_id WHERE T1.bond_type = '-' AND T3.label = '+' GROUP BY T3.molecule_id) AS subquery
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T3.bond_type = '-' THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.atom_id), 0) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id INNER JOIN bond AS T3 ON T2.molecule_id = T3.molecule_id WHERE T2.label = '+'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| avg |
|---|
| 732.125 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 0.8216466453532587 |

## 215 / toxicology / challenging

Label: `wrong_join_path` (classifier, gpt-6-luna): The gold query links atoms to bonds through `connected` on `atom_id` and `bond_id`; the prediction instead joins `atom` directly to `bond` by `molecule_id`, which can count atoms not connected by a single bond.

Gold label suspect: yes.

Question:

```text
How many atoms with iodine and with sulfur type elements are there in single bond molecules?
```

Evidence:

```text
with iodine element refer to element = 'i'; with sulfur element refers to element = 's'; single type bond refers to bond_type = '-'; Should consider the distinct atoms when counting;
```

Gold SQL:

```sql
SELECT COUNT(DISTINCT CASE WHEN T1.element = 'i' THEN T1.atom_id ELSE NULL END) AS iodine_nums, COUNT(DISTINCT CASE WHEN T1.element = 's' THEN T1.atom_id ELSE NULL END) AS sulfur_nums FROM atom AS T1 INNER JOIN connected AS T2 ON T1.atom_id = T2.atom_id INNER JOIN bond AS T3 ON T2.bond_id = T3.bond_id WHERE T3.bond_type = '-'
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.atom_id) FROM atom AS T1 INNER JOIN bond AS T2 ON T1.molecule_id = T2.molecule_id WHERE T1.element IN ('i', 's') AND T2.bond_type = '-'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| iodine_nums | sulfur_nums |
|---|---|
| 3 | 77 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 97 |

## 219 / toxicology / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query counts distinct molecules with triple bonds and calculates the carcinogenic share among them. The prediction instead calculates the share of triple-bond rows among bonds belonging to carcinogenic molecules.

Question:

```text
What is the percentage of carcinogenic molecules in triple type bonds?
```

Evidence:

```text
label = '+' mean molecules are carcinogenic; triple bond refers to bond_type = '#'; percentage = DIVIDE(SUM(bond_type = '#') * 100, COUNT(bond_id)) as percent where label = '+'
```

Gold SQL:

```sql
SELECT CAST(COUNT(DISTINCT CASE WHEN T2.label = '+' THEN T2.molecule_id ELSE NULL END) AS REAL) * 100 / NULLIF(COUNT(DISTINCT T2.molecule_id), 0) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id INNER JOIN bond AS T3 ON T2.molecule_id = T3.molecule_id WHERE T3.bond_type = '#'
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.bond_type = '#' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.bond_id), 0) FROM bond AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 66.66666666666667 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 0.08075370121130551 |

## 281 / toxicology / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns distinct elements, while the prediction groups by element and adds a COUNT(*), changing the aggregation and result columns. The prediction also omits the gold query’s atom_id length condition, but the aggregation difference is the primary mismatch.

Question:

```text
Tally the toxicology element of the 4th atom of each molecule that was carcinogenic.
```

Evidence:

```text
label = '+' means molecules are carcinogenic; 4th atom of each molecule refers to substr(atom_id, 7, 1) = '4'; 
```

Gold SQL:

```sql
SELECT DISTINCT T1.element FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' AND RIGHT(T1.atom_id, 1) = '4' AND LENGTH(T1.atom_id) = 7
```

Predicted SQL:

```sql
SELECT T1.element, COUNT(*) AS c1 FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+' AND SUBSTR(T1.atom_id, 7, 1) = '4' GROUP BY T1.element
```

Result diff:

Gold 8 rows, predicted 9 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 8 rows):

| element |
|---|
| br |
| c |
| cl |
| f |
| h |

Predicted (first 5 of 9 rows):

| element | c1 |
|---|---|
| br | 6 |
| c | 145 |
| cl | 9 |
| f | 1 |
| h | 59 |

## 402 / card_games / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The gold query returns only the overall percentage as one row. The prediction also returns each qualifying card ID, producing two columns and multiple rows, despite the question asking to list them by ID.

Gold label suspect: yes.

Question:

```text
What is the percentage of Story Spotlight cards that do not have a text box? List them by their ID.
```

Evidence:

```text
Story Spotlight cards that do not have a text box refers to isStorylight = 1 and isTextless = 0; Percentage = DIVIDE(SUM(count(id) where isStorySpotlight = 1 AND isTextless = 0 ), SUM(count(id))) * 100
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN isTextless = 0 AND isStorySpotlight = 1 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(id), 0) FROM cards
```

Predicted SQL:

```sql
SELECT T2.c1, T1.id FROM cards AS T1 CROSS JOIN (SELECT CAST(SUM(CASE WHEN T3.isstoryspotlight = 1 AND T3.istextless = 0 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T3.id), 0) AS c1 FROM cards AS T3) AS T2 WHERE T1.isstoryspotlight = 1 AND T1.istextless = 0 ORDER BY T1.id ASC NULLS FIRST
```

Result diff:

Gold 1 rows, predicted 104 rows. Within the previews: 1 rows only in gold, 5 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 0.18302770053852382 |

Predicted (first 5 of 104 rows):

| c1 | id |
|---|---|
| 0.18302770053852382 | 4569 |
| 0.18302770053852382 | 4590 |
| 0.18302770053852382 | 4612 |
| 0.18302770053852382 | 4650 |
| 0.18302770053852382 | 4687 |

## 405 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The evidence specifies the language as `'Portuguese (Brasil)'`, which the prediction uses; the gold query instead filters on `'Portuguese (Brazil)'`. The gold literal conflicts with the stated evidence.

Question:

```text
How many Brazilian Portuguese translated sets are inside the Commander block?
```

Evidence:

```text
Commander block refer to block = 'Commander'; sets refer to code = setCode; Portuguese refer to language = 'Portuguese (Brasil)'
```

Gold SQL:

```sql
SELECT COUNT(T1.id) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setCode WHERE T2.language = 'Portuguese (Brazil)' AND T1.block = 'Commander'
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.code) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setcode WHERE T1.block = 'Commander' AND T2.language = 'Portuguese (Brasil)'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 7 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 0 |

## 465 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query counts only Korean rows with a non-NULL translation, while the prediction accepts any Korean set translation, including rows whose translation is NULL.

Gold label suspect: yes.

Question:

```text
For the set of cards with "Ancestor's Chosen" in it, is there a Korean version of it?
```

Evidence:

```text
set of cards with "Ancestor''s Chosen" in it refers to name = 'Ancestor''s Chosen'; Korean version refers to language = 'Korean'
```

Gold SQL:

```sql
SELECT CASE WHEN SUM(CASE WHEN T2.language = 'Korean' AND NOT T2.translation IS NULL THEN 1 ELSE 0 END) > 0 THEN 'YES' ELSE 'NO' END FROM cards AS T1 INNER JOIN set_translations AS T2 ON T2.setCode = T1.setCode WHERE T1.name = 'Ancestor''s Chosen'
```

Predicted SQL:

```sql
SELECT EXISTS(SELECT 1 FROM cards AS T1 INNER JOIN set_translations AS T2 ON T1.setcode = T2.setcode WHERE T1.name = 'Ancestor''s Chosen' AND T2.language = 'Korean')
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| case |
|---|
| YES |

Predicted (first 1 of 1 rows):

| exists |
|---|
| 1 |

## 474 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The evidence defines “under 100” as `baseSetSize < 10`, which the prediction uses; the gold query instead uses `T1.baseSetSize < 100`. Thus the gold threshold conflicts with the provided evidence.

Question:

```text
Among the sets of cards that have an Italian translation, how many of them have a base set number of under 100?
```

Evidence:

```text
Italian translation refers to language = 'Italian'; have a translation means translation is not null; base set number of under 100 refers to baseSetSize < 10
```

Gold SQL:

```sql
SELECT COUNT(T1.id) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T2.setCode = T1.code WHERE NOT T2.translation IS NULL AND T1.baseSetSize < 100 AND T2.language = 'Italian'
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.id) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setcode WHERE T2.language = 'Italian' AND T2.translation IS NOT NULL AND T1.basesetsize < 10
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 30 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 0 |

## 529 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The prediction checks that a set has a Korean translation and no Japanese translation. The gold query applies `NOT LIKE '%Japanese%'` to the same row already required to have `language = 'Korean'`, so it does not exclude sets that also have a separate Japanese translation.

Gold label suspect: yes.

Question:

```text
Find and list the names of sets which doesn't have Japanese translation but have Korean translation.
```

Evidence:

```text
names of sets refers to name; doesn't have Japanese translation refers to language not like '%Japanese%'; have Korean translation refers to language = 'Korean'
```

Gold SQL:

```sql
SELECT name FROM sets WHERE code IN (SELECT setCode FROM set_translations WHERE language = 'Korean' AND NOT language LIKE '%Japanese%')
```

Predicted SQL:

```sql
SELECT DISTINCT T1.name FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setcode WHERE T2.language = 'Korean' AND NOT EXISTS(SELECT T3.id FROM set_translations AS T3 WHERE T3.setcode = T1.code AND T3.language LIKE '%Japanese%')
```

Result diff:

Gold 121 rows, predicted 0 rows. Within the previews: 5 rows only in gold, 0 only in predicted.

Gold (first 5 of 121 rows):

| name |
|---|
| Tenth Edition |
| Fourth Edition |
| Fifth Dawn |
| Fifth Edition |
| Classic Sixth Edition |

Predicted (first 0 of 0 rows):

| name |
|---|

## 533 / codebase_community / simple

Label: `date_handling` (classifier, gpt-6-luna): The gold query compares `DATE(LastAccessDate)` to the cutoff, while the prediction compares the raw `lastaccessdate` value. That difference in date handling produces a different count (5102 vs. 4890).

Question:

```text
How many users last accessed the website after 2014/9/1?
```

Evidence:

```text
last accessed after 2014/9/1 refers to LastAccessDate > '2014-09-01'
```

Gold SQL:

```sql
SELECT COUNT(Id) FROM users WHERE DATE(LastAccessDate) > '2014-09-01'
```

Predicted SQL:

```sql
SELECT COUNT(T1.id) FROM users AS T1 WHERE T1.lastaccessdate > '2014-09-01'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 4890 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 5102 |

## 639 / codebase_community / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The question asks for posts authored by Community, but the gold query counts rows from `postHistory` joined through `UserId`, rather than posts. The prediction uses `posts` and filters by its owner, which better matches the question and evidence.

Question:

```text
Based on posts posted by Community, calculate the percentage of posts that use the R language.
```

Evidence:

```text
DIVIDE(COUNT(PostId WHERE TagName = 'r')), (COUNT(PostId WHERE DisplayName = 'Community')) as percentage; R language refers to tagname = 'r'
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN T3.TagName = 'r' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.Id), 0) FROM users AS T1 INNER JOIN postHistory AS T2 ON T1.Id = T2.UserId INNER JOIN tags AS T3 ON T3.ExcerptPostId = T2.PostId WHERE T1.DisplayName = 'Community'
```

Predicted SQL:

```sql
SELECT CAST(COUNT(CASE WHEN T3.tagname = 'r' THEN T2.id END) AS REAL) * 100 / NULLIF(COUNT(T2.id), 0) FROM users AS T1 INNER JOIN posts AS T2 ON T1.id = T2.owneruserid INNER JOIN tags AS T3 ON T2.id = T3.excerptpostid WHERE T1.displayname = 'Community'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 0.19569471624266144 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 0.0 |

## 682 / codebase_community / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
Which is the most valuable post in 2010? Please give its id and the owner's display name.
```

Evidence:

```text
the most valuable post in 2015 refers to MAX(FavoriteCount) where year(CreationDate) = 2010;
```

Gold SQL:

```sql
SELECT T2.OwnerUserId, T1.DisplayName FROM users AS T1 INNER JOIN posts AS T2 ON T1.Id = T2.OwnerUserId WHERE TO_CHAR(CAST(T1.CreationDate AS TIMESTAMP), 'YYYY') = '2010' ORDER BY T2.FavoriteCount DESC NULLS LAST LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.id, T2.displayname FROM posts AS T1 INNER JOIN users AS T2 ON T1.owneruserid = T2.id WHERE EXTRACT(YEAR FROM T1.creaiondate) = 2010 ORDER BY T1.favoritecount DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| owneruserid | displayname |
|---|---|
| 890 | Fabian Fagerholm |

Predicted (first 1 of 1 rows):

| id | displayname |
|---|---|
| 1595 | Fabian Fagerholm |

## 710 / codebase_community / simple

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
In posts with 1 comment, how many of the comments have 0 score?
```

Evidence:

```text
in posts with 1 comment refers to CommentCount = 1;
```

Gold SQL:

```sql
SELECT COUNT(T1.id) FROM comments AS T1 INNER JOIN posts AS T2 ON T1.PostId = T2.Id WHERE T2.CommentCount = 1 AND T2.Score = 0
```

Predicted SQL:

```sql
SELECT COUNT(T1.id) FROM comments AS T1 INNER JOIN posts AS T2 ON T1.postid = T2.id WHERE T2.commentcount = 1 AND T1.score = 0
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 2888 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 10997 |

## 728 / superhero / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction returns eye color and count but omits the PopularityRank column produced by the gold query. Its ordering by count does not supply that rank output.

Question:

```text
Rank superheroes from Marvel Comics by their eye color popularity, starting with the most common color.
```

Evidence:

```text
the superheroes from Marvel Comics refers to publisher_name = 'Marvel Comics'; most common color refers to COUNT(superhero.id) DESC;
```

Gold SQL:

```sql
SELECT colour.colour AS EyeColor, COUNT(superhero.id) AS Count, RANK() OVER (ORDER BY COUNT(superhero.id) DESC NULLS LAST) AS PopularityRank FROM superhero INNER JOIN colour ON superhero.eye_colour_id = colour.id INNER JOIN publisher ON superhero.publisher_id = publisher.id WHERE publisher.publisher_name = 'Marvel Comics' GROUP BY colour.colour
```

Predicted SQL:

```sql
SELECT T3.colour, COUNT(T1.id) AS c1 FROM superhero AS T1 INNER JOIN publisher AS T2 ON T1.publisher_id = T2.id INNER JOIN colour AS T3 ON T1.eye_colour_id = T3.id WHERE T2.publisher_name = 'Marvel Comics' GROUP BY T3.colour ORDER BY c1 DESC NULLS LAST
```

Result diff:

Gold 19 rows, predicted 19 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 19 rows):

| eyecolor | count | popularityrank |
|---|---|---|
| Blue | 126 | 1 |
| Brown | 89 | 2 |
| No Colour | 47 | 3 |
| Green | 40 | 4 |
| Red | 31 | 5 |

Predicted (first 5 of 19 rows):

| colour | c1 |
|---|---|
| Blue | 126 |
| Brown | 89 |
| No Colour | 47 |
| Green | 40 |
| Red | 31 |

## 744 / superhero / challenging

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
Between DC and Marvel Comics, which publisher has published more superheroes? Find the difference in the number of superheroes they have published.
```

Evidence:

```text
DC refers to publisher_name = 'DC Comics'; Marvel Comics refers to publisher_name = 'Marvel Comics'; calculation = SUBTRACT(SUM(publisher_name = 'Marvel Comics'), SUM(publisher_name = 'DC Comics'))
```

Gold SQL:

```sql
SELECT SUM(CASE WHEN T2.publisher_name = 'Marvel Comics' THEN 1 ELSE 0 END) - SUM(CASE WHEN T2.publisher_name = 'DC Comics' THEN 1 ELSE 0 END) FROM superhero AS T1 INNER JOIN publisher AS T2 ON T1.publisher_id = T2.id
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT SUM(CASE WHEN T2.publisher_name = 'Marvel Comics' THEN 1 ELSE 0 END) AS c1, SUM(CASE WHEN T2.publisher_name = 'DC Comics' THEN 1 ELSE 0 END) AS c2 FROM superhero AS T1 INNER JOIN publisher AS T2 ON T1.publisher_id = T2.id WHERE T2.publisher_name IN ('Marvel Comics', 'DC Comics')) SELECT CASE WHEN T1.c1 > T1.c2 THEN 'Marvel Comics' WHEN T1.c2 > T1.c1 THEN 'DC Comics' ELSE 'Tie' END AS c1, T1.c1 - T1.c2 AS c2 FROM cte1 AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 163 |

Predicted (first 1 of 1 rows):

| c1 | c2 |
|---|---|
| Marvel Comics | 163 |

## 847 / formula_1 / simple

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
What is the surname of the driver with the best lap time in race number 19 in the second qualifying period?
```

Evidence:

```text
race number refers to raceId; second qualifying period refers to q2; best lap time refers to MIN(q2);
```

Gold SQL:

```sql
SELECT T2.surname FROM qualifying AS T1 INNER JOIN drivers AS T2 ON T2.driverId = T1.driverId WHERE T1.raceId = 19 ORDER BY T1.q2 ASC NULLS FIRST LIMIT 1
```

Predicted SQL:

```sql
SELECT T2.surname FROM qualifying AS T1 INNER JOIN drivers AS T2 ON T1.driverid = T2.driverid WHERE T1.raceid = 19 AND T1.q2 IS NOT NULL ORDER BY T1.q2 ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| surname |
|---|
| Fisichella |

Predicted (first 1 of 1 rows):

| surname |
|---|
| Räikkönen |

## 866 / formula_1 / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The join and filters match the gold query, but the prediction selects only `url`, omitting the gold query’s `forename` and `surname` columns.

Question:

```text
Who was the player that got the lap time of 0:01:27 in the race No. 161? Show his introduction website.
```

Evidence:

```text
player and driver are synonyms; the lap time of 0:0M:SS refers to lapTime.time LIKE 'M:SS%';race number refers to raceId; introduction website of the drivers refers to url;
```

Gold SQL:

```sql
SELECT DISTINCT T2.forename, T2.surname, T2.url FROM lapTimes AS T1 INNER JOIN drivers AS T2 ON T2.driverId = T1.driverId WHERE T1.raceId = 161 AND T1.time LIKE '1:27%'
```

Predicted SQL:

```sql
SELECT DISTINCT T1.url FROM drivers AS T1 INNER JOIN laptimes AS T2 ON T1.driverid = T2.driverid WHERE T2.time LIKE '1:27%' AND T2.raceid = 161
```

Result diff:

Gold 9 rows, predicted 9 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 9 rows):

| forename | surname | url |
|---|---|---|
| David | Coulthard | http://en.wikipedia.org/wiki/David_Coul… |
| Heinz-Harald | Frentzen | http://en.wikipedia.org/wiki/Heinz-Hara… |
| Jarno | Trulli | http://en.wikipedia.org/wiki/Jarno_Trul… |
| Jenson | Button | http://en.wikipedia.org/wiki/Jenson_But… |
| Michael | Schumacher | http://en.wikipedia.org/wiki/Michael_Sc… |

Predicted (first 5 of 9 rows):

| url |
|---|
| http://en.wikipedia.org/wiki/David_Coul… |
| http://en.wikipedia.org/wiki/Heinz-Hara… |
| http://en.wikipedia.org/wiki/Jarno_Trul… |
| http://en.wikipedia.org/wiki/Jenson_But… |
| http://en.wikipedia.org/wiki/Michael_Sc… |

## 928 / formula_1 / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): Both queries use the same tables, joins, and filters, but the gold query returns forename and surname in addition to driverRef. The prediction returns only driverRef.

Gold label suspect: yes.

Question:

```text
Which driver ranked the first in the Canadian Grand Prix in 2007? Please give his reference name.
```

Evidence:

```text
reference name refers to driverRef; Canadian Grand Prix refers to races.name = 'Canadian Grand Prix';
```

Gold SQL:

```sql
SELECT T3.forename, T3.surname, T3.driverRef FROM races AS T1 INNER JOIN results AS T2 ON T2.raceId = T1.raceId INNER JOIN drivers AS T3 ON T3.driverId = T2.driverId WHERE T1.name = 'Canadian Grand Prix' AND T2.rank = 1 AND T1.year = 2007
```

Predicted SQL:

```sql
SELECT T1.driverref FROM drivers AS T1 INNER JOIN results AS T2 ON T1.driverid = T2.driverid INNER JOIN races AS T3 ON T2.raceid = T3.raceid WHERE T3.name = 'Canadian Grand Prix' AND T3.year = 2007 AND T2.rank = 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| forename | surname | driverref |
|---|---|---|
| Fernando | Alonso | alonso |

Predicted (first 1 of 1 rows):

| driverref |
|---|
| alonso |

## 944 / formula_1 / challenging

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The prediction uses `results.milliseconds` and filters the winner with `position = 1`, while the gold query derives times from `results.time` and identifies the winner by `positionOrder = 1`. The differing position column also leaves the prediction with no rows.

Gold label suspect: yes.

Question:

```text
How much faster in percentage is the champion than the driver who finished the race last in the 2008 Australian Grand Prix?
```

Evidence:

```text
how much faster in percentage = divide(subtract(incremental time, champion time), last_driver time) * 100; last driver finished time = incremental time + champion time; only champion's finished time is represented by 'HH:MM:SS.mmm'; finished the game refers to time is not null
```

Gold SQL:

```sql
WITH time_in_seconds AS (SELECT T1.positionOrder, CASE WHEN T1.positionOrder = 1 THEN (CAST(SUBSTR(T1.time, 1, 1) AS REAL) * 3600) + (CAST(SUBSTR(T1.time, 3, 2) AS REAL) * 60) + CAST(SUBSTR(T1.time, 6) AS REAL) ELSE CAST(SUBSTR(T1.time, 2) AS REAL) END AS time_seconds FROM results AS T1 INNER JOIN races AS T2 ON T1.raceId = T2.raceId WHERE T2.name = 'Australian Grand Prix' AND NOT T1.time IS NULL AND T2.year = 2008), champion_time AS (SELECT time_seconds FROM time_in_seconds WHERE positionOrder = 1), last_driver_incremental AS (SELECT time_seconds FROM time_in_seconds WHERE positionOrder = (SELECT MAX(positionOrder) FROM time_in_seconds)) SELECT (CAST((SELECT time_seconds FROM last_driver_incremental) AS REAL) * 100) / NULLIF((SELECT time_seconds + (SELECT time_seconds FROM last_driver_incremental) FROM champion_time), 0)
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.milliseconds FROM results AS T1 INNER JOIN races AS T2 ON T1.raceid = T2.raceid WHERE T2.year = 2008 AND T2.name = 'Australian Grand Prix' AND T1.time IS NOT NULL ORDER BY T1.positionorder DESC NULLS LAST LIMIT 1) SELECT CAST(T3.milliseconds - T1.milliseconds AS REAL) * 100 / NULLIF(T3.milliseconds, 0) FROM results AS T1 INNER JOIN races AS T2 ON T1.raceid = T2.raceid CROSS JOIN cte1 AS T3 WHERE T2.year = 2008 AND T2.name = 'Australian Grand Prix' AND T1.position = 1
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| None |

Predicted (first 0 of 0 rows):

| ?column? |
|---|

## 950 / formula_1 / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query gets points and race membership from `constructorStandings`, while the prediction uses `constructorresults`. That changes which constructors qualify, producing 11 rows instead of 6.

Question:

```text
Please list the constructor names with 0 points at race 291.
```

Evidence:

```text
race at 291 refers to raceID = 291;
```

Gold SQL:

```sql
SELECT T2.name FROM constructorStandings AS T1 INNER JOIN constructors AS T2 ON T1.constructorId = T2.constructorId WHERE T1.points = 0 AND T1.raceId = 291
```

Predicted SQL:

```sql
SELECT T1.name FROM constructors AS T1 INNER JOIN constructorresults AS T2 ON T1.constructorid = T2.constructorid WHERE T2.points = 0 AND T2.raceid = 291
```

Result diff:

Gold 6 rows, predicted 11 rows. Within the previews: 3 rows only in gold, 3 only in predicted.

Gold (first 5 of 6 rows):

| name |
|---|
| Ligier |
| Jordan |
| Larrousse |
| Brabham |
| Dallara |

Predicted (first 5 of 11 rows):

| name |
|---|
| Minardi |
| Dallara |
| Larrousse |
| Team Lotus |
| Fondmetal |

## 955 / formula_1 / challenging

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query converts the champion’s `time` value from `HH:MM:SS.mmm` to seconds, while the prediction averages `milliseconds` divided by 1,000. Those columns yield different averages, as shown in the result previews.

Question:

```text
What is the average time in seconds of champion for each year, before year 1975?
```

Evidence:

```text
only champion's finished time is represented by 'HH:MM:SS.mmm'; finished the game refers to time is not null; before year 1975 refers to year < 1975;
```

Gold SQL:

```sql
WITH time_in_seconds AS (SELECT T2.year, T2.raceId, T1.positionOrder, CASE WHEN T1.positionOrder = 1 THEN (CASE WHEN SPLIT_PART(T1.time, ':', 1) <> '' AND SPLIT_PART(T1.time, ':', 2) <> '' AND SPLIT_PART(SPLIT_PART(T1.time, ':', 3), '.', 1) <> '' THEN (CAST(SPLIT_PART(T1.time, ':', 1) AS REAL) * 3600) + (CAST(SPLIT_PART(T1.time, ':', 2) AS REAL) * 60) + CAST(SPLIT_PART(SPLIT_PART(T1.time, ':', 3), '.', 1) AS REAL) + CAST(SPLIT_PART(SPLIT_PART(T1.time, ':', 3), '.', 2) AS REAL)/1000   ELSE 0 END) ELSE (CASE WHEN SUBSTRING(T1.time FROM 2) <> '' THEN CAST(SUBSTRING(T1.time FROM 2) AS REAL) ELSE 0 END) END AS time_seconds FROM results AS T1 INNER JOIN races AS T2 ON T1.raceId = T2.raceId WHERE T1.time IS NOT NULL AND T1.time != ''), champion_time AS (SELECT year, raceId, time_seconds FROM time_in_seconds WHERE positionOrder = 1)  SELECT year, AVG(time_seconds) FROM champion_time WHERE year < 1975 GROUP BY year HAVING AVG(time_seconds) IS NOT NULL
```

Predicted SQL:

```sql
SELECT T2.year, AVG(T1.milliseconds) / 1000.0 AS c1 FROM results AS T1 INNER JOIN races AS T2 ON T1.raceid = T2.raceid WHERE T2.year < 1975 AND T1.position = 1 AND T1.time IS NOT NULL GROUP BY T2.year
```

Result diff:

Gold 25 rows, predicted 25 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 25 rows):

| year | avg |
|---|---|
| 1950 | 9712.01842857143 |
| 1951 | 10870.343222222222 |
| 1952 | 11061.26325 |
| 1953 | 10828.015666666666 |
| 1954 | 11212.563444444446 |

Predicted (first 5 of 25 rows):

| year | c1 |
|---|---|
| 1950 | 9712.595714285715 |
| 1951 | 10870.532222222222 |
| 1952 | 11061.585 |
| 1953 | 10828.476666666667 |
| 1954 | 11213.074444444444 |

## 967 / formula_1 / simple

Label: `gold_label_suspect` (classifier, gpt-6-luna): The question asks for the state code numbers of the three youngest drivers as well as the Dutch-driver count. The gold query returns only the count, while the prediction also returns the drivers’ codes.

Question:

```text
State code numbers of top 3 yougest drivers. How many Netherlandic drivers among them?
```

Evidence:

```text
youngest driver refers to Max (year(dob)); Netherlandic and Dutch refer to the same country
```

Gold SQL:

```sql
SELECT COUNT(*) FROM (SELECT nationality FROM drivers ORDER BY dob DESC LIMIT 3) AS T3 WHERE nationality = 'Dutch'
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.code, T1.nationality FROM drivers AS T1 WHERE T1.dob IS NOT NULL ORDER BY EXTRACT(YEAR FROM T1.dob) DESC NULLS LAST LIMIT 3) SELECT T1.code, T2.c1 FROM cte1 AS T1 CROSS JOIN (SELECT COUNT(*) AS c1 FROM cte1 AS T3 WHERE T3.nationality = 'Dutch') AS T2
```

Result diff:

Gold 1 rows, predicted 3 rows. Within the previews: 1 rows only in gold, 3 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 1 |

Predicted (first 3 of 3 rows):

| code | c1 |
|---|---|
| STR | 1 |
| VER | 1 |
| OCO | 1 |

## 1014 / formula_1 / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The prediction returns the fastest lap time for each Italian circuit, matching the plural request for lap records across circuits. The gold query instead selects only the single minimum time across Italy and limits the result to one row.

Question:

```text
Please list the lap records for the circuits in Italy.
```

Evidence:

```text
lap record means the fastest time recorded which refers to time
```

Gold SQL:

```sql
WITH fastest_lap_times AS (SELECT T1.raceId, T1.FastestLapTime, (CAST(SPLIT_PART(T1.FastestLapTime, ':', 1) AS REAL) * 60) + (CAST(SPLIT_PART(SPLIT_PART(T1.FastestLapTime, ':', 2), '.', 1) AS REAL)) + (CAST(SPLIT_PART(T1.FastestLapTime, '.', 2) AS REAL) / 1000) AS time_in_seconds FROM results AS T1 WHERE T1.FastestLapTime IS NOT NULL) SELECT T1.FastestLapTime AS lap_record FROM results AS T1 INNER JOIN races AS T2 ON T1.raceId = T2.raceId INNER JOIN circuits AS T3 ON T2.circuitId = T3.circuitId INNER JOIN (SELECT MIN(fastest_lap_times.time_in_seconds) AS min_time_in_seconds FROM fastest_lap_times INNER JOIN races AS T2 ON fastest_lap_times.raceId = T2.raceId INNER JOIN circuits AS T3 ON T2.circuitId = T3.circuitId WHERE T3.country = 'Italy') AS T4 ON (CAST(SPLIT_PART(T1.FastestLapTime, ':', 1) AS REAL) * 60) + (CAST(SPLIT_PART(SPLIT_PART(T1.FastestLapTime, ':', 2), '.', 1) AS REAL)) + (CAST(SPLIT_PART(T1.FastestLapTime, '.', 2) AS REAL) / 1000) = T4.min_time_in_seconds LIMIT 1
```

Predicted SQL:

```sql
SELECT MIN(T3.time) AS c1 FROM circuits AS T1 INNER JOIN races AS T2 ON T1.circuitid = T2.circuitid INNER JOIN laptimes AS T3 ON T2.raceid = T3.raceid WHERE T1.country = 'Italy' AND T3.time IS NOT NULL GROUP BY T1.circuitid
```

Result diff:

Gold 1 rows, predicted 2 rows. Within the previews: 1 rows only in gold, 2 only in predicted.

Gold (first 1 of 1 rows):

| lap_record |
|---|
| 1:20.411 |

Predicted (first 2 of 2 rows):

| c1 |
|---|
| 13:29.130 |
| 15:14.219 |

## 1028 / european_football_2 / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The queries use equivalent joins, filters, grouping keys, and descending win counts; `NULLS LAST` cannot affect the non-NULL `COUNT(*)` values. Since they return different teams without a tie-breaker, the result difference is consistent with tied leaders and an underspecified gold ordering, rather than a substantive prediction error.

Gold label suspect: yes.

Question:

```text
In Scotland Premier League, which away team won the most during the 2010 season?
```

Evidence:

```text
Final result should return the Team.team_long_name; Scotland Premier League refers to League.name = 'Scotland Premier League'; away team refers to away_team_api_id; away team that won the most refers to MAX(SUBTRACT(away_team_goal, home_team_goal) > 0); 2010 season refers to season = '2009/2010'; won the most refers to MAX(COUNT(*));
```

Gold SQL:

```sql
SELECT teamInfo.team_long_name FROM League AS leagueData INNER JOIN Match AS matchData ON leagueData.id = matchData.league_id INNER JOIN Team AS teamInfo ON matchData.away_team_api_id = teamInfo.team_api_id WHERE leagueData.name = 'Scotland Premier League' AND matchData.season = '2009/2010' AND matchData.away_team_goal - matchData.home_team_goal > 0 GROUP BY teamInfo.team_long_name, matchData.away_team_api_id ORDER BY COUNT(*) DESC LIMIT 1
```

Predicted SQL:

```sql
SELECT T3.team_long_name FROM match AS T1 INNER JOIN league AS T2 ON T1.league_id = T2.id INNER JOIN team AS T3 ON T1.away_team_api_id = T3.team_api_id WHERE T2.name = 'Scotland Premier League' AND T1.season = '2009/2010' AND T1.away_team_goal > T1.home_team_goal GROUP BY T3.team_api_id, T3.team_long_name ORDER BY COUNT(*) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| team_long_name |
|---|
| Celtic |

Predicted (first 1 of 1 rows):

| team_long_name |
|---|
| Rangers |

## 1031 / european_football_2 / challenging

Label: `date_handling` (classifier, gpt-6-luna): The gold query adds 1 when the age has any remaining months or days, while the prediction returns only the year component of AGE, producing 35 instead of 36.

Question:

```text
At present, calculate for the player's age who have a sprint speed of no less than 97 between 2013 to 2015.
```

Evidence:

```text
players age at present = SUBTRACT((DATETIME(), birthday)); sprint speed of no less than 97 refers to sprint_speed > = 97; between 2013 to 2015 refers to YEAR(date) > = '2013' AND YEAR(date) < = '2015'; 
```

Gold SQL:

```sql
SELECT DISTINCT EXTRACT(YEAR FROM AGE(NOW(), t2.birthday::timestamp)) + (CASE WHEN EXTRACT(MONTH FROM AGE(NOW(), t2.birthday::timestamp)) > 0 OR EXTRACT(DAY FROM AGE(NOW(), t2.birthday::timestamp)) > 0 THEN 1 ELSE 0 END) AS age FROM Player_Attributes AS t1 INNER JOIN Player AS t2 ON t1.player_api_id = t2.player_api_id WHERE EXTRACT(YEAR FROM t1.date::date) BETWEEN 2013 AND 2015 AND t1.sprint_speed >= 97
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT DISTINCT T1.player_api_id, T1.birthday FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id WHERE T2.sprint_speed >= 97 AND EXTRACT(YEAR FROM CAST(T2.date AS TIMESTAMP)) >= 2013 AND EXTRACT(YEAR FROM CAST(T2.date AS TIMESTAMP)) <= 2015) SELECT EXTRACT(YEAR FROM AGE(CURRENT_TIMESTAMP, CAST(T1.birthday AS TIMESTAMP))) AS c1 FROM cte1 AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| age |
|---|
| 36 |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| 35 |

## 1032 / european_football_2 / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): Both queries count matches per league and select a league with the maximum count; each preview shows 3040 matches. The different league names indicate a tie, and neither query specifies a tie-breaker, so the gold result’s particular league is arbitrary.

Gold label suspect: yes.

Question:

```text
Give the name of the league with the highest matches of all time and how many matches were played in the said league.
```

Evidence:

```text
 league with highest matches of all time refers to MAX(COUNT(league_id));
```

Gold SQL:

```sql
SELECT t2.name, t1.max_count FROM League AS t2 JOIN (SELECT league_id, MAX(cnt) AS max_count FROM (SELECT league_id, COUNT(id) AS cnt FROM Match GROUP BY league_id) AS subquery GROUP BY league_id ORDER BY MAX(cnt) DESC LIMIT 1) AS t1 ON t1.league_id = t2.id
```

Predicted SQL:

```sql
SELECT T1.name, COUNT(T2.league_id) AS c1 FROM league AS T1 INNER JOIN match AS T2 ON T1.id = T2.league_id GROUP BY T1.id, T1.name ORDER BY c1 DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| name | max_count |
|---|---|
| England Premier League | 3040 |

Predicted (first 1 of 1 rows):

| name | c1 |
|---|---|
| France Ligue 1 | 3040 |

## 1107 / european_football_2 / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
When was the first time did Kevin Constant have his highest crossing score? Give the date.
```

Evidence:

```text
Kevin Constant refers to player_name = 'Kevin Constant'; highest crossing score refers to MAX(crossing)
```

Gold SQL:

```sql
SELECT "date" FROM (SELECT t2.crossing, t2."date" FROM Player AS t1 INNER JOIN Player_Attributes AS t2 ON t1.player_fifa_api_id = t2.player_fifa_api_id WHERE t1.player_name = 'Kevin Constant' ORDER BY t2.crossing DESC) AS subquery ORDER BY "date" DESC LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.date FROM player_attributes AS T1 INNER JOIN player AS T2 ON T1.player_api_id = T2.player_api_id WHERE T2.player_name = 'Kevin Constant' AND T1.crossing = (SELECT MAX(T3.crossing) FROM player_attributes AS T3 INNER JOIN player AS T4 ON T3.player_api_id = T4.player_api_id WHERE T4.player_name = 'Kevin Constant') AND T1.date IS NOT NULL ORDER BY T1.date ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| date |
|---|
| 2016-04-21 00:00:00 |

Predicted (first 1 of 1 rows):

| date |
|---|
| 2013-02-15 00:00:00 |

## 1144 / european_football_2 / simple

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The gold query returns `id`, `finishing`, and `curve`, while the prediction returns only `finishing` and `curve`.

Gold label suspect: yes.

Question:

```text
Please state the finishing rate and curve score of the player who has the heaviest weight.
```

Evidence:

```text
finishing rate refer to finishing; curve score refer to curve; heaviest weight refers to MAX(weight)
```

Gold SQL:

```sql
SELECT id, finishing, curve FROM Player_Attributes WHERE player_api_id = (SELECT player_api_id FROM Player ORDER BY weight DESC NULLS LAST LIMIT 1) LIMIT 1
```

Predicted SQL:

```sql
SELECT T2.finishing, T2.curve FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id ORDER BY T1.weight DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| id | finishing | curve |
|---|---|---|
| 98022 | 13 | 13 |

Predicted (first 1 of 1 rows):

| finishing | curve |
|---|---|
| 13 | 13 |

## 1168 / thrombosis_prediction / challenging

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The predicted query returns only the date and age, while the gold query also returns `T2.Birthday`. The table join, SJS filter, and oldest-patient ordering otherwise match.

Question:

```text
The oldest SJS patient's medical laboratory work was completed on what date, and what age was the patient when they initially arrived at the hospital?
```

Evidence:

```text
The larger the birthday value, the younger the person is, and vice versa; 'SJS' refers to diagnosis; (SUBTRACT(year(`First Date`)), year(Birthday)); age of the patients when they initially arrived at the hospital refers to year(Birthday)
```

Gold SQL:

```sql
SELECT T1.Date, EXTRACT(YEAR FROM T2."First Date") - EXTRACT(YEAR FROM T2.Birthday) AS Age, T2.Birthday FROM Laboratory AS T1 INNER JOIN Patient AS T2 ON T1.ID = T2.ID WHERE T2.Diagnosis = 'SJS' AND T2.Birthday IS NOT NULL ORDER BY T2.Birthday ASC LIMIT 1
```

Predicted SQL:

```sql
SELECT T2.date, EXTRACT(YEAR FROM T1."First Date") - EXTRACT(YEAR FROM T1.birthday) FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T1.diagnosis = 'SJS' AND T1.birthday IS NOT NULL ORDER BY T1.birthday ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| date | age | birthday |
|---|---|---|
| 1981-07-31 | 69 | 1917-04-18 |

Predicted (first 1 of 1 rows):

| date | ?column? |
|---|---|
| 1981-07-31 | 69 |

## 1171 / thrombosis_prediction / challenging

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query checks age at the examination by subtracting the birth year from the examination year. The prediction instead checks whether the birth year itself is less than 18, so its underage condition is incorrect.

Question:

```text
How many underage patients were examined during the course of the three-year period from 1990 to 1993?
```

Evidence:

```text
underage patients refers to year(Birthday) < 18; three-year period from 1990 to 1993 refers to year(`Examination Date`) between '1990' and '1993'
```

Gold SQL:

```sql
SELECT COUNT(T1.ID) FROM Patient AS T1 INNER JOIN Examination AS T2 ON T1.ID = T2.ID WHERE EXTRACT(YEAR FROM T2."Examination Date") BETWEEN 1990 AND 1993 AND EXTRACT(YEAR FROM T2."Examination Date") - EXTRACT(YEAR FROM T1.Birthday) < 18
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.id) FROM patient AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id WHERE EXTRACT(YEAR FROM T1.birthday) < 18 AND EXTRACT(YEAR FROM T2."Examination Date") BETWEEN 1990 AND 1993
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 1 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 0 |

## 1175 / thrombosis_prediction / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The prediction selects `T2.diagnosis` from `examination`, while the gold query selects `T1.Diagnosis` from `Patient`. It also adds an `examination` join, but the diagnosis source is the first clear mismatch.

Question:

```text
How old was the patient who had the highest hemoglobin count at the time of the examination, and what is the doctor's diagnosis?
```

Evidence:

```text
How old the patient refers to SUBTRACT(year(`Examination Date`), year(Birthday)); the highest hemoglobin count refers to MAX(HGB); HGB is not NULL;
```

Gold SQL:

```sql
SELECT EXTRACT(YEAR FROM T2.Date) - EXTRACT(YEAR FROM T1.Birthday) AS age_difference, T1.Diagnosis FROM Patient AS T1 INNER JOIN Laboratory AS T2 ON T1.ID = T2.ID WHERE T2.HGB IS NOT NULL ORDER BY T2.HGB DESC LIMIT 1
```

Predicted SQL:

```sql
SELECT EXTRACT(YEAR FROM T2."Examination Date") - EXTRACT(YEAR FROM T1.birthday), T2.diagnosis FROM patient AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id INNER JOIN laboratory AS T3 ON T1.id = T3.id WHERE T3.hgb IS NOT NULL ORDER BY T3.hgb DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| age_difference | diagnosis |
|---|---|
| 28 | SLE |

Predicted (first 1 of 1 rows):

| ?column? | diagnosis |
|---|---|
| 23 | SjS |

## 1179 / thrombosis_prediction / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
For the patient who was diagnosed with SLE on 1994/2/19, what was his/her anti-Cardiolipin antibody concentration status on 1993/11/12?
```

Evidence:

```text
diagnosed with SLE refers to Diagnosis = 'SLE'; 1994/2/19 refers to Description = '1994-02-19'; anti-Cardiolipin refers to aCL IgM; 1993/11/12 refers to Examination Date = '1993/11/12'
```

Gold SQL:

```sql
SELECT "aCL IgA", "aCL IgG", "aCL IgM" FROM Examination WHERE ID IN (SELECT ID FROM Patient WHERE Diagnosis = 'SLE' AND Description = '1994-02-19') AND "Examination Date" = '1993-11-12'
```

Predicted SQL:

```sql
SELECT T2."aCL IgM" FROM patient AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id WHERE T1.diagnosis = 'SLE' AND T1.description = '1994-02-19' AND T2."Examination Date" = '1993-11-12'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| aCL IgA | aCL IgG | aCL IgM |
|---|---|---|
| 3 | 5.1 | 4.1 |

Predicted (first 1 of 1 rows):

| aCL IgM |
|---|
| 4.1 |

## 1187 / thrombosis_prediction / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The prediction adds a `c1` count column alongside each ID, while the gold query returns only `ID`. The date and lab-value filters otherwise match.

Question:

```text
How many patients who were examined between 1987/7/6 and 1996/1/31 had a GPT level greater than 30 and an ALB level less than 4? List them by their ID.
```

Evidence:

```text
examined between 1987/7/6 and 1996/1/31 refers to Date BETWEEN '1987-07-06' AND '1996-01-31'; GPT level greater than 30 refers to GPT > 30; ALB level less than 4 ALB < 4
```

Gold SQL:

```sql
SELECT DISTINCT ID FROM Laboratory WHERE Date BETWEEN '1987-07-06' AND '1996-01-31' AND GPT > 30 AND ALB < 4
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT DISTINCT T1.id FROM laboratory AS T1 WHERE T1.date BETWEEN '1987-07-06' AND '1996-01-31' AND T1.gpt > 30 AND T1.alb < 4) SELECT T2.c1, T1.id FROM cte1 AS T1 CROSS JOIN (SELECT COUNT(*) AS c1 FROM cte1 AS T3) AS T2 ORDER BY T1.id ASC NULLS FIRST
```

Result diff:

Gold 63 rows, predicted 63 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 63 rows):

| id |
|---|
| 3299630 |
| 5397059 |
| 5115307 |
| 5302954 |
| 5296268 |

Predicted (first 5 of 63 rows):

| c1 | id |
|---|---|
| 63 | 27654 |
| 63 | 71417 |
| 63 | 912147 |
| 63 | 944797 |
| 63 | 1078741 |

## 1189 / thrombosis_prediction / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The predicted subquery computes 40% of the overall average (`(AVG + AVG) * 0.2`), while the gold compares against 120% of the average among patients matching the thrombosis and ANA filters. The predicted query also uses `COUNT(DISTINCT id)` instead of `COUNT(*)`, but the threshold logic is the first difference to fix.

Question:

```text
What number of patients with a degree of thrombosis level 2 and ANA pattern of only S, have a level of anti-Cardiolip in antibody (IgM) 20% higher than average?
```

Evidence:

```text
thrombosis level 2 refers to Thrombosis = 2; ANA pattern of only S refers to ANA = 'S'; average anti-Cardiolip in antibody (IgM) refers to AVG(`aCL IgM`); calculation = MULTIPLY(AVG + AVG, 0.2)
```

Gold SQL:

```sql
SELECT COUNT(*) FROM Examination WHERE Thrombosis = 2 AND "ANA Pattern" = 'S' AND "aCL IgM" > (SELECT AVG("aCL IgM") * 1.2 FROM Examination WHERE Thrombosis = 2 AND "ANA Pattern" = 'S')
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.id) FROM examination AS T1 WHERE T1.thrombosis = 2 AND T1."ANA Pattern" = 'S' AND T1."aCL IgM" > (SELECT (AVG(T2."aCL IgM") + AVG(T2."aCL IgM")) * 0.2 FROM examination AS T2)
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 1 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 2 |

## 1251 / thrombosis_prediction / simple

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
How many patients with an Ig G higher than normal?
```

Evidence:

```text
Ig G higher than normal refers to IGG >= 2000; Should consider DISTINCT in the final result;
```

Gold SQL:

```sql
SELECT COUNT(DISTINCT T1.ID) FROM Patient AS T1 INNER JOIN Laboratory AS T2 ON T1.ID = T2.ID INNER JOIN Examination AS T3 ON T3.ID = T2.ID WHERE T2.IGG >= 2000
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.id) FROM laboratory AS T1 WHERE T1.igg >= 2000
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 9 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 136 |

## 1265 / thrombosis_prediction / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
How many patients have a normal level of anti-ribonuclear protein and have been admitted to the hospital?
```

Evidence:

```text
normal level of anti-ribonuclear protein refers to RNP = '-', '+-'; And'-' means 'negative'; '+-' refers to '0'; admitted to the hospital refers to Admission = '+'; Should consider DISTINCT in the final result;
```

Gold SQL:

```sql
SELECT COUNT(DISTINCT T1.ID) FROM Patient AS T1 INNER JOIN Laboratory AS T2 ON T1.ID = T2.ID WHERE T2.RNP = 'negative' OR T2.RNP = '0' AND T1.Admission = '+'
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.id) FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T2.rnp IN ('negative', '0') AND T1.admission = '+'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 47 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 35 |

## 1404 / student_club / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
Identify the type of expenses and their total value approved for 'October Meeting' event.
```

Evidence:

```text
total value refers to SUM(cost); 'October Meeting' is an event name;
```

Gold SQL:

```sql
SELECT T1.type, SUM(T3.cost) FROM event AS T1 INNER JOIN budget AS T2 ON T1.event_id = T2.link_to_event INNER JOIN expense AS T3 ON T2.budget_id = T3.link_to_budget WHERE T1.event_name = 'October Meeting' GROUP BY T1.type
```

Predicted SQL:

```sql
SELECT T2.category, SUM(T1.cost) FROM expense AS T1 INNER JOIN budget AS T2 ON T1.link_to_budget = T2.budget_id INNER JOIN event AS T3 ON T2.link_to_event = T3.event_id WHERE T3.event_name = 'October Meeting' AND T1.approved = 'true' GROUP BY T2.category
```

Result diff:

Gold 1 rows, predicted 2 rows. Within the previews: 1 rows only in gold, 2 only in predicted.

Gold (first 1 of 1 rows):

| type | sum |
|---|---|
| Meeting | 175.39 |

Predicted (first 2 of 2 rows):

| category | sum |
|---|---|
| Advertisement | 54.25 |
| Food | 121.14 |

## 1481 / debit_card_specializing / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The question and evidence call for finding the lowest-consumption customer within each segment, but the gold query filters on the global minimum `yearmonth.Consumption` and divides each segment’s sum by the count of all filtered customers. The prediction instead finds each segment’s minimum annual customer total, so the gold query does not implement the stated comparison.

Question:

```text
What is the difference in the annual average consumption of the customers with the least amount of consumption paid in CZK for 2013 between SME and LAM, LAM and KAM, and KAM and SME?
```

Evidence:

```text
annual average consumption of customer with the lowest consumption in each segment = total consumption per year / the number of customer with lowest consumption in each segment; Difference in annual average = SME's annual average - LAM's annual average; Difference in annual average = LAM's annual average - KAM's annual average; Year 2013 can be presented as Between 201301 And 201312; The first 4 strings of the Date values in the yearmonth table can represent year.
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.Segment = 'SME' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0) - CAST(SUM(CASE WHEN T1.Segment = 'LAM' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0), CAST(SUM(CASE WHEN T1.Segment = 'LAM' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0) - CAST(SUM(CASE WHEN T1.Segment = 'KAM' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0), CAST(SUM(CASE WHEN T1.Segment = 'KAM' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0) - CAST(SUM(CASE WHEN T1.Segment = 'SME' THEN T2.Consumption ELSE 0 END) AS REAL) / NULLIF(COUNT(T1.CustomerID), 0) FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.CustomerID = T2.CustomerID WHERE T1.Currency = 'CZK' AND T2.Consumption = (SELECT MIN(Consumption) FROM yearmonth) AND T2.Date::text BETWEEN '201301' AND '201312'
```

Predicted SQL:

```sql
WITH cte1 AS (SELECT T1.segment, T1.customerid, SUM(T2.consumption) AS c1 FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.customerid = T2.customerid WHERE T1.currency = 'CZK' AND T2.date BETWEEN '201301' AND '201312' AND T2.consumption IS NOT NULL GROUP BY T1.segment, T1.customerid), cte2 AS (SELECT MIN(CASE WHEN T1.segment = 'SME' THEN T1.c1 END) AS c1, MIN(CASE WHEN T1.segment = 'LAM' THEN T1.c1 END) AS c2, MIN(CASE WHEN T1.segment = 'KAM' THEN T1.c1 END) AS c3 FROM cte1 AS T1) SELECT T1.c1 - T1.c2, T1.c2 - T1.c3, T1.c3 - T1.c1 FROM cte2 AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? | ?column? | ?column? |
|---|---|---|
| 0.0 | 582092.875 | -582092.875 |

Predicted (first 1 of 1 rows):

| ?column? | ?column? | ?column? |
|---|---|---|
| -14009.34 | 6046.62 | 7962.7197 |

## 1524 / debit_card_specializing / simple

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction compares `T1.price` to numeric `548.4`, while the gold query compares it to the text literal `'548.4'`. This difference yields zero rows in the prediction instead of the matching customer.

Question:

```text
What's the nationality of the customer who spent 548.4 in 2012/8/24?
```

Evidence:

```text
'2012/8/24' can be represented by '2012-08-24'; spent 548.4 refers to price = '548.4' 
```

Gold SQL:

```sql
SELECT T2.Country FROM transactions_1k AS T1 INNER JOIN gasstations AS T2 ON T1.GasStationID = T2.GasStationID WHERE T1.Date = '2012-08-24' AND T1.Price = '548.4'
```

Predicted SQL:

```sql
SELECT T2.country FROM transactions_1k AS T1 INNER JOIN gasstations AS T2 ON T1.gasstationid = T2.gasstationid WHERE T1.price = 548.4 AND T1.date = '2012-08-24'
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| country |
|---|
| CZE |

Predicted (first 0 of 0 rows):

| country |
|---|
