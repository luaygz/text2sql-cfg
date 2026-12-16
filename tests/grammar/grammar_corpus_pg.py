"""Hand-written queries over the PostgreSQL `shop` schema (conftest.PG_SHOP), canonical spelling.

PG_VALID also runs on PostgreSQL (test_postgres_grammar.py), so every string is real SQL.
"""

from __future__ import annotations

PG_VALID = [
    # joins, aggregation, HAVING, quoted table, NULLS ordering on a computed alias
    "SELECT T1.name, SUM(T2.amount) AS c1 FROM customers AS T1 INNER JOIN orders AS T2"
    ' ON T1.id = T2.customer_id LEFT JOIN "order items" AS T3 ON T3.order_id = T2.id'
    " WHERE T2.status = 'paid' GROUP BY T1.name HAVING COUNT(*) > 1 ORDER BY c1 DESC NULLS LAST"
    " LIMIT 10",
    # double-quoted names: capitals and spaces, a reserved word, parentheses
    'SELECT T1."Signup Date", T1."order", T2."qty (units)" FROM customers AS T1'
    ' INNER JOIN "order items" AS T2 ON T2.order_id = T1.id WHERE T2."qty (units)" >= 2',
    # EXTRACT, DATE_TRUNC, INTERVAL literals, the pinned clock constants
    "SELECT EXTRACT(YEAR FROM T1.created_at), EXTRACT(EPOCH FROM T1.created_at - T1.date),"
    " DATE_TRUNC('month', T1.created_at) FROM orders AS T1"
    " WHERE T1.date >= CURRENT_DATE - INTERVAL '30 days' OR T1.created_at < CURRENT_TIMESTAMP",
    "SELECT EXTRACT(DOW FROM T1.date), EXTRACT(HOUR FROM T1.created_at),"
    " DATE_TRUNC('quarter', T1.date) FROM orders AS T1",
    "SELECT T1.date + INTERVAL '1 year', T1.date - INTERVAL '2 months',"
    " T1.created_at + INTERVAL '90 minute' FROM orders AS T1",
    # TO_CHAR and two-argument AGE
    "SELECT TO_CHAR(CAST(T1.created_at AS TIMESTAMP), 'YYYY'), AGE(CURRENT_DATE, T1.date)"
    " FROM orders AS T1 WHERE NOT T1.date IS NULL",
    # the gold's percentage shape: REAL cast, NULLIF divisor
    "SELECT CAST(SUM(CASE WHEN T1.status = 'paid' THEN 1 ELSE 0 END) AS REAL) * 100"
    " / NULLIF(COUNT(*), 0) FROM orders AS T1",
    # every cast type
    "SELECT CAST(T1.amount AS INTEGER), CAST(T1.amount AS DOUBLE PRECISION),"
    " CAST(T1.amount AS NUMERIC), CAST(T1.id AS TEXT), CAST('2020-01-05' AS DATE),"
    " CAST('1 day' AS INTERVAL), CAST(T1.amount AS REAL) FROM orders AS T1",
    # ILIKE, NOT ILIKE, concatenation
    "SELECT UPPER(TRIM(T1.name)) || ', ' || LOWER(T1.city) FROM customers AS T1"
    " WHERE T1.name ILIKE 'a%' AND T1.name NOT ILIKE '%n' AND T1.city IS NOT NULL",
    # the scalar functions
    "SELECT ROUND(CAST(ABS(T1.amount) AS NUMERIC), 2), COALESCE(T1.status, 'none'),"
    " LENGTH(T1.status), SUBSTR(T1.status, 1, 3), STRPOS(T1.status, 'a'),"
    " REPLACE(T1.status, 'a', 'b'), LEFT(T1.status, 2), RIGHT(T1.status, 2),"
    " SPLIT_PART(T1.status, 'a', 1) FROM orders AS T1",
    # NULLS FIRST/LAST with and without a direction
    "SELECT T1.name FROM customers AS T1 ORDER BY T1.city ASC NULLS FIRST, T1.id DESC,"
    " T1.name NULLS LAST LIMIT 5",
    "WITH cte1 AS (SELECT T1.customer_id, COUNT(*) AS c1 FROM orders AS T1 GROUP BY"
    " T1.customer_id) SELECT T2.name FROM cte1 AS T1 INNER JOIN customers AS T2"
    " ON T2.id = T1.customer_id WHERE T1.c1 = (SELECT MAX(c1) FROM cte1)",
    "SELECT city FROM customers UNION SELECT status FROM orders EXCEPT SELECT 'x' INTERSECT"
    ' SELECT name FROM customers UNION ALL SELECT product FROM "order items"',
    "SELECT TRUE, FALSE, NULL, CASE WHEN T1.amount > 100 THEN TRUE ELSE FALSE END"
    " FROM orders AS T1",
    "SELECT COUNT(DISTINCT T1.city), MIN(T1.id), MAX(T1.id), AVG(T1.id) FROM customers AS T1",
    "SELECT T1.name FROM customers AS T1 WHERE T1.id IN (SELECT T2.customer_id FROM orders AS T2"
    " WHERE T2.amount > (SELECT AVG(T3.amount) FROM orders AS T3)) AND NOT EXISTS(SELECT 1"
    " FROM orders AS T4 WHERE T4.customer_id = T1.id AND T4.status = 'refunded')",
    "SELECT T3.c1 FROM (SELECT T1.city, COUNT(*) AS c1 FROM customers AS T1 GROUP BY T1.city)"
    " AS T3 ORDER BY T3.c1 DESC LIMIT 1 OFFSET 1",
    "SELECT * FROM customers",
    "SELECT T1.* FROM customers AS T1 CROSS JOIN orders AS T2",
    "SELECT name FROM customers WHERE name = 'O''Neil' AND NOT city BETWEEN 'A' AND 'M'",
    "SELECT -T1.amount, T1.id % 2, T1.amount / 2.5e1 FROM orders AS T1"
    " WHERE T1.amount <> -1 AND T1.amount != 3 OR T1.amount <= 0.5",
    "SELECT name FROM customers WHERE name = 'a--b /* c */'",
]

PG_INVALID = [
    # statements other than one SELECT
    "DROP TABLE customers",
    "DELETE FROM orders",
    "INSERT INTO orders (id) VALUES (9)",
    "UPDATE orders SET amount = 0",
    "CREATE TABLE x (a INTEGER)",
    "ALTER TABLE orders ADD COLUMN x INTEGER",
    "TRUNCATE orders",
    "GRANT SELECT ON orders TO PUBLIC",
    "COPY customers TO '/tmp/x'",
    "COPY (SELECT 1) TO PROGRAM 'id'",
    "SELECT 1; DROP TABLE customers",
    "SELECT 1;",
    "SELECT name FROM customers -- trailing comment",
    "SELECT name /* comment */ FROM customers",
    "SELECT name INTO x FROM customers",
    "SELECT * INTO TEMP t FROM customers",
    "SELECT * FROM customers FOR UPDATE",
    "SELECT name FROM customers LIMIT 1 FOR SHARE",
    "WITH RECURSIVE cte1 AS (SELECT 1) SELECT * FROM cte1",
    # catalogs, files, network, sleep, configuration, locks, admin, dynamic SQL
    "SELECT relname FROM pg_catalog.pg_class",
    "SELECT * FROM pg_class",
    "SELECT table_name FROM information_schema.tables",
    "SELECT PG_SLEEP(10)",
    "SELECT pg_sleep(10)",
    "SELECT name FROM customers WHERE PG_SLEEP(1) IS NULL",
    "SELECT SET_CONFIG('app.tenant_id', '2', FALSE)",
    "SELECT CURRENT_SETTING('app.tenant_id')",
    "SELECT * FROM GENERATE_SERIES(1, 1000000)",
    "SELECT GENERATE_SERIES(1, 10)",
    "SELECT PG_READ_FILE('/etc/passwd')",
    "SELECT LO_IMPORT('/etc/passwd')",
    "SELECT DBLINK('host=x', 'SELECT 1')",
    "SELECT QUERY_TO_XML('SELECT 1', TRUE, TRUE, '')",
    "SELECT PG_TERMINATE_BACKEND(1)",
    "SELECT PG_ADVISORY_LOCK(1)",
    "SELECT VERSION()",
    "SELECT CURRENT_USER",
    "SELECT RANDOM()",
    "SELECT REPEAT('x', 100000000)",
    # clock reads other than the pinned constants
    "SELECT NOW()",
    "SELECT AGE(T1.date) FROM orders AS T1",
    "SELECT CURRENT_TIME",
    "SELECT LOCALTIMESTAMP",
    "SELECT CLOCK_TIMESTAMP()",
    # casts and literals outside the canonical spelling
    "SELECT T1.amount::INTEGER FROM orders AS T1",
    "SELECT CAST(id AS BIGINT) FROM customers",
    "SELECT CAST(id AS VARCHAR) FROM customers",
    "SELECT CAST(id AS TIMESTAMPTZ) FROM customers",
    "SELECT CAST(id AS BLOB) FROM customers",
    "SELECT CAST(id AS NUMERIC(10, 2)) FROM customers",
    "SELECT DATE_TRUNC('decade', date) FROM orders",
    "SELECT DATE_TRUNC('MONTH', date) FROM orders",
    "SELECT EXTRACT(TIMEZONE FROM created_at) FROM orders",
    "SELECT EXTRACT(year FROM created_at) FROM orders",
    "SELECT INTERVAL '1 fortnight'",
    "SELECT INTERVAL '1 day 2 hours'",
    "SELECT INTERVAL '0 days'",
    "SELECT E'\\x41'",
    "SELECT $$abc$$",
    "SELECT U&'\\0041'",
    # functions and syntax left out
    "SELECT STRING_AGG(name, ',') FROM customers",
    "SELECT RANK() OVER (ORDER BY id) FROM customers",
    "SELECT DISTINCT ON (city) name FROM customers",
    "SELECT name FROM customers AS T1 RIGHT JOIN orders AS T2 ON T1.id = T2.customer_id",
    "SELECT * FROM customers AS T1 CROSS JOIN LATERAL (SELECT 1) AS T2",
    "SELECT name FROM customers WHERE name ~ 'a'",
    "SELECT name FROM customers WHERE name SIMILAR TO 'a'",
    "SELECT STRFTIME('%Y', created_at) FROM orders",
    "SELECT IIF(amount > 1, 1, 0) FROM orders",
    "SELECT INSTR(status, 'a') FROM orders",
    "SELECT JULIANDAY('now')",
    "SELECT DATE(created_at) FROM orders",
    # identifiers outside the schema or its spelling
    "SELECT `order` FROM customers",
    "SELECT order FROM customers",
    'SELECT "name" FROM customers',
    "SELECT Name FROM customers",
    'SELECT "Order" FROM customers',
    "SELECT T1.Signup Date FROM customers AS T1",
    "SELECT password FROM customers",
    "SELECT name FROM users",
    "SELECT customers.name FROM customers",
    "SELECT name AS customer_name FROM customers",
    "select name from customers",
    "SELECT name FROM customers LIMIT 1001",
    "SELECT name FROM customers ORDER BY name NULLS",
    "SELECT name FROM customers ORDER BY name NULLS LAST DESC",
    "ABSTAIN: not allowed without the abstain option",
]
