# Failures: best on bird_arcwise_pg / test

23 of 129 questions failed. Evidence off, git `d7e31fd100100e9c7d3225635a6556854af90ae9`, complete: 129 questions.

## 24 / california_schools / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction omits the required `numge1500 > 0` condition, so it includes schools without qualifying test takers. It also omits the gold query’s `rtype = 'S'` filter.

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
SELECT T1."School Name", T2.numge1500 FROM frpm AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T1."Percent (%) Eligible Free (K-12)" > 0.1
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every school tied for the minimum rate, while the prediction uses `ORDER BY ... LIMIT 1`, returning only one row. The prediction also omits the gold query’s `rtype = 'S'` filter.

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
SELECT T1.street, T1.city, T1.state, T1.zip FROM schools AS T1 INNER JOIN satscores AS T2 ON T1.cdscode = T2.cds WHERE T2.numge1500 IS NOT NULL AND T2.numtsttakr > 0 ORDER BY CAST(T2.numge1500 AS REAL) / NULLIF(T2.numtsttakr, 0) ASC NULLS FIRST LIMIT 1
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

## 77 / california_schools / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query calculates the percentage from FRPM Count and Enrollment, multiplying by 100. The prediction instead selects the stored Percent column, whose values are 100 times smaller than the requested percentage.

Question:

```text
Which schools served a grade span of Kindergarten to 9th grade in the county of Los Angeles and what is its Percent (%) Eligible FRPM (Ages 5-17)?
```

Evidence:

```text
Percent (%) Eligible FRPM (Ages 5-17) can be acquired by "FRPM Count (Ages 5-17)" / "Enrollment (Ages 5-17)" * 100
```

Gold SQL:

```sql
SELECT T2.school, T1."FRPM Count (Ages 5-17)" * 100 / NULLIF(T1."Enrollment (Ages 5-17)", 0) FROM frpm AS T1 INNER JOIN schools AS T2 ON T1.cdscode = T2.cdscode WHERE T2.county = 'Los Angeles' AND T2.gsserved = 'K-9'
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

## 186 / financial / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold computes male clients among clients with weekly statements, while the prediction computes weekly-statement clients among male clients. Its numerator and denominator define the inverse percentage.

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
SELECT CAST(SUM(CAST(T1.gender = 'M' AS INT)) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(T1.client_id), 0) FROM client AS T1 INNER JOIN disp AS T2 ON T1.client_id = T2.client_id INNER JOIN account AS T3 ON T2.account_id = T3.account_id WHERE T3.frequency = 'POPLATEK TYDNE'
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
| 52.12765957446808 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 5.39647577092511 |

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

## 409 / card_games / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query requires an exact ruling-text match, while the prediction uses `LIKE '%...%'`, which also includes longer text containing that phrase. This broadens the matched rows and can explain the larger count.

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
SELECT COUNT(T1.id) FROM cards AS T1 INNER JOIN legalities AS T2 ON T1.uuid = T2.uuid INNER JOIN rulings AS T3 ON T1.uuid = T3.uuid WHERE T2.format = 'premodern' AND T3.text = 'This is a triggered mana ability.' AND T1.side IS NULL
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query divides the count of textless cards with normal layout by the count of all cards and multiplies by 100. The prediction filters to normal-layout cards first, so its denominator is only those cards, and it also omits the percentage scaling.

Question:

```text
What proportion of cards do not have a text box with a normal layout?
```

Evidence:

```text
do not have a text box refers to isTextless = 1; proportion refers to DIVIDE(COUNT(Textless = 1 and layout = 'normal'),COUNT(*))*100
```

Gold SQL:

```sql
SELECT CAST(SUM(CASE WHEN istextless = 1 AND layout = 'normal' THEN 1 ELSE 0 END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(*), 0) FROM cards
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

## 587 / codebase_community / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query gets the post comment from `comments.text`, while the prediction selects `posthistory.comment`. This reads a different table and column than the question requires.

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
SELECT AVG(T2.viewcount), T2.title, T1.text FROM comments AS T1 INNER JOIN posts AS T2 ON T2.id = T1.postid WHERE T2.tags = '<humor>' GROUP BY T2.title, T1.text
```

Predicted SQL:

```sql
SELECT AVG(T1.viewcount), T1.title, T2.comment FROM posts AS T1 INNER JOIN posthistory AS T2 ON T1.id = T2.postid WHERE T1.tags LIKE '%<humor>%' GROUP BY T1.title, T2.comment
```

Result diff:

Gold 9 rows, predicted 12 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 9 rows):

| avg | title | text |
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold calculates the difference between each year's percentage of all Student badges, using total badge count as the denominator for both. The prediction instead calculates the relative change from the 2010 count, dividing the count difference by the 2010 count.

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
SELECT CAST(SUM(CASE WHEN TO_CHAR(CAST(date AS TIMESTAMP), 'YYYY') = '2010' THEN 1 ELSE 0 END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(id), 0) - CAST(SUM(CASE WHEN TO_CHAR(CAST(date AS TIMESTAMP), 'YYYY') = '2011' THEN 1 ELSE 0 END) AS DOUBLE PRECISION) * 100 / NULLIF(COUNT(id), 0) FROM badges WHERE name = 'Student'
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

Label: `gold_label_suspect` (classifier, gpt-6-luna): The prediction counts posts owned by the Community user and checks their tag list, matching the question. The gold query instead counts rows reached through `posthistory.userid` and `tags.excerptpostid`, which does not reliably measure posts posted by Community.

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

## 937 / formula_1 / simple

Label: `wrong_filter_value` (classifier, gpt-6-luna): The prediction filters for `T2.name = 'Australian Grand Prix'`, while the gold query uses `ra.name = 'Chinese Grand Prix'`. The race-name literal is the first difference causing the mismatch.

Question:

```text
What's the finish time for the driver who ranked second in 2008's AustChineseralian Grand Prix?
```

Evidence:

```text
finish time refers to time; Chinese Grand Prix refers to races.name = 'Chinese Grand Prix';
```

Gold SQL:

```sql
SELECT r.time FROM results AS r JOIN races AS ra ON r.raceid = ra.raceid WHERE ra.year = 2008 AND ra.name = 'Chinese Grand Prix' AND r.position = 2
```

Predicted SQL:

```sql
SELECT T1.time FROM results AS T1 INNER JOIN races AS T2 ON T1.raceid = T2.raceid WHERE T2.year = 2008 AND T2.name = 'Australian Grand Prix' AND T1.position = 2
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| time |
|---|
| +14.925 |

Predicted (first 0 of 0 rows):

| time |
|---|

## 950 / formula_1 / simple

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The question and evidence specify constructorStandings, but the prediction filters constructorResults instead. This changes which constructor points are checked and produces a different set of names.

Question:

```text
Please list the constructor names with 0 points at race 291.
```

Evidence:

```text
race at 291 refers to raceID = 291; constructor refers to constructorStandings
```

Gold SQL:

```sql
SELECT T2.name FROM constructorstandings AS T1 INNER JOIN constructors AS T2 ON T1.constructorid = T2.constructorid WHERE T1.points = 0 AND T1.raceid = 291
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

## 1028 / european_football_2 / challenging

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query filters for season '2009/2010', while the prediction uses '2010/2011'. This different season filter changes which teams are counted.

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
SELECT T2.team_long_name FROM match AS T1 INNER JOIN team AS T2 ON T1.away_team_api_id = T2.team_api_id INNER JOIN league AS T3 ON T1.league_id = T3.id WHERE T3.name = 'Scotland Premier League' AND T1.season = '2010/2011' AND T1.away_team_goal > T1.home_team_goal GROUP BY T2.team_api_id, T2.team_long_name ORDER BY COUNT(T1.id) DESC NULLS LAST LIMIT 1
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

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every league tied for the maximum match count, while the prediction orders counts and applies LIMIT 1, arbitrarily returning only one league.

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
SELECT T1.name, COUNT(T2.id) AS c1 FROM league AS T1 INNER JOIN match AS T2 ON T1.id = T2.league_id GROUP BY T1.id, T1.name ORDER BY c1 DESC NULLS LAST LIMIT 1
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

## 1122 / european_football_2 / simple

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query selects players whose overall_rating equals the maximum overall_rating. The prediction instead ranks by strength and takes the top row, so it uses the wrong ranking criterion.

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
SELECT DISTINCT t1.player_name FROM player AS t1 INNER JOIN player_attributes AS t2 ON t1.player_api_id = t2.player_api_id WHERE t2.overall_rating = (SELECT MAX(overall_rating) FROM player_attributes)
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

## 1179 / thrombosis_prediction / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query identifies the patient from the `patient` table using `diagnosis = 'SLE'` and `description = '1994-02-19'`. The prediction instead filters `examination` rows on diagnosis and an examination date, omitting the required patient description.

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
SELECT "aCL IgM" FROM examination WHERE id IN (SELECT id FROM patient WHERE diagnosis = 'SLE' AND description = '1994-02-19') AND "Examination Date" = '1993-11-12'
```

Predicted SQL:

```sql
SELECT T2."aCL IgG", T2."aCL IgM", T2."aCL IgA" FROM examination AS T1 INNER JOIN examination AS T2 ON T1.id = T2.id WHERE T1.diagnosis = 'SLE' AND T1."Examination Date" = '1994-02-19' AND T2."Examination Date" = '1993-11-12'
```

Result diff:

Gold 1 rows, predicted 0 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 1 of 1 rows):

| aCL IgM |
|---|
| 4.1 |

Predicted (first 0 of 0 rows):

| aCL IgG | aCL IgM | aCL IgA |
|---|---|---|

## 1187 / thrombosis_prediction / moderate

Label: `wrong_table_or_column` (classifier, gpt-6-luna): The gold query applies the date range to `laboratory.date`, while the prediction uses `examination."Examination Date"`. That different date column changes which patient IDs qualify.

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

## 1265 / thrombosis_prediction / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold filters RNP values as `'negative'` or `'0'`, while the prediction filters for `'-'` and `'+' \|\| '-'` (which SQLite evaluates to `'+-'`). The differing literals yield a count of 0 instead of 35.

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
SELECT COUNT(DISTINCT T1.id) FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE (T2.rnp = 'negative' OR T2.rnp = '0') AND T1.admission = '+'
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
| 35 |

Predicted (first 1 of 1 rows):

| count |
|---|
| 0 |

## 1376 / student_club / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query returns every closed event tied for the maximum spend-to-budget ratio. The prediction uses `ORDER BY ... LIMIT 1`, so it returns only one event and drops the ties.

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
SELECT T1.event_name FROM event AS T1 INNER JOIN budget AS T2 ON T1.event_id = T2.link_to_event WHERE T1.status = 'Closed' GROUP BY T1.event_id, T1.event_name ORDER BY CAST(SUM(T2.spent) AS REAL) / NULLIF(SUM(T2.amount), 0) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 3 rows, predicted 1 rows. Within the previews: 2 rows only in gold, 0 only in predicted.

Gold (first 3 of 3 rows):

| event_name |
|---|
| Officers meeting - October |
| Officers meeting - November |
| Officers meeting - September |

Predicted (first 1 of 1 rows):

| event_name |
|---|
| Officers meeting - October |

## 1480 / debit_card_specializing / moderate

Label: `extra_or_missing_output_columns` (classifier, gpt-6-luna): Both queries aggregate consumption by month within 2013, but the gold query returns the two-character month substring while the prediction returns the full YYYYMM date.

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
SELECT SUBSTRING(T2.date FROM 5 FOR 2) FROM customers AS T1 INNER JOIN yearmonth AS T2 ON T1.customerid = T2.customerid WHERE SUBSTRING(T2.date FROM 1 FOR 4) = '2013' AND T1.segment = 'SME' GROUP BY SUBSTRING(T2.date FROM 5 FOR 2) ORDER BY SUM(T2.consumption) DESC NULLS LAST LIMIT 1
```

Predicted SQL:

```sql
SELECT T1.date FROM yearmonth AS T1 INNER JOIN customers AS T2 ON T1.customerid = T2.customerid WHERE T2.segment = 'SME' AND SUBSTR(T1.date, 1, 4) = '2013' GROUP BY T1.date ORDER BY SUM(T1.consumption) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| substring |
|---|
| 04 |

Predicted (first 1 of 1 rows):

| date |
|---|
| 201304 |

## 1533 / debit_card_specializing / moderate

Label: `wrong_filter_value` (classifier, gpt-6-luna): The gold query filters on unit price, `price / amount > 29.00`, while the prediction uses total `price > 29.00`. The prediction also adds `DISTINCT`, but the unit-price filter is the first difference to fix.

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
SELECT T2.consumption FROM transactions_1k AS T1 INNER JOIN yearmonth AS T2 ON T1.customerid = T2.customerid WHERE T1.price / NULLIF(T1.amount, 0) > 29.00 AND T1.productid = 5 AND T2.date = '201208'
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
