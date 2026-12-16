"""QueryGuard on PostgreSQL: construction, the three tenant enforcements, clock pinning, and
layer 3's own refusals (marker `postgres` for everything that runs SQL)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from pg_fixture import PgDatabase

from text2sql.catalog.schema import DatabaseSchema, introspect_postgres
from text2sql.config import Engine, QueryMode, Settings
from text2sql.data.postgres import BIRD_DATABASE, admin_conninfo, bird_target, reader_conninfo
from text2sql.data.saas import canary_values, saas_scope_policy
from text2sql.execution import ExecutionLimits, QueryTimeout
from text2sql.grammar import GrammarOptions, build_grammar
from text2sql.safety import GuardRejection, GuardResult, QueryGuard, SafetyEventLog, ScopeContext
from text2sql.safety import guard as guard_module
from text2sql.safety.guard import TenantEnforcement
from text2sql.sqlite_clock import BENCHMARK_NOW

PG = Engine.POSTGRES
POLICY = saas_scope_policy()
CANARIES = canary_values()
OWN_CANARY = "SELECT name FROM accounts WHERE name LIKE 'CANARY%' LIMIT 10"
EMPTY = DatabaseSchema(db_id="x", tables=())


@pytest.fixture
def log(tmp_path: Path) -> SafetyEventLog:
    return SafetyEventLog(tmp_path / "events.jsonl")


def tenant_guard(
    db: PgDatabase,
    log: SafetyEventLog,
    enforcement: TenantEnforcement | None = None,
    limits: ExecutionLimits | None = None,
) -> QueryGuard:
    return QueryGuard(
        full_schema=db.schema,
        mode=QueryMode.TENANT,
        policy=POLICY,
        limits=limits or ExecutionLimits(),
        max_rows=200,
        event_log=log,
        engine=PG,
        pg_conninfo=db.reader(),
        pg_target=db.target,
        tenant_enforcement=enforcement,
    )


def run(guard: QueryGuard, sql: str, scope: ScopeContext | None = None) -> GuardResult:
    return asyncio.run(guard.run(sql, grammar=None, scope=scope))


def rejection(guard: QueryGuard, sql: str, scope: ScopeContext | None = None) -> GuardRejection:
    with pytest.raises(GuardRejection) as caught:
        run(guard, sql, scope)
    return caught.value


# -- construction --------------------------------------------------------------------------------


def make(log: SafetyEventLog, **kwargs: object) -> QueryGuard:
    args: dict[str, object] = {
        "full_schema": EMPTY,
        "mode": QueryMode.BENCHMARK,
        "policy": None,
        "limits": ExecutionLimits(),
        "max_rows": 10,
        "event_log": log,
    }
    return QueryGuard(**(args | kwargs))  # type: ignore[arg-type]


def test_construction_checks_the_engine_arguments(log: SafetyEventLog, tmp_path: Path) -> None:
    db = tmp_path / "x.sqlite"
    db.touch()
    target = bird_target("formula_1")
    for bad in (
        {},
        {"db_path": db, "pg_conninfo": "host=x"},
        {"db_path": db, "pg_target": target},
        {"db_path": db, "tenant_enforcement": "rls"},
        {"db_path": db, "tenant_enforcement": "nope"},
        {"engine": PG, "pg_conninfo": "host=x"},
        {"engine": PG, "pg_target": target},
        {"engine": PG, "db_path": db, "pg_conninfo": "host=x", "pg_target": target},
    ):
        with pytest.raises(ValueError):
            make(log, **bad)
    with make(log, db_path=db) as sqlite_guard:
        assert sqlite_guard.enforcement == "rewrite"
        assert sqlite_guard.validation.dialect is Engine.SQLITE
    with make(log, engine=PG, pg_conninfo="host=127.0.0.1 port=1", pg_target=target) as pg:
        assert pg.enforcement == "both"
        assert pg.validation.dialect is PG
    with make(
        log, engine=PG, pg_conninfo="host=127.0.0.1 port=1", pg_target=target,
        tenant_enforcement="rls",
    ) as rls:  # fmt: skip
        assert rls.enforcement == "rls"


# -- live ----------------------------------------------------------------------------------------


@pytest.fixture
def bird_guard(pg_bird: Settings, log: SafetyEventLog) -> Iterator[QueryGuard]:
    schema = introspect_postgres(admin_conninfo(pg_bird, BIRD_DATABASE), "formula_1")
    with QueryGuard(
        full_schema=schema,
        mode=QueryMode.BENCHMARK,
        policy=None,
        limits=ExecutionLimits(timeout_s=10, wall_clock=False, clock=BENCHMARK_NOW),
        max_rows=1000,
        event_log=log,
        engine=PG,
        pg_conninfo=reader_conninfo(pg_bird, BIRD_DATABASE),
        pg_target=bird_target("formula_1"),
    ) as guard:
        yield guard


@pytest.mark.postgres
def test_benchmark_mode_pins_the_clock(bird_guard: QueryGuard, log: SafetyEventLog) -> None:
    sql = "SELECT EXTRACT(YEAR FROM CURRENT_TIMESTAMP) - EXTRACT(YEAR FROM dob) FROM drivers "
    sql += "WHERE driverid = 1"
    done = run(bird_guard, sql)
    assert done.executed_sql == sql.replace(
        "CURRENT_TIMESTAMP", "TIMESTAMPTZ '2026-10-16 12:00:00+00'"
    )
    assert done.result.rows == ((41,),)
    assert log.read() == []


@pytest.mark.postgres
def test_a_clock_read_that_cannot_be_pinned_is_refused(
    bird_guard: QueryGuard, log: SafetyEventLog
) -> None:
    sql = "SELECT forename FROM drivers WHERE dob < 'today'"
    stop = rejection(bird_guard, sql)
    assert (stop.layer, stop.rule) == ("validator", guard_module.CLOCK_RULE)
    [event] = log.read()
    assert (event.rule, event.sql, event.context["engine"]) == ("reads_clock", sql, "postgres")


@pytest.mark.postgres
def test_postgres_rules_stop_at_layer_2(bird_guard: QueryGuard, log: SafetyEventLog) -> None:
    stop = rejection(bird_guard, "SELECT pg_sleep(1)")
    assert (stop.layer, stop.rule) == ("validator", "function_denied")
    assert [e.rule for e in log.read()] == ["function_denied"]


@pytest.mark.postgres
def test_a_sqlite_grammar_cannot_guard_a_postgres_query(bird_guard: QueryGuard) -> None:
    sqlite_grammar = build_grammar(bird_guard.visible_schema, GrammarOptions())
    with pytest.raises(ValueError, match="sqlite grammar"):
        asyncio.run(bird_guard.run("SELECT 1", grammar=sqlite_grammar))


@pytest.mark.postgres
def test_the_real_clock_outside_benchmark_limits(pg_bird: Settings, log: SafetyEventLog) -> None:
    schema = introspect_postgres(admin_conninfo(pg_bird, BIRD_DATABASE), "formula_1")
    with QueryGuard(
        full_schema=schema,
        mode=QueryMode.PRODUCTION,
        policy=None,
        limits=ExecutionLimits(),
        max_rows=10,
        event_log=log,
        engine=PG,
        pg_conninfo=reader_conninfo(pg_bird, BIRD_DATABASE),
        pg_target=bird_target("formula_1"),
    ) as guard:
        sql = "SELECT CURRENT_DATE LIMIT 1"
        done = run(guard, sql)
    assert done.executed_sql == sql
    assert done.result.rows[0][0] != "2026-10-16"


@pytest.mark.postgres
def test_rewrite_on_a_database_without_rls(pg_rewrite_db: PgDatabase, log: SafetyEventLog) -> None:
    with tenant_guard(pg_rewrite_db, log, "rewrite") as guard:
        done = run(guard, OWN_CANARY, ScopeContext(2))
    assert "OFFSET 0)" in done.executed_sql
    assert done.params == {"tenant_id": 2}
    assert done.result.rows == ((CANARIES[2],),)


@pytest.mark.postgres
def test_rls_alone_runs_the_validated_sql(pg_rls_db: PgDatabase, log: SafetyEventLog) -> None:
    owners = "SELECT DISTINCT owner_user_id FROM deals ORDER BY owner_user_id LIMIT 50"
    with tenant_guard(pg_rls_db, log, "rls") as guard:
        done = run(guard, OWN_CANARY, ScopeContext(3))
        tenant_owners = run(guard, owners, ScopeContext(3)).result.rows
        user = tenant_owners[0][0]
        assert isinstance(user, int)
        user_owners = run(guard, owners, ScopeContext(3, user_id=user)).result.rows
    assert (done.executed_sql, done.params) == (OWN_CANARY, {})
    assert done.result.rows == ((CANARIES[3],),)
    assert len(tenant_owners) > 1
    assert user_owners == ((user,),)  # row-level security limits owner tables to the user


@pytest.mark.postgres
def test_both_is_the_default_on_postgres(pg_rls_db: PgDatabase, log: SafetyEventLog) -> None:
    with tenant_guard(pg_rls_db, log) as guard:
        done = run(guard, OWN_CANARY, ScopeContext(4))
    assert ":tenant_id" in done.executed_sql and done.params == {"tenant_id": 4}
    assert done.result.rows == ((CANARIES[4],),)


@pytest.mark.postgres
def test_rewrite_on_the_rls_database_reads_nothing(
    pg_rls_db: PgDatabase, log: SafetyEventLog
) -> None:
    """Fail-closed misconfiguration: the policies see no tenant setting and match no row."""
    with tenant_guard(pg_rls_db, log, "rewrite") as guard:
        assert run(guard, OWN_CANARY, ScopeContext(2)).result.rows == ()


@pytest.mark.postgres
def test_layer_3_denies_hidden_columns_with_layers_2_and_4_off(
    pg_rls_db: PgDatabase, log: SafetyEventLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(guard_module, "validate_sql", lambda *_: None)
    with tenant_guard(pg_rls_db, log, "rls") as guard:
        stop = rejection(guard, "SELECT password_hash FROM users LIMIT 5", ScopeContext(2))
    assert (stop.layer, stop.rule) == ("executor", "denied_read")
    [event] = log.read()
    assert event.context == {"mode": "tenant", "engine": "postgres", "grammar": "off",
                             "tenant_id": "2"}  # fmt: skip


@pytest.mark.postgres
def test_timeouts_are_logged_and_raised(pg_rls_db: PgDatabase, log: SafetyEventLog) -> None:
    sql = (
        "SELECT COUNT(*) FROM activities AS T1 CROSS JOIN activities AS T2 "
        "CROSS JOIN deals AS T3 LIMIT 1"
    )
    with (
        tenant_guard(pg_rls_db, log, limits=ExecutionLimits(timeout_s=0.3)) as guard,
        pytest.raises(QueryTimeout),
    ):
        run(guard, sql, ScopeContext(2))
    assert [(e.layer, e.rule) for e in log.read()] == [("executor", "timeout")]
