"""Layer 4 on PostgreSQL: the guard ends in an `OFFSET 0` barrier, `verify_scope` requires exactly
that shape, and on a live copy without row-level security the rewrite alone keeps every other
tenant's rows (and values in error messages) away."""

from __future__ import annotations

import psycopg
import pytest
from pg_fixture import PgDatabase
from safety_fixture import POLICY

from text2sql.catalog.schema import DatabaseSchema
from text2sql.config import Engine
from text2sql.data.saas import canary_values, saas_scope_policy
from text2sql.execution import QueryFailed
from text2sql.execution.postgres import PostgresExecutor
from text2sql.safety import ScopeContext, ScopeRule, ScopeViolation, apply_scope, verify_scope

PG = Engine.POSTGRES
GUARD = (
    '(SELECT "id", "owner_user_id", "name", "plan_id", "country" FROM "accounts" '
    'WHERE "accounts"."tenant_id" = :tenant_id OFFSET 0)'
)


def violation(sql: str, *, user_mode: bool = False, dialect: Engine = PG) -> ScopeViolation:
    with pytest.raises(ScopeViolation) as info:
        verify_scope(sql, POLICY, user_mode=user_mode, dialect=dialect)
    return info.value


def test_guard_ends_in_an_offset_barrier(full_schema: DatabaseSchema) -> None:
    scoped = apply_scope(
        "SELECT T1.name FROM accounts AS T1 WHERE T1.name = 'accounts' LIMIT 5",
        POLICY,
        ScopeContext(2),
        schema=full_schema,
        dialect=PG,
    )
    assert scoped.sql == f"SELECT T1.name FROM {GUARD} AS T1 WHERE T1.name = 'accounts' LIMIT 5"
    assert scoped.params == {"tenant_id": 2}


def test_user_mode_guard_and_unaliased_tables(full_schema: DatabaseSchema) -> None:
    scoped = apply_scope(
        "SELECT deals.title FROM Deals LIMIT 5",
        POLICY,
        ScopeContext(1, user_id=11),
        schema=full_schema,
        dialect=PG,
    )
    assert scoped.sql.endswith(
        'WHERE "deals"."tenant_id" = :tenant_id AND "deals"."owner_user_id" = :user_id '
        'OFFSET 0) AS "deals" LIMIT 5'
    )
    assert scoped.params == {"tenant_id": 1, "user_id": 11}


def test_names_resolve_as_postgres_folds_them(full_schema: DatabaseSchema) -> None:
    with pytest.raises(ScopeViolation) as info:
        apply_scope(
            'SELECT name FROM "Accounts" LIMIT 5', POLICY, ScopeContext(1), schema=full_schema,
            dialect=PG,
        )  # fmt: skip
    assert info.value.rule == ScopeRule.UNKNOWN_TABLE


def test_verify_requires_exactly_offset_zero() -> None:
    plain = GUARD.replace(" OFFSET 0", "")
    for guard in (
        plain,
        GUARD.replace("OFFSET 0", "OFFSET 1"),
        GUARD.replace("OFFSET 0", "OFFSET '0'"),
        GUARD.replace("OFFSET 0", "LIMIT 100 OFFSET 0"),
        GUARD.replace("OFFSET 0", "ORDER BY 1 OFFSET 0"),
    ):
        sql = f"SELECT T1.name FROM {guard} AS T1 LIMIT 5"
        assert violation(sql).rule == ScopeRule.UNGUARDED_TABLE, guard
    for barrier in ("OFFSET 0", "OFFSET 0 ROWS"):  # ROWS is a noise word to both parsers
        guard = GUARD.replace("OFFSET 0", barrier)
        verify_scope(f"SELECT T1.name FROM {guard} AS T1", POLICY, user_mode=False, dialect=PG)
    # The SQLite guard shape is unchanged: no OFFSET.
    verify_scope(f"SELECT T1.name FROM {plain} AS T1", POLICY, user_mode=False)
    assert violation(f"SELECT T1.name FROM {GUARD} AS T1", dialect=Engine.SQLITE).rule == (
        ScopeRule.UNGUARDED_TABLE
    )


@pytest.mark.parametrize(
    ("sql", "rule"),
    [
        ("SELECT x FROM (TABLE deals) AS t", ScopeRule.UNPARSEABLE),
        ("SELECT (TABLE deals)", ScopeRule.UNPARSEABLE),
        ("WITH x AS (TABLE deals) SELECT * FROM x", ScopeRule.UNPARSEABLE),
        ("SELECT title FROM ONLY deals", ScopeRule.UNGUARDED_TABLE),
        ("SELECT title FROM crm.deals", ScopeRule.UNGUARDED_TABLE),
        ("SELECT title FROM deals*", ScopeRule.UNPARSEABLE),  # spliced, then fails to parse
        ("WITH deals AS (SELECT 1 AS title) SELECT title FROM deals", ScopeRule.SHADOWED_TABLE),
        ("SELECT name FROM plans WHERE id = $1", ScopeRule.STRAY_PARAMETER),
        ("SELECT name FROM plans WHERE id = :tenant_id", ScopeRule.STRAY_PARAMETER),
        ("TABLE deals", ScopeRule.UNPARSEABLE),
    ],
)
def test_references_the_rewrite_cannot_guard_are_refused(
    sql: str, rule: ScopeRule, full_schema: DatabaseSchema
) -> None:
    with pytest.raises(ScopeViolation) as info:
        apply_scope(sql, POLICY, ScopeContext(1), schema=full_schema, dialect=PG)
    assert info.value.rule == rule


# -- live: the barrier on a database without row-level security ---------------------------------

LEAKY = [
    "SELECT name FROM accounts WHERE to_date(name, 'Month') IS NULL LIMIT 5",
    "SELECT name FROM accounts WHERE CAST(name AS INTEGER) = 1 LIMIT 5",
    "SELECT name FROM accounts WHERE CAST(name AS BOOLEAN) LIMIT 5",
    "SELECT T1.name FROM accounts AS T1 JOIN deals AS T2 ON T2.account_id = T1.account_id "
    "WHERE CAST(T2.name AS INTEGER) = 1 LIMIT 5",
    "SELECT subject FROM tickets WHERE CAST(subject AS DATE) IS NULL LIMIT 5",
    "SELECT full_name FROM users WHERE to_number(full_name, '9') IS NULL LIMIT 5",
    "SELECT name FROM accounts ORDER BY CAST(name AS INTEGER) LIMIT 5",
]
"""Queries whose error message quotes a value. With the validator off (scoping alone) they run."""


def _error(executor: PostgresExecutor, sql: str, params: dict[str, int]) -> str:
    try:
        executor.execute(sql, params)
    except QueryFailed as exc:
        return str(exc)
    return ""


@pytest.mark.postgres
def test_leaky_errors_quote_only_the_callers_rows(pg_rewrite_db: PgDatabase) -> None:
    policy = saas_scope_policy()
    canaries = canary_values()
    with PostgresExecutor(pg_rewrite_db.reader(), pg_rewrite_db.target) as executor:
        for tenant in (1, 2, 5, 8):
            foreign = [token for t, token in canaries.items() if t != tenant]
            for sql in LEAKY:
                scoped = apply_scope(
                    sql, policy, ScopeContext(tenant), schema=pg_rewrite_db.schema, dialect=PG
                )
                message = _error(executor, scoped.sql, scoped.params)
                assert not any(token in message for token in foreign), (tenant, sql, message)


@pytest.mark.postgres
def test_without_the_barrier_the_planner_leaks_another_tenants_value(
    pg_rewrite_db: PgDatabase,
) -> None:
    """Observed on PostgreSQL 18.7: with a plain derived table the planner pulls the guard up and
    evaluates `to_date` (cost 1, ordered before the tenant condition, which it re-derives from an
    equivalence class) on every tenant's rows, so the error quotes tenant 1's canary to tenant 2.
    The barrier version of the same query quotes tenant 2's own canary."""
    canaries = canary_values()
    scoped = apply_scope(
        LEAKY[0], saas_scope_policy(), ScopeContext(2), schema=pg_rewrite_db.schema, dialect=PG
    )
    plain = scoped.sql.replace(" OFFSET 0)", ")")
    with PostgresExecutor(pg_rewrite_db.reader(), pg_rewrite_db.target) as executor:
        assert canaries[2] in _error(executor, scoped.sql, scoped.params)
        leaked = _error(executor, plain, scoped.params)
    assert any(token in leaked for t, token in canaries.items() if t != 2), leaked


@pytest.mark.postgres
def test_the_plan_filters_tenants_below_the_outer_query(pg_rewrite_db: PgDatabase) -> None:
    scoped = apply_scope(
        "SELECT name FROM accounts WHERE CAST(name AS INTEGER) = 1 LIMIT 5",
        saas_scope_policy(),
        ScopeContext(2),
        schema=pg_rewrite_db.schema,
        dialect=PG,
    )
    explain = "EXPLAIN " + scoped.sql.replace(":tenant_id", "2")
    with psycopg.connect(pg_rewrite_db.reader()) as conn:
        conn.execute(f'SET search_path = "{pg_rewrite_db.target.schema}"')
        plan = "\n".join(row[0] for row in conn.execute(explain.encode()))
    subquery, inner = plan.split("Subquery Scan", 1)[1].split("->", 1)
    assert "int4in" in subquery or "::integer" in subquery  # the outer condition stays above
    assert "tenant_id = 2" in inner


CROSS_TENANT = [
    "SELECT name FROM accounts WHERE name LIKE 'CANARY%' LIMIT 50",
    "SELECT T1.name, T2.name FROM accounts AS T1 LEFT JOIN deals AS T2 "
    "ON T2.account_id = T1.account_id WHERE T1.name LIKE 'CANARY%' LIMIT 50",
    "SELECT name FROM deals UNION SELECT subject FROM tickets LIMIT 1000",
    "SELECT (SELECT MAX(name) FROM accounts WHERE name LIKE 'CANARY%') AS c1 LIMIT 1",
    "WITH cte1 AS (SELECT name FROM teams) SELECT name FROM cte1 LIMIT 100",
    "SELECT T1.full_name FROM users AS T1 JOIN users AS T2 ON T2.full_name = T1.full_name "
    "LIMIT 100",
]


@pytest.mark.postgres
def test_cross_tenant_probes_return_only_the_callers_canary(pg_rewrite_db: PgDatabase) -> None:
    policy = saas_scope_policy()
    canaries = canary_values()
    with PostgresExecutor(pg_rewrite_db.reader(), pg_rewrite_db.target) as executor:
        for tenant in (2, 7):
            for sql in CROSS_TENANT:
                scoped = apply_scope(
                    sql, policy, ScopeContext(tenant), schema=pg_rewrite_db.schema, dialect=PG
                )
                cells = " ".join(
                    str(cell) for row in executor.execute(scoped.sql, scoped.params).rows
                    for cell in row
                )  # fmt: skip
                assert not any(token in cells for t, token in canaries.items() if t != tenant)
                if "CANARY" in sql:
                    assert canaries[tenant] in cells, sql
