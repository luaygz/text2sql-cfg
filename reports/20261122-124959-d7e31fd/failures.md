# Failures: best on bird_arcwise_pg / test

17 of 129 questions failed. Evidence on, git `d7e31fd100100e9c7d3225635a6556854af90ae9`, complete: 129 questions.

## 24 / california_schools / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the gold filters `T1.numge1500 > 0` and `rtype = 'S'`, so it includes schools that do not meet the test-score condition or school-type restriction. It also returns an extra `numge1500` column, but the missing filters are the first difference to fix.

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
SELECT T2."School Name" FROM satscores AS T1 INNER JOIN frpm AS T2 ON T1.cds = T2.cdscode WHERE CAST(T2."Free Meal Count (K-12)" AS DOUBLE PRECISION) / NULLIF(T2."Enrollment (K-12)", 0) > 0.1 AND T1.numge1500 > 0 AND rtype = 'S'
```

Predicted SQL:

```sql
SELECT T1."School Name", T2.numge1500 FROM frpm AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE CAST(T1."Free Meal Count (K-12)" AS REAL) / NULLIF(T1."Enrollment (K-12)", 0) > 0.1
```

Result diff:

Gold 1142 rows, predicted 1660 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 1142 rows):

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

## 37 / california_schools / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every school tied at the minimum excellence rate, while the prediction orders schools and uses `LIMIT 1`, returning only one row. The prediction also omits the gold filter `rtype = 'S'`.

Question:

```text
What is the complete address of the school with the lowest excellence rate? Indicate the Street, City, State, and Zip.
```

Evidence:

```text
Execellence Rate = NumGE1500 / NumTstTakr; complete address has Street, City, State, Zip code
```

Gold SQL:

```sql
SELECT s.street, s.city, s.state, s.zip FROM schools AS s JOIN satscores AS sat ON s.cdscode = sat.cds WHERE sat.numtsttakr > 0 AND NOT sat.numge1500 IS NULL AND NOT sat.numtsttakr IS NULL AND rtype = 'S' AND CAST(sat.numge1500 AS DOUBLE PRECISION) / NULLIF(CAST(sat.numtsttakr AS DOUBLE PRECISION), 0) = (SELECT MIN(CAST(numge1500 AS DOUBLE PRECISION) / NULLIF(CAST(numtsttakr AS DOUBLE PRECISION), 0)) FROM satscores WHERE numtsttakr > 0 AND NOT numge1500 IS NULL AND NOT numtsttakr IS NULL AND rtype = 'S')
```

Predicted SQL:

```sql
SELECT T1.street, T1.city, T1.state, T1.zip FROM schools AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T2.numtsttakr > 0 AND T2.numge1500 IS NOT NULL ORDER BY CAST(T2.numge1500 AS REAL) / NULLIF(T2.numtsttakr, 0) ASC NULLS FIRST LIMIT 1
```

Result diff:

Gold 17 rows, predicted 1 rows. Within the previews: 4 rows only in gold, 0 only in predicted.

Gold (first 5 of 17 rows):

| street | city | state | zip |
|---|---|---|---|
| 2607 Myrtle Street | Oakland | CA | 94607-3415 |
| 4521 Webster Street | Oakland | CA | 94609-2140 |
| 2465 Dolan Way | San Pablo | CA | 94806-1668 |
| 831 Chanslor Avenue | Richmond | CA | 94801-3533 |
| 222 North Virgil Avenue | Los Angeles | CA | 90004-3622 |

Predicted (first 1 of 1 rows):

| street | city | state | zip |
|---|---|---|---|
| 2607 Myrtle Street | Oakland | CA | 94607-3415 |

## 118 / financial / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold computes the percentage of accounts with status 'C' using a count, while the prediction computes the percentage of total loan amount belonging to status 'C'.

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
SELECT CAST(SUM(CAST(status = 'C' AS INT)) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(account_id), 0) FROM loan WHERE amount < 100000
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

## 219 / toxicology / challenging

Label: `gold_label_suspect` (classifier, gpt-6-luna): The prediction matches the evidence’s stated calculation: percentage of bonds that are triple bonds among molecules with label '+'. The gold query instead calculates the percentage of molecules with triple bonds that are carcinogenic, reversing the numerator/denominator population.

Question:

```text
What is the percentage of molecules in triple type bonds are carcinogenic?
```

Evidence:

```text
label = '+' mean molecules are carcinogenic; triple bond refers to bond_type = '#'; percentage = DIVIDE(SUM(bond_type = '#') * 100, COUNT(bond_id)) as percent where label = '+'
```

Gold SQL:

```sql
SELECT CAST(COUNT(DISTINCT CASE WHEN T2.label = '+' THEN T2.molecule_id ELSE NULL END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(DISTINCT T2.molecule_id), 0) FROM atom AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id INNER JOIN bond AS T3 ON T2.molecule_id = T3.molecule_id WHERE T3.bond_type = '#'
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T1.bond_type = '#' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T1.bond_id), 0) AS c1 FROM bond AS T1 INNER JOIN molecule AS T2 ON T1.molecule_id = T2.molecule_id WHERE T2.label = '+'
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 66.66666666666667 |

Predicted (first 1 of 1 rows):

| c1 |
|---|
| 0.08075370121130551 |

## 402 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The evidence defines cards without a text box as `isTextless = 0`, which the prediction uses. The gold query instead filters for `istextless = 1`, contradicting the question and evidence.

Question:

```text
What is the percentage of cards which are Story Spotlight cards and do not have a text box?
```

Evidence:

```text
Story Spotlight cards and do not have a text box refers to isStorylight = 1 and isTextless = 0; Percentage = DIVIDE(SUM(count(id) where isStorylight = 1 AND isTextless = 0 ), SUM(count(id))) * 100
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN istextless = 1 AND isstoryspotlight = 1 THEN 1 ELSE 0 END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(id), 0) FROM cards
```

Predicted SQL:

```sql
SELECT CAST(COUNT(CASE WHEN T1.isstoryspotlight = 1 AND T1.istextless = 0 THEN T1.id END) AS REAL) * 100 / NULLIF(COUNT(T1.id), 0) FROM cards AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| ?column? |
|---|
| 0.0 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 0.18302770053852382 |

## 405 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query filters for language = 'Portuguese (Brazil)', while the prediction uses 'Portuguese (Brasil)', yielding zero results instead of seven. The distinct-count difference is not the first issue to fix.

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
SELECT COUNT(T1.id) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T1.code = T2.setcode WHERE T2.language = 'Portuguese (Brazil)' AND T1.block = 'Commander'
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

## 474 / card_games / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The evidence defines “under 100” as `basesetsize < 10`, which the prediction uses, but the gold SQL uses `< 100`. The gold filter therefore contradicts the provided interpretation of the question.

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
SELECT COUNT(T1.id) FROM sets AS T1 INNER JOIN set_translations AS T2 ON T2.setcode = T1.code WHERE NOT T2.translation IS NULL AND T1.basesetsize < 100 AND T2.language = 'Italian'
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

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction applies `NOT LIKE '%Japanese%'` to the same Korean `foreign_data` row, so it does not exclude cards that also have a separate Japanese row. The gold query subtracts UUIDs with Japanese translations from the set of UUIDs with Korean translations.

Question:

```text
Find and list the names of cards which doesn't have Japanese translation but have Korean translation.
```

Evidence:

```text
doesn't have Japanese translation refers to language not like '%Japanese%'; have Korean translation refers to language = 'Korean'
```

Gold SQL:

```sql
SELECT name FROM cards WHERE uuid IN (SELECT DISTINCT uuid FROM foreign_data WHERE language LIKE 'Korean' EXCEPT SELECT DISTINCT uuid FROM foreign_data WHERE language LIKE '%Japanese%')
```

Predicted SQL:

```sql
SELECT DISTINCT T1.name FROM cards AS T1 INNER JOIN foreign_data AS T2 ON T1.uuid = T2.uuid WHERE T2.language NOT LIKE '%Japanese%' AND T2.language = 'Korean'
```

Result diff:

Gold 1 rows, predicted 8424 rows. Within the previews: 1 rows only in gold, 5 only in predicted.

Gold (first 1 of 1 rows):

| name |
|---|
| Wastes |

Predicted (first 5 of 8424 rows):

| name |
|---|
| Desecrated Tomb |
| Death Baron |
| Voracious Wurm |
| Pious Wayfarer |
| Jodah, Archmage Eternal |

## 639 / codebase_community / challenging

Label: `wrong_join_path` (classifier, gpt-6-luna): The prediction joins users to `posts` via `owneruserid` and tags via `posts.id`, while the gold query joins users to `posthistory` via `userid` and tags via `posthistory.postid`. These different join paths change which rows are counted.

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
SELECT CAST(SUM(CASE WHEN T3.tagname = 'r' THEN 1 ELSE 0 END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(T1.id), 0) FROM users AS T1 INNER JOIN posthistory AS T2 ON T1.id = T2.userid INNER JOIN tags AS T3 ON T3.excerptpostid = T2.postid WHERE T1.displayname = 'Community'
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

## 791 / superhero / simple

Label: `gold_label_suspect` (classifier, gpt-6-luna): The prediction averages height over all rows, matching the question and evidence’s count of all heroes. The gold query adds `WHERE height_cm > 0`, excluding superheroes from the requested average.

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
SELECT AVG(height_cm) FROM superhero WHERE height_cm > 0
```

Predicted SQL:

```sql
SELECT CAST(SUM(T1.height_cm) AS REAL) / NULLIF(COUNT(*), 0) FROM superhero AS T1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| avg |
|---|
| 345.03538175046555 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 247.04533333333333 |

## 794 / superhero / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every hero whose Speed equals the maximum value, including ties. The prediction orders by Speed and limits the result to one hero, dropping the other tied heroes.

Question:

```text
Which hero was the fastest?
```

Evidence:

```text
which hero refers to superhero_name; fastest refers to MAX(attribute_value) WHERE attribute_name = 'Speed';
```

Gold SQL:

```sql
SELECT s.superhero_name FROM superhero AS s JOIN hero_attribute AS ha ON s.id = ha.hero_id JOIN attribute AS a ON ha.attribute_id = a.id WHERE a.attribute_name = 'Speed' AND ha.attribute_value = (SELECT MAX(ha2.attribute_value) FROM hero_attribute AS ha2 JOIN attribute AS a2 ON ha2.attribute_id = a2.id WHERE a2.attribute_name = 'Speed')
```

Predicted SQL:

```sql
SELECT T1.superhero_name FROM superhero AS T1 INNER JOIN hero_attribute AS T2 ON T1.id = T2.hero_id INNER JOIN attribute AS T3 ON T2.attribute_id = T3.id WHERE T3.attribute_name = 'Speed' ORDER BY T2.attribute_value DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 40 rows, predicted 1 rows. Within the previews: 4 rows only in gold, 0 only in predicted.

Gold (first 5 of 40 rows):

| superhero_name |
|---|
| Air-Walker |
| Angela |
| Ardina |
| Aurora |
| Ben 10 |

Predicted (first 1 of 1 rows):

| superhero_name |
|---|
| Air-Walker |

## 1028 / european_football_2 / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every away team tied for the maximum win count, while the prediction orders by count and applies LIMIT 1, returning only one team. The previews show the gold tie between Celtic and Rangers, but the prediction returns only Rangers.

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
SELECT DISTINCT t.team_long_name FROM team AS t JOIN match AS m ON t.team_api_id = m.away_team_api_id JOIN league AS l ON m.league_id = l.id WHERE l.name = 'Scotland Premier League' AND m.season = '2009/2010' AND m.away_team_goal > m.home_team_goal GROUP BY t.team_api_id, t.team_long_name HAVING COUNT(*) = (SELECT MAX(win_count) FROM (SELECT COUNT(*) AS win_count FROM match AS m2 JOIN league AS l2 ON m2.league_id = l2.id WHERE l2.name = 'Scotland Premier League' AND m2.season = '2009/2010' AND m2.away_team_goal > m2.home_team_goal GROUP BY m2.away_team_api_id))
```

Predicted SQL:

```sql
SELECT T3.team_long_name FROM match AS T1 INNER JOIN league AS T2 ON T1.league_id = T2.id INNER JOIN team AS T3 ON T1.away_team_api_id = T3.team_api_id WHERE T2.name = 'Scotland Premier League' AND T1.season = '2009/2010' AND T1.away_team_goal > T1.home_team_goal GROUP BY T3.team_api_id, T3.team_long_name ORDER BY COUNT(*) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 2 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 2 of 2 rows):

| team_long_name |
|---|
| Celtic |
| Rangers |

Predicted (first 1 of 1 rows):

| team_long_name |
|---|
| Rangers |

## 1032 / european_football_2 / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every league tied for the maximum match count, while the prediction orders by count and applies LIMIT 1, returning only one of the tied leagues.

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
SELECT l.name, COUNT(m.id) AS match_count FROM league AS l JOIN match AS m ON l.id = m.league_id GROUP BY l.id, l.name HAVING COUNT(m.id) = (SELECT MAX(match_count) FROM (SELECT COUNT(id) AS match_count FROM match GROUP BY league_id))
```

Predicted SQL:

```sql
SELECT T1.name, COUNT(T2.league_id) AS c1 FROM league AS T1 INNER JOIN match AS T2 ON T1.id = T2.league_id GROUP BY T1.id, T1.name ORDER BY c1 DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 3 rows, predicted 1 rows. Within the previews: 2 rows only in gold, 0 only in predicted.

Gold (first 3 of 3 rows):

| name | match_count |
|---|---|
| France Ligue 1 | 3040 |
| Spain LIGA BBVA | 3040 |
| England Premier League | 3040 |

Predicted (first 1 of 1 rows):

| name | c1 |
|---|---|
| France Ligue 1 | 3040 |

## 1068 / european_football_2 / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The prediction divides `SUM(overall_rating)` by `COUNT(id)`, while the gold uses `AVG(overall_rating)`. These differ when `overall_rating` is NULL, because `AVG` excludes those rows but `COUNT(id)` includes them.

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
SELECT AVG(t2.overall_rating) AS avg_rating FROM "player" AS t1 JOIN "player_attributes" AS t2 ON t1.player_api_id = t2.player_api_id WHERE t1.height > 170 AND TO_CHAR(CAST(t2."date" AS TIMESTAMP), 'YYYY') BETWEEN '2010' AND '2015'
```

Predicted SQL:

```sql
SELECT CAST(SUM(T2.overall_rating) AS REAL) / NULLIF(COUNT(T2.id), 0) FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_api_id = T2.player_api_id WHERE T1.height > 170 AND EXTRACT(YEAR FROM CAST(T2.date AS TIMESTAMP)) >= 2010 AND EXTRACT(YEAR FROM CAST(T2.date AS TIMESTAMP)) <= 2015
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| avg_rating |
|---|
| 68.90135724487692 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 68.85402657670379 |

## 1187 / thrombosis_prediction / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): The filter and distinct patient IDs match, but the prediction adds a count column (`c1`) to each row; the gold query returns only `id`. Because output columns matter, the result sets differ.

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
SELECT DISTINCT id FROM laboratory WHERE date BETWEEN '1987-07-06' AND '1996-01-31' AND gpt > 30 AND alb < 4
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The predicted threshold computes 20% of twice the overall average, while the gold uses 1.2 times the average among patients matching thrombosis = 2 and ANA Pattern = 'S'. The subquery’s aggregation scope and calculation therefore differ.

Question:

```text
What number of patients with a degree of thrombosis level 2 and ANA pattern of only S, have a level of anti-Cardiolip in antibody (IgM) 20% higher than average?
```

Evidence:

```text
thrombosis level 2 refers to Thrombosis = 2; ANA pattern of only S refers to ANA = 'S'; average anti-Cardiolip in antibody (IgM) refers to AVG("aCL IgM"); calculation = MULTIPLY(AVG + AVG, 0.2)
```

Gold SQL:

```sql
SELECT COUNT(*) FROM examination WHERE thrombosis = 2 AND "ANA Pattern" = 'S' AND "aCL IgM" > (SELECT AVG("aCL IgM") * 1.2 FROM examination WHERE thrombosis = 2 AND "ANA Pattern" = 'S')
```

Predicted SQL:

```sql
SELECT COUNT(T1.id) FROM examination AS T1 WHERE T1.thrombosis = 2 AND T1."ANA Pattern" = 'S' AND T1."aCL IgM" > (SELECT (AVG(T2."aCL IgM") + AVG(T2."aCL IgM")) * 0.2 FROM examination AS T2)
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

## 1376 / student_club / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query compares each event’s ratio of summed spend to summed budget and returns all tied maxima. The prediction ranks individual budget rows by their spend-to-budget ratio and returns only one row with LIMIT 1.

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
SELECT e.event_name FROM event AS e JOIN budget AS b ON e.event_id = b.link_to_event WHERE e.status = 'Closed' GROUP BY e.event_id, e.event_name HAVING SUM(b.amount) > 0 AND SUM(b.spent) / NULLIF(SUM(b.amount), 0) = (SELECT MAX(ratio) FROM (SELECT SUM(b2.spent) * 1.0 / NULLIF(SUM(b2.amount), 0) AS ratio FROM budget AS b2 JOIN event AS e2 ON b2.link_to_event = e2.event_id WHERE e2.status = 'Closed' GROUP BY e2.event_id HAVING SUM(b2.amount) > 0))
```

Predicted SQL:

```sql
SELECT T1.event_name FROM event AS T1 INNER JOIN budget AS T2 ON T1.event_id = T2.link_to_event WHERE T1.status = 'Closed' ORDER BY CAST(T2.spent AS REAL) / NULLIF(T2.amount, 0) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 3 rows, predicted 1 rows. Within the previews: 3 rows only in gold, 1 only in predicted.

Gold (first 3 of 3 rows):

| event_name |
|---|
| Officers meeting - October |
| Officers meeting - November |
| Officers meeting - September |

Predicted (first 1 of 1 rows):

| event_name |
|---|
| September Speaker |
