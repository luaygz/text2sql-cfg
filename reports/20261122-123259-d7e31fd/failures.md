# Failures: best on bird_minidev_pg / test

58 of 149 questions failed. Evidence off, git `d7e31fd100100e9c7d3225635a6556854af90ae9`, complete: 149 questions.

## 24 / california_schools / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the condition requiring test takers with scores of at least 1500 (`NumGE1500 > 0`), so it returns schools that do not meet that requirement. It also selects an extra column, but the missing filter is the first substantive difference.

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
SELECT T1."School Name", T2.numge1500 FROM frpm AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T1."Percent (%) Eligible Free (K-12)" > 0.1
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

## 46 / california_schools / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query ranks schools using `frpm."Enrollment (K-12)"`, while the prediction ranks them using `satscores.enroll12`. It also filters on `soctype` instead of the evidenced `DOC` column.

Question:

```text
Which state special schools have the highest number of enrollees from grades 1 through 12?
```

Evidence:

```text
State Special Schools refers to DOC = 31; Grades 1 through 12 means K-12
```

Gold SQL:

```sql
SELECT T2.School FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode WHERE T2.DOC = '31' ORDER BY T1."Enrollment (K-12)" DESC LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.school FROM schools AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T1.soctype = 'State Special Schools' ORDER BY T2.enroll12 DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| school |
|---|
| California School for the Deaf-Fremont |

Predicted (first 1 of 1 rows):

| school |
|---|
| California School for the Deaf-Riverside |

## 77 / california_schools / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query computes the percentage as FRPM Count divided by Enrollment and multiplied by 100. The prediction selects a stored `Percent (%) Eligible FRPM (Ages 5-17)` value, which is a fraction rather than the requested percentage (the results differ by a factor of 100).

Question:

```text
Which schools served a grade span of Kindergarten to 9th grade in the county of Los Angeles and what is its Percent (%) Eligible FRPM (Ages 5-17)?
```

Evidence:

```text
Percent (%) Eligible FRPM (Ages 5-17) can be acquired by `FRPM Count (Ages 5-17)` / `Enrollment (Ages 5-17)` * 100
```

Gold SQL:

```sql
SELECT T2.School, T1."FRPM Count (Ages 5-17)" * 100 / NULLIF(T1."Enrollment (Ages 5-17)", 0) FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.CDSCode = T2.CDSCode WHERE T2.County = 'Los Angeles' AND T2.GSserved = 'K-9'
```

Predicted SQL:

```sql
SELECT T1.school, T2."Percent (%) Eligible FRPM (Ages 5-17)" FROM schools AS T1 INNER JOIN frpm AS T2 ON T1.cdscode = T2.cdscode WHERE T1.gsserved = 'K-9' AND T1.county = 'Los Angeles'
```

Result diff:

Gold 2 rows, predicted 2 rows. Within the previews: 2 rows only in gold, 2 only in predicted.

Gold (first 2 of 2 rows):

| school | ?column? |
|---|---|
| White Oak Elementary | 3.755868544600939 |
| The Accelerated | 97.63888888888889 |

Predicted (first 2 of 2 rows):

| school | Percent (%) Eligible FRPM (Ages 5-17) |
|---|---|
| White Oak Elementary | 0.037558686 |
| The Accelerated | 0.9763889 |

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
SELECT CAST(SUM(CASE WHEN T1.gender = 'M' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(*), 0) FROM client AS T1 INNER JOIN (SELECT T2.district_id FROM district AS T2 WHERE T2.a3 = 'south Bohemia' AND T2.a4 IS NOT NULL ORDER BY CAST(T2.a4 AS NUMERIC) DESC NULLS LAST LIMIT 1) AS T3 ON T1.district_id = T3.district_id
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The prediction divides distinct male clients with weekly statements by all distinct male clients, while the gold divides male clients with weekly statements by all clients with weekly statements. The denominator’s population and the placement of the gender condition therefore produce a different percentage.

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
SELECT CAST(COUNT(DISTINCT CASE WHEN T3.frequency = 'POPLATEK TYDNE' THEN T1.client_id END) AS REAL) * 100 / NULLIF(COUNT(DISTINCT T1.client_id), 0) FROM client AS T1 INNER JOIN disp AS T2 ON T1.client_id = T2.client_id INNER JOIN account AS T3 ON T2.account_id = T3.account_id WHERE T1.gender = 'M'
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
| 5.39647577092511 |

## 198 / toxicology / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query counts single bonds per carcinogenic molecule and averages those per-molecule counts. The prediction instead divides the total number of single-bond rows by the total number of bond rows, which is a different aggregate.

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
SELECT CAST(COUNT(CASE WHEN T2.bond_type = '-' THEN 1 END) AS REAL) / NULLIF(COUNT(*), 0) FROM molecule AS T1 INNER JOIN bond AS T2 ON T1.molecule_id = T2.molecule_id WHERE T1.label = '+'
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
| 0.8285329744279946 |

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

## 239 / toxicology / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The evidence identifies atom 19 via `atom_id`, but the prediction also matches `atom_id2`, counting connections where atom 19 is the other endpoint. This adds rows beyond the gold query's `atom_id` filter.

Question:

```text
How many connections does the atom 19 have?
```

Evidence:

```text
connections refers to bond_id; atom 19 refers to atom_id like 'TR%_19';
```

Gold SQL:

```sql
SELECT COUNT(T.bond_id) FROM connected AS T WHERE RIGHT(T.atom_id, 2) = '19'
```

Predicted SQL:

```sql
SELECT COUNT(*) FROM connected AS T1 WHERE SPLIT_PART(T1.atom_id, '_', 2) = '19' OR SPLIT_PART(T1.atom_id2, '_', 2) = '19'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 377 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 754 |

## 281 / toxicology / challenging

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query selects atom IDs whose 7th character is `'4'` (via `RIGHT` plus a length check), while the prediction tests whether the second underscore-delimited part equals `'4'`. Those conditions are not necessarily equivalent.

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
SELECT T1.element, COUNT(*) AS c1 FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE SPLIT_PART(T1.atom_id, '_', 2) = '4' AND T2.label = '+' GROUP BY T1.element
```

Result diff:

Gold 8 rows, predicted 8 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 8 rows):

| element |
|---|
| br |
| c |
| cl |
| f |
| h |

Predicted (first 5 of 8 rows):

| element | c1 |
|---|---|
| br | 6 |
| c | 114 |
| cl | 7 |
| f | 1 |
| h | 3 |

## 356 / card_games / simple

Label: `wrong_filter_value` (classifier, gpt-6-luna): The evidence defines infinite power as `power = '*'`, but the prediction filters for the different literal `'∞'`, yielding a different count.

Question:

```text
How many cards have infinite power?
```

Evidence:

```text
infinite power refers to power = '*';
```

Gold SQL:

```sql
SELECT COUNT(*) FROM cards WHERE power = '*'
```

Predicted SQL:

```sql
SELECT COUNT(*) FROM cards AS T1 WHERE T1.power = '∞'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 429 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 2 |

## 366 / card_games / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query gets the card’s playable formats from `legalities.format`, while the prediction reads `rulings.text`, which is a different table and column.

Question:

```text
What is the rule of playing card "Benalish Knight"?
```

Evidence:

```text
Benalish Knight' is the name of card; rule of playing card refers to format;
```

Gold SQL:

```sql
SELECT T2.format FROM cards AS T1 INNER JOIN legalities AS T2 ON T1.uuid = T2.uuid WHERE T1.name = 'Benalish Knight'
```

Predicted SQL:

```sql
SELECT DISTINCT T2.text FROM cards AS T1 INNER JOIN rulings AS T2 ON T1.uuid = T2.uuid WHERE T1.name = 'Benalish Knight'
```

Result diff:

Gold 32 rows, predicted 0 rows. Within the previews: 5 rows only in gold, 0 only in predicted.

Gold (first 5 of 32 rows):

| format |
|---|
| commander |
| duel |
| legacy |
| modern |
| pauper |

Predicted (first 0 of 0 rows):

| text |
|---|

## 402 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold identifies cards with `isTextless = 0` as having no text box, but the prediction uses `istextless = 1` both in its percentage calculation and its ID filter. This selects the opposite set, producing no rows instead of the requested percentage and IDs.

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
WITH cte1 AS (SELECT CAST(SUM(CASE WHEN T1.istextless = 1 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(*), 0) AS c1 FROM cards AS T1 WHERE T1.isstoryspotlight = 1) SELECT T1.id, T2.c1 FROM cards AS T1 CROSS JOIN cte1 AS T2 WHERE T1.isstoryspotlight = 1 AND T1.istextless = 1 ORDER BY T1.id ASC NULLS FIRST
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 0.18302770053852382 |

Predicted (first 0 of 0 rows):

| id | c1 |
|---|---|

## 409 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query requires an exact ruling-text match (`=`), while the prediction uses `LIKE` with wildcards and can include rulings containing that text as a substring. The prediction also changes the count to `COUNT(DISTINCT uuid)`, but the filter difference is the one that broadens the match.

Question:

```text
Indicates the number of cards with pre-modern format, ruling text "This is a triggered mana ability." that do not have multiple faces.
```

Evidence:

```text
pre-modern format refers to format = 'premodern' ;do not have multiple faces refers to side IS NULL
```

Gold SQL:

```sql
SELECT COUNT(T1.id) FROM cards AS T1 INNER JOIN legalities AS T2 ON T1.uuid = T2.uuid INNER JOIN rulings AS T3 ON T1.uuid = T3.uuid WHERE T2.format = 'premodern' AND T3.text = 'This is a triggered mana ability.' AND T1.Side IS NULL
```

Predicted SQL:

```sql
SELECT COUNT(DISTINCT T1.uuid) FROM cards AS T1 INNER JOIN legalities AS T2 ON T1.uuid = T2.uuid INNER JOIN rulings AS T3 ON T1.uuid = T3.uuid WHERE T2.format = 'premodern' AND T3.text LIKE '%This is a triggered mana ability.%' AND T1.side IS NULL
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| count |
|---|
| 16 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 18 |

## 424 / card_games / simple

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold computes the proportion of all cards that are both textless and normal-layout, multiplying by 100. The prediction filters the denominator to normal-layout cards and omits the percentage scaling, so its compared population and value differ.

Question:

```text
What proportion of cards do not have a text box with a normal layout?
```

Evidence:

```text
do not have a text box refers to isTextless = 1; proportion refers to DIVIDE(COUNT(Textless = 1 and layout = 'normal'),COUNT(Textless))*100
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN isTextless = 1 AND layout = 'normal' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(*), 0) FROM cards
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.istextless = 1 THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(*), 0) AS c1 FROM cards AS T1 WHERE T1.layout = 'normal'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 0.20238639963394459 |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| 0.0020944887626124647 |

## 465 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query requires a Korean set translation with `T2.translation IS NOT NULL`, while the prediction checks only `T2.language = 'Korean'`. That missing condition can change whether the query returns YES.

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
SELECT CASE WHEN EXISTS(SELECT T1.id FROM cards AS T1 INNER JOIN set_translations AS T2 ON T1.setcode = T2.setcode WHERE T1.name = 'Ancestor''s Chosen' AND T2.language = 'Korean') THEN 'Yes' ELSE 'No' END AS c1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| case |
|---|
| YES |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| Yes |

## 529 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The gold SQL checks `NOT language LIKE '%Japanese%'` on the same translation row already required to have `language = 'Korean'`, so it does not exclude sets that also have a Japanese translation. The prediction checks for Korean translations and separately excludes sets with a Japanese translation, matching the question’s intent.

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
SELECT DISTINCT T1.name FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setcode WHERE T2.language = 'Korean' AND NOT EXISTS(SELECT T3.id FROM set_translations AS T3 WHERE T3.setcode = T1.code AND T3.language = 'Japanese')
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

## 587 / codebase_community / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query gets post comments from `comments.Text`, while the prediction joins `posthistory` and selects `posthistory.comment`. It therefore returns different comment records and values.

Question:

```text
Calculate the average view count of each post tagged as 'humor' and list the title and the comment of each post.
```

Evidence:

```text
tagged as  'humor' refers to tag = '<humor>'; comment of the post refers to Text; average view count = AVG(ViewCount)
```

Gold SQL:

```sql
SELECT AVG(T2.ViewCount) AS AverageViewCount, T2.Title, T1.Text FROM comments AS T1 INNER JOIN posts AS T2 ON T2.Id = T1.PostId WHERE T2.Tags = '<humor>' GROUP BY T2.Title, T1.Text
```

Predicted SQL:

```sql
SELECT AVG(T1.viewcount), T1.title, T2.comment FROM posts AS T1 INNER JOIN posthistory AS T2 ON T1.id = T2.postid WHERE T1.tags LIKE '%<humor>%' GROUP BY T1.title, T2.comment
```

Result diff:

Gold 9 rows, predicted 12 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 9 rows):

| averageviewcount | title | text |
|---|---|---|
| 288.0 | So how many staticians *does* it take t… | @Jason Punyon in particular gets a humo… |
| 288.0 | So how many staticians *does* it take t… | Probably better asked on meta. People f… |
| 64481.0 | What is your favorite "data analysis" c… | @Sharpie, feel free to close or reopen … |
| 64481.0 | What is your favorite "data analysis" c… | @sharpie: are jokes out? We obviously d… |
| 64481.0 | What is your favorite "data analysis" c… | Also my question on the source of a sta… |

Predicted (first 5 of 12 rows):

| avg | title | comment |
|---|---|---|
| 1204.0 | Funny statistics exam answers |  |
| 1204.0 | Funny statistics exam answers | 2 |
| 1204.0 | Funny statistics exam answers | edited title |
| 1204.0 | Funny statistics exam answers | http://twitter.com/#!/StackStats/status… |
| 288.0 | So how many staticians *does* it take t… |  |

## 598 / codebase_community / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold computes the difference between each year's percentage of all Student badges, using COUNT(Id) as the shared denominator. The prediction instead calculates the relative change from the 2010 count to the 2011 count, with the 2010 count as denominator.

Question:

```text
What is the percentage difference of student badges given during 2010 and 2011?
```

Evidence:

```text
student badges refers to badge's name = 'Student'; during 2010 refers to Year(Date) = 2010; during 2011 refers to Year(Date) = 2011; percentage difference = Subtract (Divide(Count(Name where Year(Date) = 2010), Count (Name)) *100, Divide(Count(Name where Year(Date) = 2011), Count(Name)) * 100)
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN TO_CHAR(CAST(Date AS TIMESTAMP), 'YYYY') = '2010' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(Id), 0) - CAST(SUM(CASE WHEN TO_CHAR(CAST(Date AS TIMESTAMP), 'YYYY') = '2011' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(Id), 0) FROM badges WHERE Name = 'Student'
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN EXTRACT(YEAR FROM T1.date) = 2011 THEN 1 ELSE 0 END) - SUM(CASE WHEN EXTRACT(YEAR FROM T1.date) = 2010 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(SUM(CASE WHEN EXTRACT(YEAR FROM T1.date) = 2010 THEN 1 ELSE 0 END), 0) FROM badges AS T1 WHERE T1.name = 'Student'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| -9.544015626052403 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 261.4391143911439 |

## 639 / codebase_community / challenging

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query identifies the `r` tag through `tags.TagName` joined via `postHistory`, while the prediction checks `posts.tags`; it uses a different source for tag membership.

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
SELECT CAST(SUM(CASE WHEN T1.tags LIKE '%<r>%' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(*), 0) FROM posts AS T1 INNER JOIN users AS T2 ON T1.owneruserid = T2.id WHERE T2.displayname = 'Community'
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

## 683 / codebase_community / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query applies the 2011 condition only inside the numerator’s conditional sum, so its denominator counts all joined posts. The prediction puts the year condition in WHERE, restricting the denominator to 2011 posts as well.

Question:

```text
What is the percentage of posts whose owners had a reputation of over 1000 in 2011?
```

Evidence:

```text
percentage = DIVIDE(COUNT(Id where YEAR(CreationDate) = 2011 and Reputation > 1000), COUNT(Id) ) * 100;
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN TO_CHAR(CAST(T2.CreaionDate AS TIMESTAMP), 'YYYY') = '2011' AND T1.Reputation > 1000 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.Id), 0) FROM users AS T1 INNER JOIN posts AS T2 ON T1.Id = T2.OwnerUserId
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T2.reputation > 1000 THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(*), 0) FROM posts AS T1 INNER JOIN users AS T2 ON T1.owneruserid = T2.id WHERE EXTRACT(YEAR FROM T1.creaiondate) = 2011
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 7.242696579592377 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 51.16206520043675 |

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
WITH cte1 AS (SELECT T1.publisher_name, COUNT(T2.id) AS c1 FROM publisher AS T1 INNER JOIN superhero AS T2 ON T1.id = T2.publisher_id WHERE T1.publisher_name IN ('DC Comics', 'Marvel Comics') GROUP BY T1.publisher_name) SELECT T1.publisher_name, T1.c1 - T2.c1 FROM cte1 AS T1 INNER JOIN cte1 AS T2 ON T1.publisher_name <> T2.publisher_name ORDER BY T1.c1 DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 163 |

Predicted (first 1 of 1 rows):

| publisher_name | ?column? |
|---|---|
| Marvel Comics | 163 |

## 791 / superhero / simple

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
Calculate the average height for all superhero.
```

Evidence:

```text
average = DIVIDE(SUM(height_cm), COUNT(all heros));
```

Gold SQL:

```sql
SELECT CAST(SUM(height_cm) AS REAL) / NULLIF(COUNT(id), 0) FROM superhero
```

Predicted SQL:

```sql
SELECT AVG(T1.height_cm) FROM superhero AS T1 WHERE T1.height_cm != 0
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 247.04533333333333 |

Predicted (first 1 of 1 rows):

| avg |
|---|
| 345.03538175046555 |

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

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold filters `time LIKE '1:27%'`, while the prediction compares `milliseconds = 87000`. These conditions do not select the same lap-time rows, as reflected by the prediction returning no rows.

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
SELECT DISTINCT T1.url FROM drivers AS T1 INNER JOIN laptimes AS T2 ON T1.driverid = T2.driverid WHERE T2.raceid = 161 AND T2.milliseconds = 87000
```

Result diff:

Gold 9 rows, predicted 0 rows. Within the previews: 5 rows only in gold, 0 only in predicted.

Gold (first 5 of 9 rows):

| forename | surname | url |
|---|---|---|
| David | Coulthard | http://en.wikipedia.org/wiki/David_Coul… |
| Heinz-Harald | Frentzen | http://en.wikipedia.org/wiki/Heinz-Hara… |
| Jarno | Trulli | http://en.wikipedia.org/wiki/Jarno_Trul… |
| Jenson | Button | http://en.wikipedia.org/wiki/Jenson_But… |
| Michael | Schumacher | http://en.wikipedia.org/wiki/Michael_Sc… |

Predicted (first 0 of 0 rows):

| url |
|---|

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

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query parses the champion’s `results.time` value, while the prediction averages `results.milliseconds`; it also uses `position` rather than the gold’s `positionOrder` to identify champions. These are different columns for the requested calculation.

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
SELECT T1.year, AVG(T2.milliseconds) / 1000 AS c1 FROM races AS T1 INNER JOIN results AS T2 ON T1.raceid = T2.raceid WHERE T1.year < 1975 AND T2.position = 1 GROUP BY T1.year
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
| 1974 | 6047.1144 |
| 1971 | 6111.991 |
| 1956 | 10871.648888888889 |
| 1958 | 8380.190909090908 |
| 1973 | 6236.2320666666665 |

## 967 / formula_1 / simple

Label: `gold_label_suspect` (classifier, gpt-6-luna): The question asks for the state codes of the three youngest drivers as well as the number of Dutch drivers among them. The prediction returns the codes and the count, while the gold query returns only the count and omits the requested codes.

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
WITH cte1 AS (SELECT T1.code, T1.nationality FROM drivers AS T1 WHERE T1.dob IS NOT NULL ORDER BY T1.dob DESC NULLS LAST LIMIT 3) SELECT T1.code, (SELECT COUNT(*) FROM cte1 AS T2 WHERE T2.nationality = 'Dutch') AS c1 FROM cte1 AS T1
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The prediction returns every lap-time row from Italian races, whereas the gold query selects a single fastest lap-record time. It needs fastest-time selection rather than an unaggregated list of laps.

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
SELECT T1.* FROM laptimes AS T1 INNER JOIN races AS T2 ON T1.raceid = T2.raceid INNER JOIN circuits AS T3 ON T2.circuitid = T3.circuitid WHERE T3.country = 'Italy'
```

Result diff:

Gold 1 rows, predicted 31801 rows. Within the previews: 1 rows only in gold, 5 only in predicted.

Gold (first 1 of 1 rows):

| lap_record |
|---|
| 1:20.411 |

Predicted (first 5 of 31801 rows):

| raceid | driverid | lap | position | time | milliseconds |
|---|---|---|---|---|---|
| 13 | 1 | 1 | 1 | 1:29.899 | 89899 |
| 13 | 1 | 2 | 1 | 1:26.528 | 86528 |
| 13 | 1 | 3 | 1 | 1:26.440 | 86440 |
| 13 | 1 | 4 | 1 | 1:25.714 | 85714 |
| 13 | 1 | 5 | 1 | 1:25.815 | 85815 |

## 1028 / european_football_2 / challenging

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query filters for season '2009/2010', while the prediction uses '2010/2011'. This different season value changes which away-team wins are counted.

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
SELECT T2.team_long_name FROM match AS T1 INNER JOIN team AS T2 ON T1.away_team_api_id = T2.team_api_id INNER JOIN league AS T3 ON T1.league_id = T3.id WHERE T3.name = 'Scotland Premier League' AND T1.season = '2010/2011' AND T1.away_team_goal > T1.home_team_goal GROUP BY T2.team_api_id, T2.team_long_name ORDER BY COUNT(T1.id) DESC NULLS LAST LIMIT 1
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

Label: `date_handling` (classifier, gpt-6-luna): The gold query adds 1 to the age in whole years when the elapsed age has any remaining months or days, while the prediction returns only the whole-year component. This makes the predicted age 35 instead of the gold result 36.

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
SELECT DISTINCT EXTRACT(YEAR FROM AGE(CURRENT_DATE, CAST(T1.birthday AS DATE))) FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id WHERE T2.sprint_speed >= 97 AND EXTRACT(YEAR FROM CAST(T2.date AS TIMESTAMP)) BETWEEN 2013 AND 2015
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| age |
|---|
| 36 |

Predicted (first 1 of 1 rows):

| extract |
|---|
| 35 |

## 1032 / european_football_2 / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): Both queries select a league with the maximum match count, and both previews show 3040 matches. The gold query does not specify a tie-breaker, so its selection of England rather than France is arbitrary when multiple leagues share the maximum.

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
SELECT T1.name, COUNT(T2.id) AS c1 FROM league AS T1 INNER JOIN match AS T2 ON T1.id = T2.league_id GROUP BY T1.id, T1.name ORDER BY c1 DESC NULLS LAST LIMIT 1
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

## 1068 / european_football_2 / moderate

Label: `gold_label_suspect` (rule): the prediction returns the rows of the Arcwise-Plat-SQL corrected gold

Gold label suspect: yes.

Question:

```text
From 2010 to 2015, what was the average overall rating of players who are higher than 170?
```

Evidence:

```text
from 2010 to 2015 refers to strftime('%Y', date) >= '2010' AND <= '2015'; average overall rating = SUM(t2.overall_rating)/ COUNT(t2.id); higher than 170 refers to Player.height > 170;
```

Gold SQL:

```sql
SELECT CAST(SUM(t2.overall_rating) AS REAL) / NULLIF(COUNT(t2.id), 0) FROM Player AS t1 INNER JOIN Player_Attributes AS t2 ON t1.player_api_id = t2.player_api_id WHERE t1.height > 170 AND TO_CHAR(CAST(t2."date" AS TIMESTAMP), 'YYYY') >= '2010' AND TO_CHAR(CAST(t2."date" AS TIMESTAMP), 'YYYY') <= '2015'
```

Predicted SQL:

```sql
SELECT AVG(T1.overall_rating) FROM player_attributes AS T1 INNER JOIN player AS T2 ON T1.player_api_id = T2.player_api_id WHERE T2.height > 170 AND EXTRACT(YEAR FROM CAST(T1.date AS TIMESTAMP)) BETWEEN 2010 AND 2015
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 68.85402657670379 |

Predicted (first 1 of 1 rows):

| avg |
|---|
| 68.90135724487692 |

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
SELECT T2.date FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id WHERE T1.player_name = 'Kevin Constant' AND T2.crossing IS NOT NULL AND T2.date IS NOT NULL ORDER BY T2.crossing DESC NULLS LAST, T2.date ASC NULLS FIRST LIMIT 1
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

## 1122 / european_football_2 / simple

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The evidence defines strongest as the player with the maximum overall_rating, which the gold query selects. The prediction instead ranks by strength and returns the top row, using a different ranking criterion.

Question:

```text
State the name of the most strongest player.
```

Evidence:

```text
strongest players refers to player has MAX(overall_rating)
```

Gold SQL:

```sql
SELECT DISTINCT t1.player_name FROM Player AS t1 INNER JOIN Player_Attributes AS t2 ON t1.player_api_id = t2.player_api_id WHERE t2.overall_rating = (SELECT MAX(overall_rating) FROM Player_Attributes)
```

Predicted SQL:

```sql
SELECT T1.player_name FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id ORDER BY T2.strength DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| player_name |
|---|
| Lionel Messi |

Predicted (first 1 of 1 rows):

| player_name |
|---|
| Christopher Samba |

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

## 1156 / thrombosis_prediction / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query selects patients where RVVT = '+', while the prediction uses KCT = '+', RVVT = '+', or LAC = '+'. The extra alternatives return patients who do not meet the requested condition.

Question:

```text
State the ID and age of patient with positive degree of coagulation.
```

Evidence:

```text
age refers to SUBTRACT(year(current_timestamp), year(Birthday)); positive degree of coagulation refers to RVVT = '+';
```

Gold SQL:

```sql
SELECT DISTINCT T1.ID, EXTRACT(YEAR FROM CURRENT_TIMESTAMP) - EXTRACT(YEAR FROM T1.Birthday) AS Age FROM Patient AS T1 INNER JOIN Examination AS T2 ON T1.ID = T2.ID WHERE T2.RVVT = '+'
```

Predicted SQL:

```sql
SELECT DISTINCT T1.id, EXTRACT(YEAR FROM AGE(CURRENT_DATE, T1.birthday)) AS c1 FROM patient AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id WHERE T2.kct = '+' OR T2.rvvt = '+' OR T2.lac = '+'
```

Result diff:

Gold 7 rows, predicted 8 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 5 of 7 rows):

| id | age |
|---|---|
| 163109 | 76 |
| 174116 | 53 |
| 355009 | 42 |
| 1567380 | 67 |
| 2803470 | 41 |

Predicted (first 5 of 8 rows):

| id | c1 |
|---|---|
| 163109 | 76 |
| 174116 | 53 |
| 355009 | 42 |
| 821298 | 59 |
| 1567380 | 67 |

## 1168 / thrombosis_prediction / challenging

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The predicted query omits `T2.Birthday`, which the gold query returns as a third output column. The date and age values otherwise match the preview.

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
SELECT T2.date, EXTRACT(YEAR FROM AGE(T1."First Date", T1.birthday)) FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T1.diagnosis = 'SJS' AND T1.birthday IS NOT NULL ORDER BY T1.birthday ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| date | age | birthday |
|---|---|---|
| 1981-07-31 | 69 | 1917-04-18 |

Predicted (first 1 of 1 rows):

| date | extract |
|---|---|
| 1981-07-31 | 69 |

## 1175 / thrombosis_prediction / moderate

Label: `date_handling` (classifier, gpt-6-luna): The gold query computes age by subtracting the calendar years of the examination date and birthday. The prediction instead uses `AGE(...)`, which can account for whether the birthday has occurred and produces a different age.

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
SELECT EXTRACT(YEAR FROM AGE(T3."Examination Date", T2.birthday)), T3.diagnosis FROM laboratory AS T1 INNER JOIN patient AS T2 ON T1.id = T2.id INNER JOIN examination AS T3 ON T2.id = T3.id ORDER BY T1.hgb DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| age_difference | diagnosis |
|---|---|
| 28 | SLE |

Predicted (first 1 of 1 rows):

| extract | diagnosis |
|---|---|
| 23 | SjS |

## 1179 / thrombosis_prediction / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query identifies the patient through `Patient.Diagnosis` and `Patient.Description`, while the prediction looks for `diagnosis` and the 1994 date in `examination`. That uses the wrong table/columns to identify the patient.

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
SELECT T2."aCL IgG", T2."aCL IgM", T2."aCL IgA" FROM examination AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id WHERE T1.diagnosis = 'SLE' AND T1."Examination Date" = '1994-02-19' AND T2."Examination Date" = '1993-11-12'
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| aCL IgA | aCL IgG | aCL IgM |
|---|---|---|
| 3 | 5.1 | 4.1 |

Predicted (first 0 of 0 rows):

| aCL IgG | aCL IgM | aCL IgA |
|---|---|---|

## 1187 / thrombosis_prediction / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query applies the date range to `Laboratory.Date`, while the prediction applies it to `examination."Examination Date"`. That different date column changes which patients qualify.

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
SELECT DISTINCT T1.id FROM examination AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T1."Examination Date" BETWEEN '1987-07-06' AND '1996-01-31' AND T2.gpt > 30 AND T2.alb < 4 ORDER BY T1.id ASC NULLS FIRST
```

Result diff:

Gold 63 rows, predicted 2 rows. Within the previews: 5 rows only in gold, 2 only in predicted.

Gold (first 5 of 63 rows):

| id |
|---|
| 3299630 |
| 5397059 |
| 5115307 |
| 5302954 |
| 5296268 |

Predicted (first 2 of 2 rows):

| id |
|---|
| 460574 |
| 1043570 |

## 1232 / thrombosis_prediction / challenging

Label: `date_handling` (classifier, gpt-6-luna): The predicted age uses `AGE(CURRENT_DATE, birthday)`, which can account for whether the birthday has occurred this year; the gold query subtracts birth year from current year. The differing ages in the previews show this changes result values.

Question:

```text
Provide ID, sex and age of patient who has blood glucose (GLU) not within normal range but with total cholesterol(T-CHO) within normal range.
```

Evidence:

```text
age = SUBTRACT(year(current_timestamp), year(Birthday)); blood glucose (GLU) not within normal range refers to GLU > = 180; total cholesterol(T-CHO) within normal range refers to `T-CHO` < 250; 
```

Gold SQL:

```sql
SELECT DISTINCT T1.ID, T1.SEX, EXTRACT(YEAR FROM CURRENT_TIMESTAMP) - EXTRACT(YEAR FROM T1.Birthday) AS Age FROM Patient AS T1 INNER JOIN Laboratory AS T2 ON T1.ID = T2.ID WHERE T2.GLU >= 180 AND T2."T-CHO" < 250
```

Predicted SQL:

```sql
SELECT DISTINCT T1.id, T1.sex, EXTRACT(YEAR FROM AGE(CURRENT_DATE, T1.birthday)) AS c1 FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T2.glu >= 180 AND T2."T-CHO" < 250
```

Result diff:

Gold 13 rows, predicted 13 rows. Within the previews: 2 rows only in gold, 2 only in predicted.

Gold (first 5 of 13 rows):

| id | sex | age |
|---|---|---|
| 57266 | M | 103 |
| 2371753 | F | 94 |
| 3354706 | F | 90 |
| 4432946 | M | 66 |
| 4466420 | F | 96 |

Predicted (first 5 of 13 rows):

| id | sex | c1 |
|---|---|---|
| 57266 | M | 103 |
| 2371753 | F | 93 |
| 3354706 | F | 89 |
| 4432946 | M | 66 |
| 4466420 | F | 96 |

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
SELECT COUNT(DISTINCT T1.id) FROM laboratory AS T1 WHERE T1.igg > 2000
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

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction filters RNP using `'-'` and SQLite’s `'-' \|\| '+'` result (`'-+'`), while the evidence maps the normal values to `'negative'` and `'0'`. The gold query uses those mapped values, so the prediction returns no matches.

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
SELECT COUNT(DISTINCT T1.id) FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T2.rnp IN ('-', '+' || '-') AND T1.admission = '+'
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
| 0 |

## 1376 / student_club / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query ranks individual budget rows by `spent / amount`, while the prediction groups budgets by event and ranks each event using `SUM(spent) / SUM(amount)`. That changes the ratio being compared and produces a different event.

Gold label suspect: yes.

Question:

```text
Among all the closed events, which event has the highest spend-to-budget ratio?
```

Evidence:

```text
closed events refers to event_name where status = 'Closed'; highest spend-to budget ratio refers to MAX(DIVIDE(spent, amount))
```

Gold SQL:

```sql
SELECT T2.event_name FROM budget AS T1 INNER JOIN event AS T2 ON T1.link_to_event = T2.event_id WHERE T2.status = 'Closed' ORDER BY T1.spent / NULLIF(T1.amount, 0) DESC NULLS LAST LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.event_name FROM event AS T1 INNER JOIN budget AS T2 ON T1.event_id = T2.link_to_event WHERE T1.status = 'Closed' GROUP BY T1.event_id, T1.event_name ORDER BY CAST(SUM(T2.spent) AS REAL) / NULLIF(SUM(T2.amount), 0) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| event_name |
|---|
| September Speaker |

Predicted (first 1 of 1 rows):

| event_name |
|---|
| Officers meeting - October |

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
SELECT T2.category, SUM(T1.cost) AS c1 FROM expense AS T1 INNER JOIN budget AS T2 ON T1.link_to_budget = T2.budget_id INNER JOIN event AS T3 ON T2.link_to_event = T3.event_id WHERE T3.event_name = 'October Meeting' AND T1.approved = 'true' GROUP BY T2.category
```

Result diff:

Gold 1 rows, predicted 2 rows. Within the previews: 1 rows only in gold, 2 only in predicted.

Gold (first 1 of 1 rows):

| type | sum |
|---|---|
| Meeting | 175.39 |

Predicted (first 2 of 2 rows):

| category | c1 |
|---|---|
| Advertisement | 54.25 |
| Food | 121.14 |

## 1473 / debit_card_specializing / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query computes `AVG(Consumption) / 12`, while the prediction returns `AVG(consumption)` without dividing by 12.

Question:

```text
What was the average monthly consumption of customers in SME for the year 2013?
```

Evidence:

```text
Average Monthly consumption = AVG(Consumption) / 12; Year 2013 can be presented as Between 201301 And 201312; The first 4 strings of the Date values in the yearmonth table can represent year.
```

Gold SQL:

```sql
SELECT AVG(T2.Consumption) / NULLIF(12, 0) FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.CustomerID = T2.CustomerID WHERE SUBSTR(T2.Date, 1, 4) = '2013' AND T1.Segment = 'SME'
```

Predicted SQL:

```sql
SELECT AVG(T1.consumption) FROM yearmonth AS T1 INNER JOIN customers AS T2 ON T1.customerid = T2.customerid WHERE T2.segment = 'SME' AND SUBSTR(T1.date, 1, 4) = '2013'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 459.95626421124274 |

Predicted (first 1 of 1 rows):

| avg |
|---|
| 5519.475170534913 |

## 1480 / debit_card_specializing / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query groups by the month substring, while the prediction groups by the full date, so it ranks individual year-month records rather than monthly gas consumption. The prediction also returns the full date instead of the month, but the grouping logic is the first issue to fix.

Question:

```text
What was the gas consumption peak month for SME customers in 2013?
```

Evidence:

```text
Year 2013 can be presented as Between 201301 And 201312; The first 4 strings of the Date values in the yearmonth table can represent year; The 5th and 6th string of the date can refer to month.
```

Gold SQL:

```sql
SELECT SUBSTR(T2.Date, 5, 2) FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.CustomerID = T2.CustomerID WHERE SUBSTR(T2.Date, 1, 4) = '2013' AND T1.Segment = 'SME' GROUP BY SUBSTR(T2.Date, 5, 2) ORDER BY SUM(T2.Consumption) DESC NULLS LAST LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.date FROM yearmonth AS T1 INNER JOIN customers AS T2 ON T1.customerid = T2.customerid WHERE T2.segment = 'SME' AND SUBSTR(T1.date, 1, 4) = '2013' GROUP BY T1.date ORDER BY SUM(T1.consumption) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| substr |
|---|
| 04 |

Predicted (first 1 of 1 rows):

| date |
|---|
| 201304 |

## 1481 / debit_card_specializing / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The gold SQL filters to the single global minimum consumption in `yearmonth` rather than finding the lowest-consuming customer within each segment, so its results do not answer the question as asked. The prediction instead finds a minimum separately for SME, LAM, and KAM before calculating the differences.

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
WITH cte1 AS (SELECT T1.customerid, T1.segment, AVG(T2.consumption) AS c1 FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.customerid = T2.customerid WHERE T1.currency = 'CZK' AND SUBSTR(T2.date, 1, 4) = '2013' AND T1.segment IN ('SME', 'LAM', 'KAM') GROUP BY T1.customerid, T1.segment), cte2 AS (SELECT T1.segment, MIN(T1.c1) AS c1 FROM cte1 AS T1 WHERE T1.c1 IS NOT NULL GROUP BY T1.segment) SELECT MAX(CASE WHEN T1.segment = 'SME' THEN T1.c1 END) - MAX(CASE WHEN T1.segment = 'LAM' THEN T1.c1 END) AS c1, MAX(CASE WHEN T1.segment = 'LAM' THEN T1.c1 END) - MAX(CASE WHEN T1.segment = 'KAM' THEN T1.c1 END) AS c2, MAX(CASE WHEN T1.segment = 'KAM' THEN T1.c1 END) - MAX(CASE WHEN T1.segment = 'SME' THEN T1.c1 END) AS c3 FROM cte2 AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? | ?column? | ?column? |
|---|---|---|
| 0.0 | 582092.875 | -582092.875 |

Predicted (first 1 of 1 rows):

| c1 | c2 | c3 |
|---|---|---|
| -7004.669804692268 | 1401.8299609422684 | 5602.83984375 |

## 1524 / debit_card_specializing / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The prediction selects `customers.currency`, while the gold query selects `gasstations.Country`; it reads a different table and column for the requested nationality.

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
SELECT DISTINCT T1.currency FROM customers AS T1 INNER JOIN transactions_1k AS T2 ON T1.customerid = T2.customerid WHERE T2.amount * T2.price = 548.4 AND T2.date = '2012-08-24'
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| country |
|---|
| CZE |

Predicted (first 0 of 0 rows):

| currency |
|---|

## 1533 / debit_card_specializing / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query filters on unit price, `Price / Amount > 29.00`, while the prediction filters on total `Price > 29.00`. This changes which transactions qualify; the prediction also adds `DISTINCT`, but the filter difference comes first.

Question:

```text
For all the people who paid more than 29.00 per unit of product id No.5. Give their consumption status in the August of 2012.
```

Evidence:

```text
August of 2012 refers to the Date value = '201208' ; Price per unit of product = Price / Amount;
```

Gold SQL:

```sql
SELECT T2.Consumption FROM transactions_1k AS T1 INNER JOIN yearmonth AS T2 ON T1.CustomerID = T2.CustomerID WHERE T1.Price / NULLIF(T1.Amount, 0) > 29.00 AND T1.ProductID = 5 AND T2.Date = '201208'
```

Predicted SQL:

```sql
SELECT DISTINCT T1.consumption FROM yearmonth AS T1 INNER JOIN transactions_1k AS T2 ON T1.customerid = T2.customerid WHERE T2.price > 29.00 AND T2.productid = 5 AND T1.date = '201208'
```

Result diff:

Gold 10 rows, predicted 153 rows. Within the previews: 4 rows only in gold, 5 only in predicted.

Gold (first 5 of 10 rows):

| consumption |
|---|
| 1903.2 |
| 88265.39 |
| 1129.2 |
| 126157.7 |
| 126157.7 |

Predicted (first 5 of 153 rows):

| consumption |
|---|
| 58.19 |
| 72.03 |
| 92.28 |
| 92.97 |
| 94.0 |
