# Failures: best on bird_minidev_pg / dev

4 of 10 questions failed. Evidence on, git `2712f913b7dd33ba155be3a771257c97b25529d9`, complete: 10 questions.

## 751 / superhero / moderate

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The predicted query adds DISTINCT, while the gold query does not, so duplicate power names are treated differently. The queries otherwise use the same tables, joins, and male-gender filter.

Gold label suspect: yes.

Question:

```text
List down at least five superpowers of male superheroes.
```

Evidence:

```text
male refers to gender = 'Male'; superpowers refers to power_name;
```

Gold SQL:

```sql
SELECT T3.power_name FROM superhero AS T1 INNER JOIN hero_power AS T2 ON T1.id = T2.hero_id INNER JOIN superpower AS T3 ON T3.id = T2.power_id INNER JOIN gender AS T4 ON T4.id = T1.gender_id WHERE T4.gender = 'Male' LIMIT 5
```

Predicted SQL:

```sql
SELECT DISTINCT T4.power_name FROM superhero AS T1 INNER JOIN gender AS T2 ON T1.gender_id = T2.id INNER JOIN hero_power AS T3 ON T1.id = T3.hero_id INNER JOIN superpower AS T4 ON T3.power_id = T4.id WHERE T2.gender = 'Male' LIMIT 5
```

Result diff:

Gold 5 rows, predicted 5 rows. Within the previews: 5 rows only in gold, 5 only in predicted.

Gold (first 5 of 5 rows):

| power_name |
|---|
| Agility |
| Super Strength |
| Stamina |
| Super Speed |
| Accelerated Healing |

Predicted (first 5 of 5 rows):

| power_name |
|---|
| Phasing |
| Energy Beams |
| Thirstokinesis |
| Fire Resistance |
| Spatial Awareness |

## 1037 / european_football_2 / challenging

Label: `wrong_join_path` (classifier, gpt-6-luna): The gold query joins Player to Player_Attributes on `player_api_id`, while the prediction joins on `player_fifa_api_id`. That changes which attribute rows match and thus the percentage.

Gold label suspect: yes.

Question:

```text
Calculate the percentage of players who prefer left foot, who were born between 1987 and 1992.
```

Evidence:

```text
players who prefer left foot refers to preferred_foot = 'left'; percentage of players who prefer left foot = DIVIDE(MULTIPLY((SUM(preferred_foot = 'left'), 100)), COUNT(player_fifa_api_id)); born between 1987 and 1992 refers to YEAR(birthday) BETWEEN '1987' AND '1992';
```

Gold SQL:

```sql
SELECT CAST(COUNT(CASE WHEN t2.preferred_foot = 'left' THEN t1.id ELSE NULL END) AS REAL) * 100 / NULLIF(COUNT(t1.id), 0) AS percent FROM Player AS t1 INNER JOIN Player_Attributes AS t2 ON t1.player_api_id = t2.player_api_id WHERE SUBSTR(t1.birthday, 1, 4) BETWEEN '1987' AND '1992'
```

Predicted SQL:

```sql
SELECT CAST(SUM(CASE WHEN T2.preferred_foot = 'left' THEN 1 ELSE 0 END) AS REAL) * 100 / NULLIF(COUNT(T2.player_fifa_api_id), 0) FROM player AS T1 INNER JOIN player_attributes AS T2 ON T1.player_fifa_api_id = T2.player_fifa_api_id WHERE EXTRACT(YEAR FROM CAST(T1.birthday AS TIMESTAMP)) BETWEEN 1987 AND 1992
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| percent |
|---|
| 24.56690504416995 |

Predicted (first 1 of 1 rows):

| ?column? |
|---|
| 24.561269355763717 |

## 1239 / thrombosis_prediction / challenging

Label: `wrong_aggregation_or_grouping` (classifier, gpt-6-luna): The gold query requires at least two qualifying examinations (`HAVING COUNT(ID) >= 2`), while the prediction uses `HAVING COUNT(T2.id) > 2`, excluding patients with exactly two.

Question:

```text
Name the ID and age of patient with two or more laboratory examinations which show their hematoclit level exceeded the normal range.
```

Evidence:

```text
age = SUBTRACT(year(current_timestamp), year(Birthday)); patient with two or more laboratory examinations refers to COUNT(ID) > 2; hematoclit level exceeded the normal range refers to HCT > = 52;
```

Gold SQL:

```sql
SELECT DISTINCT T1.ID, EXTRACT(YEAR FROM CURRENT_TIMESTAMP) - EXTRACT(YEAR FROM T1.Birthday) AS Age FROM Patient AS T1 INNER JOIN Laboratory AS T2 ON T1.ID = T2.ID WHERE T1.ID IN (SELECT ID FROM Laboratory WHERE HCT >= 52 GROUP BY ID HAVING COUNT(ID) >= 2)
```

Predicted SQL:

```sql
SELECT T1.id, EXTRACT(YEAR FROM CURRENT_TIMESTAMP) - EXTRACT(YEAR FROM T1.birthday) AS c1 FROM patient AS T1 INNER JOIN laboratory AS T2 ON T1.id = T2.id WHERE T2.hct >= 52 GROUP BY T1.id, T1.birthday HAVING COUNT(T2.id) > 2
```

Result diff:

Gold 3 rows, predicted 2 rows. Within the previews: 1 rows only in gold, 0 only in predicted.

Gold (first 3 of 3 rows):

| id | age |
|---|---|
| 2307640 | 73 |
| 3182521 | 74 |
| 4007151 | 58 |

Predicted (first 2 of 2 rows):

| id | c1 |
|---|---|
| 2307640 | 73 |
| 4007151 | 58 |

## 1531 / debit_card_specializing / moderate

Label: `gold_label_suspect` (classifier, gpt-6-luna): The evidence defines the average as total price divided by total amount, but the gold SQL uses `SUM(Price / Amount)`. The prediction uses the evidence’s ratio of sums, so the gold calculation contradicts the stated definition.

Question:

```text
Who is the top spending customer and how much is the average price per single item purchased by this customer? What currency was being used?
```

Evidence:

```text
average price per single item = Total(price) / Total(amount)
```

Gold SQL:

```sql
SELECT T2.CustomerID, SUM(T2.Price / NULLIF(T2.Amount, 0)), T1.Currency FROM customers AS T1 INNER JOIN transactions_1k AS T2 ON T1.CustomerID = T2.CustomerID WHERE T2.CustomerID = (SELECT CustomerID FROM yearmonth ORDER BY Consumption DESC NULLS LAST LIMIT 1) GROUP BY T2.CustomerID, T1.Currency
```

Predicted SQL:

```sql
SELECT T1.customerid, SUM(T1.price) / NULLIF(SUM(T1.amount), 0) AS c1, T2.currency FROM transactions_1k AS T1 INNER JOIN customers AS T2 ON T1.customerid = T2.customerid GROUP BY T1.customerid, T2.currency ORDER BY SUM(T1.amount * T1.price) DESC NULLS LAST LIMIT 1
```

Result diff:

Gold 1 rows, predicted 1 rows. Within the previews: 1 rows only in gold, 1 only in predicted.

Gold (first 1 of 1 rows):

| customerid | sum | currency |
|---|---|---|
| 12459 | 203.85607635517042 | CZK |

Predicted (first 1 of 1 rows):

| customerid | c1 | currency |
|---|---|---|
| 13665 | 21.827614524147727 | CZK |
