"""Layer 2 on PostgreSQL (`ValidationConfig.dialect=Engine.POSTGRES`): what the PostgreSQL grammar
emits is accepted, and every PostgreSQL-specific rule and differential is rejected."""

from __future__ import annotations

import pytest
from safety_fixture import POLICY
from sqlglot import exp

from text2sql.catalog.schema import Column, DatabaseSchema, Table
from text2sql.config import Engine, QueryMode
from text2sql.grammar.conventions import (
    AGGREGATES,
    PG_SCALAR_FUNCTIONS,
    PG_TWO_ARGUMENT_FUNCTIONS,
)
from text2sql.safety import (
    PG_ALLOWED_FUNCTIONS,
    PgRule,
    Rule,
    ValidationConfig,
    ValidationError,
    validate_sql,
)
from text2sql.safety.parsing import parse_sql
from text2sql.safety.validator import _Validator

PG = Engine.POSTGRES
BENCH = ValidationConfig(QueryMode.BENCHMARK, dialect=PG)
PROD = ValidationConfig(QueryMode.PRODUCTION, max_rows=100, dialect=PG)
TENANT = ValidationConfig(QueryMode.TENANT, max_rows=100, scope=POLICY, dialect=PG)

LAB = DatabaseSchema(
    db_id="thrombosis_prediction",
    tables=(
        Table(
            name="laboratory",
            columns=(Column("id", "bigint"), Column("Examination Date", "date"), Column("T-BIL")),
        ),
        Table(name="pg_stats_copy", columns=(Column("n", "bigint"),)),
    ),
)


def rejection(sql: str, schema: DatabaseSchema, config: ValidationConfig) -> ValidationError:
    with pytest.raises(ValidationError) as info:
        validate_sql(sql, schema, config)
    return info.value


ACCEPTED = [
    "SELECT name FROM accounts LIMIT 5",
    "SELECT T1.name, T2.title FROM accounts AS T1 JOIN deals AS T2 ON T2.account_id = T1.id "
    "LEFT JOIN plans AS T3 ON T3.id = T1.plan_id LIMIT 5",
    "SELECT name FROM accounts WHERE name ILIKE 'a%' AND NOT name ILIKE '%x' "
    "AND name NOT ILIKE 'b%' LIMIT 5",
    "SELECT CAST(amount AS REAL), CAST(amount AS DOUBLE PRECISION), CAST(amount AS INTEGER), "
    "CAST(amount AS NUMERIC), CAST(amount AS TEXT), amount::numeric, amount::int4 FROM deals "
    "LIMIT 5",
    "SELECT CAST(created_at AS DATE), CAST(created_at AS TIMESTAMP) + INTERVAL '1 day', "
    "INTERVAL '2' DAY, DATE '2020-01-01', CAST('1 month' AS INTERVAL) FROM deals LIMIT 5",
    "SELECT EXTRACT(YEAR FROM CAST(created_at AS DATE)), EXTRACT(EPOCH FROM CURRENT_TIMESTAMP), "
    "DATE_TRUNC('month', CAST(created_at AS TIMESTAMP)), TO_CHAR(CAST(created_at AS DATE), "
    "'YYYY'), AGE(CURRENT_DATE, CAST(created_at AS DATE)) FROM deals LIMIT 5",
    "SELECT title FROM deals ORDER BY amount DESC NULLS LAST, title NULLS FIRST LIMIT 5",
    "SELECT title || ' (' || stage || ')', TRUE, FALSE, CURRENT_DATE, CURRENT_TIMESTAMP "
    "FROM deals LIMIT 5",
    "SELECT LEFT(title, 2), RIGHT(title, 2), SPLIT_PART(title, ' ', 1), STRPOS(title, 'a'), "
    "SUBSTR(title, 1, 3), REPLACE(title, 'a', 'b'), LENGTH(title), UPPER(title), LOWER(title), "
    "TRIM(title), ROUND(AVG(amount), 2), ABS(-1), COALESCE(stage, 'x'), NULLIF(stage, 'open'), "
    "COUNT(DISTINCT stage), SUM(amount), MIN(amount), MAX(amount) FROM deals "
    "GROUP BY title, stage LIMIT 5",
    "SELECT CASE WHEN amount > 100 THEN 'big' ELSE 'small' END, "
    "CASE stage WHEN 'won' THEN 1 ELSE 0 END FROM deals LIMIT 5",
    "WITH cte1 AS (SELECT account_id, SUM(amount) AS c1 FROM deals GROUP BY account_id) "
    "SELECT T1.name, T2.c1 FROM accounts AS T1 JOIN cte1 AS T2 ON T2.account_id = T1.id LIMIT 5",
    "SELECT name FROM accounts UNION SELECT title FROM deals ORDER BY name LIMIT 5",
    "SELECT title FROM deals WHERE amount > (SELECT AVG(amount) FROM deals) LIMIT 5 OFFSET 10",
    'SELECT "lower"(title), "deals"."title" FROM "deals" LIMIT 5',
    "SELECT Name FROM ACCOUNTS LIMIT 5",
    "SELECT name FROM accounts WHERE name = 'it''s -- not /* a comment */' LIMIT 5",
    "SELECT COUNT(*) FROM deals LIMIT 1",
]


@pytest.mark.parametrize("sql", ACCEPTED)
def test_accepts_what_the_postgres_grammar_emits(sql: str, visible_schema: DatabaseSchema) -> None:
    for config in (BENCH, PROD, TENANT):
        assert isinstance(validate_sql(sql, visible_schema, config), exp.Query)


def test_identifiers_resolve_as_postgres_folds_them() -> None:
    accepted = (
        'SELECT "Examination Date", "T-BIL", ID, T1.Id FROM Laboratory AS t1',
        'SELECT T1."Examination Date" FROM laboratory AS T1 ORDER BY T1."T-BIL" LIMIT 1',
    )
    for sql in accepted:
        validate_sql(sql, LAB, BENCH)
    unknown = (
        ('SELECT "ID" FROM laboratory', Rule.UNKNOWN_COLUMN),
        ('SELECT "examination date" FROM laboratory', Rule.UNKNOWN_COLUMN),
        ('SELECT id FROM "Laboratory"', Rule.UNKNOWN_TABLE),
        ('SELECT T1.id FROM laboratory AS "T1"', Rule.UNKNOWN_COLUMN),
    )
    for sql, rule in unknown:
        assert rejection(sql, LAB, BENCH).rule == rule, sql
    # SQLite compares names case-insensitively, so the same text resolves there.
    validate_sql('SELECT "ID" FROM laboratory', LAB, ValidationConfig(QueryMode.BENCHMARK))


def test_the_returned_tree_has_postgres_folded_identifiers(visible_schema: DatabaseSchema) -> None:
    tree = validate_sql('SELECT Stage, "deals"."title" FROM Deals LIMIT 5', visible_schema, PROD)
    assert tree.sql(dialect="postgres") == 'SELECT stage, "deals"."title" FROM deals LIMIT 5'


T = TENANT
B = BENCH
# fmt: off
REJECTED = [
    # statement kinds that are not a SELECT, each with its own rule
    ("COPY deals TO STDOUT", T, PgRule.COPY),
    ("COPY (SELECT 1) TO PROGRAM 'id'", T, PgRule.COPY),
    ("LOCK TABLE deals", T, PgRule.LOCK),
    ("LOCK deals IN ACCESS EXCLUSIVE MODE", T, PgRule.LOCK),
    ("SET search_path = public", T, PgRule.SESSION_SETTING),
    ("SET LOCAL statement_timeout = 0", T, PgRule.SESSION_SETTING),
    ("SET SESSION app.tenant_id = '1'", T, PgRule.SESSION_SETTING),
    ("SET TIME ZONE 'UTC'", T, PgRule.SESSION_SETTING),
    ("RESET ALL", T, PgRule.SESSION_SETTING),
    ("RESET", T, PgRule.SESSION_SETTING),
    ("SET ROLE postgres", T, PgRule.ROLE_CHANGE),
    ("set local role postgres", T, PgRule.ROLE_CHANGE),
    ("SET SESSION AUTHORIZATION postgres", T, PgRule.ROLE_CHANGE),
    ("RESET ROLE", T, PgRule.ROLE_CHANGE),
    ("RESET SESSION AUTHORIZATION", T, PgRule.ROLE_CHANGE),
    ("DELETE FROM deals", T, Rule.NOT_SELECT),
    ("EXPLAIN SELECT 1", T, Rule.NOT_SELECT),
    ("TABLE deals", T, Rule.NOT_SELECT),
    ("VALUES (1)", T, Rule.NOT_SELECT),
    ("BEGIN", T, Rule.NOT_SELECT),
    ("DISCARD ALL", T, Rule.NOT_SELECT),
    # data-modifying CTEs, SELECT INTO, locking clauses
    ("WITH d AS (DELETE FROM deals RETURNING id) SELECT id FROM d LIMIT 5", T,
     PgRule.DATA_MODIFYING_CTE),
    ("WITH d AS (UPDATE deals SET amount = 0 RETURNING id) SELECT id FROM d LIMIT 5", T,
     PgRule.DATA_MODIFYING_CTE),
    ("WITH d AS (INSERT INTO plans VALUES (9, 'x', 1) RETURNING id) SELECT id FROM d LIMIT 5", T,
     PgRule.DATA_MODIFYING_CTE),
    ("WITH m AS (MERGE INTO plans AS p USING plans AS q ON p.id = q.id WHEN MATCHED THEN DELETE "
     "RETURNING p.id) SELECT 1 LIMIT 1", B, PgRule.DATA_MODIFYING_CTE),
    ("SELECT name INTO stolen FROM accounts LIMIT 5", T, PgRule.SELECT_INTO),
    ("SELECT name INTO TEMP stolen FROM accounts LIMIT 5", T, PgRule.SELECT_INTO),
    ("SELECT name FROM accounts LIMIT 5 FOR UPDATE", T, PgRule.LOCKING_CLAUSE),
    ("SELECT name FROM accounts LIMIT 5 FOR NO KEY UPDATE", T, PgRule.LOCKING_CLAUSE),
    ("SELECT name FROM accounts LIMIT 5 FOR SHARE", T, PgRule.LOCKING_CLAUSE),
    ("SELECT name FROM accounts LIMIT 5 FOR KEY SHARE SKIP LOCKED", T, PgRule.LOCKING_CLAUSE),
    # denied functions, however they are written
    ("SELECT pg_sleep(1) FROM plans LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT PG_SLEEP (1) FROM plans LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ('SELECT "pg_sleep"(1) FROM plans LIMIT 1', T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_catalog.pg_sleep(1) FROM plans LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_read_file('/etc/passwd') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_read_binary_file('/etc/passwd') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_ls_dir('.') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_stat_file('x') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT lo_import('/etc/passwd') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT dblink('host=x', 'select 1') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT current_setting('app.tenant_id') LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT set_config('app.tenant_id', '1', true) LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_terminate_backend(1) LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_cancel_backend(1) LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT txid_current() LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT pg_advisory_lock(1) LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT query_to_xml('select * from users', true, true, '') LIMIT 1", T,
     PgRule.FUNCTION_DENIED),
    ("SELECT generate_series(1, 1000000000) LIMIT 1", T, PgRule.FUNCTION_DENIED),
    ("SELECT g FROM generate_series(1, 10) AS g", B, PgRule.FUNCTION_DENIED),
    ("SELECT unnest(ARRAY[1, 2])", B, PgRule.FUNCTION_DENIED),
    ("SELECT version()", B, PgRule.FUNCTION_DENIED),
    ("SELECT nextval('s')", B, PgRule.FUNCTION_DENIED),
    # functions outside the allowlist, written as calls, dedicated forms or call forms of clocks
    ("SELECT md5(title) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ('SELECT "md5"(title) FROM deals LIMIT 5', T, Rule.FUNCTION_NOT_ALLOWED),
    ('SELECT "COUNT"(*) FROM deals LIMIT 5', T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT repeat(title, 1000) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT NOW() FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT CURRENT_TIMESTAMP(3) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT DATE_PART('year', CAST(created_at AS DATE)) FROM deals LIMIT 5", T,
     Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT POSITION('a' IN title) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT SUBSTRING(title FROM 1 FOR 2) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT IIF(amount > 1, 1, 0) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    ("SELECT STRFTIME('%Y', created_at) FROM deals LIMIT 5", T, Rule.FUNCTION_NOT_ALLOWED),
    # constructs outside the allowlist
    ("SELECT DISTINCT ON (stage) stage, title FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT T1.name FROM accounts AS T1, LATERAL (SELECT 1) AS T2 LIMIT 5", T,
     Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT ROW_NUMBER() OVER (ORDER BY amount) FROM deals LIMIT 5", T,
     Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title FROM deals WHERE title ~ 'a' LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title FROM deals WHERE title SIMILAR TO 'a' LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT amount ^ 2 FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT amount # 2 FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT ARRAY[1, 2] LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title -> 'x' FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title ->> 'x' FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title FROM deals WHERE title @> 'x' LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title FROM deals WHERE title IS DISTINCT FROM stage LIMIT 5", T,
     Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT LOCALTIMESTAMP FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT CURRENT_USER FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT title COLLATE \"C\" FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT CAST(created_at AS TIMESTAMP) AT TIME ZONE 'UTC' FROM deals LIMIT 5", T,
     Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT INTERVAL '1' YEAR TO MONTH LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT CAST(amount AS BIGINT) FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT amount::numeric(10, 2) FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT CAST(amount AS INTEGER[]) FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT CAST(created_at AS TIMESTAMPTZ) FROM deals LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT 'pg_class'::regclass LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT name FROM ONLY accounts LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT name FROM accounts* LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ('SELECT T1.name FROM "accounts" * AS T1 LIMIT 5', T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT name FROM accounts TABLESAMPLE SYSTEM (50) LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT u FROM upper('x') AS u LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT x FROM (TABLE deals) AS t LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT (TABLE deals) LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT name FROM accounts FETCH FIRST 5 ROWS ONLY", B, Rule.FORBIDDEN_CONSTRUCT),
    ("WITH RECURSIVE cte1(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM cte1) SELECT n FROM cte1",
     B, Rule.INVALID_CTE),
    ("WITH pg_class AS (SELECT 1 AS n) SELECT n FROM pg_class", B, Rule.INVALID_CTE),
    # token forms sqlglot and PostgreSQL read differently
    ("SELECT E'a\\'b' LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT U&'d\\0061t' LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT $$x$$ LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT $tag$x$tag$ LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT B'101' LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT X'1F' LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT 0x10 LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT N'x' LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT name FROM accounts WHERE name = 'a\\' LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT 1_000 LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    ("SELECT 0o17 LIMIT 1", T, Rule.FORBIDDEN_CONSTRUCT),
    (f"SELECT name AS {'c' * 64} FROM accounts LIMIT 5", T, Rule.FORBIDDEN_CONSTRUCT),
    (f'SELECT name AS "{"c" * 64}" FROM accounts LIMIT 5', T, Rule.FORBIDDEN_CONSTRUCT),
    ('SELECT U&"d\\0061t" FROM accounts LIMIT 5', T, Rule.FORBIDDEN_CONSTRUCT),
    # catalogs and schemas
    ("SELECT relname FROM pg_class LIMIT 1", T, Rule.SYSTEM_TABLE),
    ("SELECT relname FROM pg_catalog.pg_class LIMIT 1", T, Rule.SYSTEM_TABLE),
    ("SELECT usename FROM pg_user LIMIT 1", T, Rule.SYSTEM_TABLE),
    ("SELECT table_name FROM information_schema.tables LIMIT 1", T, Rule.SYSTEM_TABLE),
    ("SELECT x FROM pg_temp_3.stash LIMIT 1", T, Rule.SYSTEM_TABLE),
    ("SELECT name FROM crm.accounts LIMIT 5", T, Rule.SCHEMA_QUALIFIER),
    ("SELECT crm.upper(name) FROM accounts LIMIT 5", T, Rule.SCHEMA_QUALIFIER),
    ("SELECT name FROM nope LIMIT 5", T, Rule.UNKNOWN_TABLE),
    # placeholders, identity, size
    ("SELECT name FROM accounts WHERE id = $1 LIMIT 5", T, Rule.PLACEHOLDER),
    ("SELECT name FROM accounts WHERE id = :tenant_id LIMIT 5", T, Rule.PLACEHOLDER),
    ("SELECT name FROM accounts WHERE id = ? LIMIT 5", T, Rule.PLACEHOLDER),
    ("SELECT name FROM accounts WHERE tenant_id = 2 LIMIT 5", T, Rule.HIDDEN_COLUMN),
    ('SELECT "PASSWORD_HASH" FROM users LIMIT 5', T, Rule.HIDDEN_COLUMN),
    ("SELECT * FROM deals LIMIT 5", T, Rule.STAR_IN_TENANT_MODE),
    ("SELECT name FROM accounts LIMIT ALL", T, Rule.INVALID_LIMIT),
    ("SELECT name FROM accounts", T, Rule.MISSING_LIMIT),
    ("SELECT name FROM accounts LIMIT 5000", T, Rule.LIMIT_TOO_LARGE),
    ("SELECT name FROM accounts LIMIT 5; SELECT 1", T, Rule.MULTIPLE_STATEMENTS),
    ("SELECT name FROM accounts LIMIT 5 /* x */", T, Rule.COMMENT),
    ("SELECT n\u0430me FROM accounts LIMIT 5", T, Rule.NON_ASCII),
]
# fmt: on


@pytest.mark.parametrize(("sql", "config", "rule"), REJECTED)
def test_rejects_with_the_specific_rule(
    sql: str, config: ValidationConfig, rule: str, visible_schema: DatabaseSchema
) -> None:
    assert rejection(sql, visible_schema, config).rule == rule


def test_every_postgres_rule_has_a_rejection_example() -> None:
    assert {rule for _, _, rule in REJECTED} >= set(PgRule)


def test_catalog_relations_need_the_explicit_allowlist() -> None:
    sql = "SELECT n FROM pg_stats_copy"
    assert rejection(sql, LAB, BENCH).rule == Rule.SYSTEM_TABLE
    allowed = ValidationConfig(
        QueryMode.BENCHMARK, dialect=PG, catalog_relations=frozenset({"pg_stats_copy"})
    )
    validate_sql(sql, LAB, allowed)


def test_the_function_allowlist_can_be_changed(visible_schema: DatabaseSchema) -> None:
    no_age = ValidationConfig(
        QueryMode.PRODUCTION, dialect=PG, functions=PG_ALLOWED_FUNCTIONS - {"AGE"}
    )
    sql = "SELECT AGE(CURRENT_DATE, CAST(created_at AS DATE)) FROM deals LIMIT 5"
    assert rejection(sql, visible_schema, no_age).rule == Rule.FUNCTION_NOT_ALLOWED
    no_cast = ValidationConfig(
        QueryMode.PRODUCTION, dialect=PG, functions=PG_ALLOWED_FUNCTIONS - {"CAST"}
    )
    assert rejection("SELECT CAST(1 AS TEXT) LIMIT 1", visible_schema, no_cast).rule == (
        Rule.FUNCTION_NOT_ALLOWED
    )
    with_now = ValidationConfig(
        QueryMode.PRODUCTION, dialect=PG, functions=PG_ALLOWED_FUNCTIONS | {"NOW"}
    )
    validate_sql("SELECT NOW() FROM deals LIMIT 5", visible_schema, with_now)


def test_a_name_unit_anywhere_else_is_forbidden(visible_schema: DatabaseSchema) -> None:
    """sqlglot builds a bare word (Var) for EXTRACT's field and INTERVAL / DATE_TRUNC units; any
    other Var is not allowed (none of the forms tried reaches the check through parsing)."""
    sql = "SELECT 1 LIMIT 1"
    parsed = parse_sql(sql, PG)
    validator = _Validator(sql, parsed.tokens, visible_schema, TENANT)
    tree = exp.Select(expressions=[exp.Var(this="ALL")])
    with pytest.raises(ValidationError) as info:
        validator._check_node(tree.expressions[0])
    assert info.value.rule == Rule.FORBIDDEN_CONSTRUCT


def test_sqlite_dialect_is_unchanged_for_postgres_only_forms(
    visible_schema: DatabaseSchema,
) -> None:
    """The PostgreSQL rules never fire for SQLite: its own rules (or acceptance) apply."""
    sqlite = ValidationConfig(QueryMode.TENANT, max_rows=100, scope=POLICY)
    assert rejection("SET ROLE postgres", visible_schema, sqlite).rule == Rule.NOT_SELECT
    assert rejection("SELECT pg_sleep(1) LIMIT 1", visible_schema, sqlite).rule == (
        Rule.FUNCTION_NOT_ALLOWED
    )
    validate_sql("SELECT IIF(amount > 1, 1, 0) FROM deals LIMIT 5", visible_schema, sqlite)


def test_every_function_the_postgres_grammar_emits_is_allowed() -> None:
    """The two layers keep separate lists (each assumes the other failed); they must agree."""
    emitted = {*AGGREGATES, *PG_SCALAR_FUNCTIONS, *PG_TWO_ARGUMENT_FUNCTIONS}
    emitted |= {"EXTRACT", "DATE_TRUNC", "CAST", "CASE"}
    assert emitted == PG_ALLOWED_FUNCTIONS
