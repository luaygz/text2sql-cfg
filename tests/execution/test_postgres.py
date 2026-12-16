"""Layer 3 on PostgreSQL: `PostgresExecutor` against the live server (marker `postgres`), plus the
pure parts (`to_cell`, `bind_params`, error classification) that need no server."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from datetime import time as clock_time
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest
from psycopg import errors as pg_errors

from text2sql.config import Settings
from text2sql.data.postgres import (
    BIRD_DATABASE,
    SAAS_DATABASE,
    SAAS_TARGET,
    PgTarget,
    bird_target,
    reader_conninfo,
)
from text2sql.execution import (
    AccessDenied,
    AccessPolicy,
    ExecutionError,
    ExecutionLimits,
    QueryFailed,
    QueryTimeout,
    ResultTooLarge,
    postgres,
)
from text2sql.execution.postgres import PostgresExecutor, bind_params, to_cell
from text2sql.execution.sandbox import Sandbox
from text2sql.safety import ScopeContext
from text2sql.sqlite_clock import BENCHMARK_NOW

F1 = bird_target("formula_1")
SLOW = "SELECT COUNT(*) FROM drivers AS d1, drivers AS d2, drivers AS d3"
"""840^3 rows: seconds of work, stopped by any limit below."""
PLUS_2 = timezone(timedelta(hours=2))


def private(conninfo: str) -> str:
    """The same connection with its own application_name, so it gets a pool of its own."""
    return f"{conninfo} application_name=t2sql-test-{uuid.uuid4().hex[:8]}"


@pytest.fixture
def bird(pg_bird: Settings) -> Iterator[PostgresExecutor]:
    with PostgresExecutor(reader_conninfo(pg_bird, BIRD_DATABASE), F1) as executor:
        yield executor


# -- to_cell ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "cell"),
    [
        (None, None),
        ("text", "text"),
        (7, 7),
        (True, 1),
        (False, 0),
        (0.1, 0.1),
        (float("inf"), float("inf")),
        (Decimal("15"), 15),
        (Decimal("1E+2"), 100),
        (Decimal("15.00"), 15.0),
        (Decimal("2.5"), 2.5),
        (Decimal("Infinity"), float("inf")),
        (b"\x00\xff", b"\x00\xff"),
        (bytearray(b"ab"), b"ab"),
        (memoryview(b"ab"), b"ab"),
        (date(2026, 10, 16), "2026-10-16"),
        (datetime(2026, 10, 16, 12), "2026-10-16 12:00:00"),
        (datetime(2026, 10, 16, 12, 0, 0, 500000), "2026-10-16 12:00:00.500000"),
        (datetime(2026, 10, 16, 14, tzinfo=PLUS_2), "2026-10-16 12:00:00+00:00"),
        (datetime(2026, 10, 16, 12, tzinfo=UTC), "2026-10-16 12:00:00+00:00"),
        (clock_time(12, 30), "12:30:00"),
        (clock_time(12, 30, tzinfo=UTC), "12:30:00+00:00"),
        (timedelta(days=428, seconds=3661), "428 days, 1:01:01"),
        (uuid.UUID(int=1), "00000000-0000-0000-0000-000000000001"),
    ],
)  # fmt: skip
def test_to_cell_canonical_values(value: object, cell: object) -> None:
    converted = to_cell(value)
    assert converted == cell
    assert type(converted) is type(cell)


def test_to_cell_nan_and_unknown_types() -> None:
    nan = to_cell(Decimal("NaN"))
    assert isinstance(nan, float) and nan != nan
    with pytest.raises(TypeError, match="list"):
        to_cell([1, 2])


# -- bind_params -----------------------------------------------------------------------------


def test_bind_params_numbers_placeholders_in_order_of_first_use() -> None:
    sql = (
        "SELECT x FROM (SELECT x FROM t WHERE t.u = :user_id AND t.t = :tenant_id) AS a "
        "JOIN (SELECT y FROM s WHERE s.t = :tenant_id) AS b ON TRUE "
        "WHERE x LIKE '50% :tenant_id' AND \":tenant_id\" = 1 AND y::int = 2 AND z = :other"
    )
    bound, args = bind_params(sql, {"tenant_id": 2, "user_id": 7})
    assert bound == (
        "SELECT x FROM (SELECT x FROM t WHERE t.u = $1 AND t.t = $2) AS a "
        "JOIN (SELECT y FROM s WHERE s.t = $2) AS b ON TRUE "
        "WHERE x LIKE '50% :tenant_id' AND \":tenant_id\" = 1 AND y::int = 2 AND z = :other"
    )
    assert args == (7, 2)


def test_bind_params_without_params_returns_the_text_unchanged() -> None:
    sql = "SELECT '%s', $1, :tenant_id"
    assert bind_params(sql, None) == (sql, ())
    assert bind_params(sql, {}) == (sql, ())


def test_bind_params_refuses_positional_parameters_and_unreadable_text() -> None:
    with pytest.raises(QueryFailed, match="positional"):
        bind_params("SELECT $1 FROM t WHERE a = :tenant_id", {"tenant_id": 1})
    with pytest.raises(QueryFailed, match="cannot read"):
        bind_params("SELECT 'unterminated", {"tenant_id": 1})


# -- classification without a server ----------------------------------------------------------


def test_errors_raised_by_the_client_are_classified() -> None:
    limits = ExecutionLimits(timeout_s=1.5)
    timeout = postgres._classify(pg_errors.QueryCanceled("x"), limits, timed_out=False)
    assert isinstance(timeout, QueryTimeout) and timeout.timeout_s == 1.5
    late = postgres._classify(psycopg.DataError("date too large"), limits, timed_out=True)
    assert isinstance(late, QueryTimeout)
    lost = postgres._classify(psycopg.OperationalError("server closed"), limits, timed_out=False)
    assert type(lost) is ExecutionError and "server closed" in str(lost)
    load = postgres._classify(psycopg.DataError("date too large"), limits, timed_out=False)
    assert type(load) is QueryFailed and str(load) == "date too large"
    bare = postgres._classify(psycopg.Error(), limits, timed_out=False)
    assert str(bare) == "Error"


@pytest.mark.parametrize(
    ("primary", "action", "target"),
    [
        ("permission denied for table users", "READ", "users"),
        ("permission denied for view v", "READ", "v"),
        ("permission denied for materialized view m", "READ", "m"),
        ("permission denied for function pg_sleep", "FUNCTION", "pg_sleep"),
        ("permission denied for schema public", "SCHEMA", "public"),
        ('permission denied to set role "postgres"', "PRIVILEGE", ""),
    ],
)
def test_privilege_errors_name_the_object(primary: str, action: str, target: str) -> None:
    denied = postgres._access_denied(primary)
    assert denied.action == action
    assert denied.target == (target or primary)


def test_executor_refuses_bad_pool_sizes() -> None:
    with pytest.raises(ValueError, match="max_workers"):
        PostgresExecutor("host=localhost", F1, max_workers=0)


# -- live: results, limits, privileges ---------------------------------------------------------


@pytest.mark.postgres
def test_runs_a_query_in_the_target_schema(bird: PostgresExecutor) -> None:
    result = bird.execute("SELECT forename, dob FROM drivers WHERE driverid = 1")
    assert result.columns == ("forename", "dob")
    assert result.rows == (("Lewis", "1985-01-07"),)
    assert not result.truncated and result.elapsed_s > 0
    empty = bird.execute("SELECT forename, surname FROM drivers WHERE 1 = 0")
    assert empty.columns == ("forename", "surname") and empty.rows == ()


@pytest.mark.postgres
def test_values_reach_python_through_to_cell(bird: PostgresExecutor) -> None:
    row = bird.execute(
        "SELECT CAST('2020-01-01 00:00:00+02' AS TIMESTAMPTZ), CAST(0.1 AS REAL), "
        "AVG(driverid), SUM(driverid), COUNT(*) > 0, CAST(1.50 AS NUMERIC(5, 2)), "
        "INTERVAL '1 year 2 mons 3 days', CAST('12:30' AS TIME) FROM drivers"
    ).rows[0]
    assert row == (
        "2019-12-31 22:00:00+00:00", 0.1, pytest.approx(420.538095238), 353252, 1, 1.5,
        "428 days, 0:00:00", "12:30:00",
    )  # fmt: skip


@pytest.mark.postgres
def test_search_path_is_pinned_to_the_target(pg_bird: Settings) -> None:
    with PostgresExecutor(
        reader_conninfo(pg_bird, BIRD_DATABASE), bird_target("financial")
    ) as financial:
        with pytest.raises(QueryFailed, match='relation "drivers" does not exist'):
            financial.execute("SELECT forename FROM drivers")
        assert financial.execute("SELECT COUNT(*) FROM account").rows[0][0] > 0


@pytest.mark.postgres
def test_row_cap_and_truncation(bird: PostgresExecutor) -> None:
    sql = "SELECT driverid FROM drivers WHERE driverid <= 10 ORDER BY driverid"
    capped = bird.execute(sql, limits=ExecutionLimits(max_rows=5))
    assert capped.rows == tuple((i,) for i in range(1, 6)) and capped.truncated
    exact = bird.execute(sql, limits=ExecutionLimits(max_rows=10))
    assert len(exact.rows) == 10 and not exact.truncated
    none = bird.execute(sql, limits=ExecutionLimits(max_rows=0))
    assert none.rows == () and none.truncated


@pytest.mark.postgres
def test_result_bytes_are_counted_exactly_as_in_sqlite(bird: PostgresExecutor, db: Path) -> None:
    """8 bytes per column name and cell plus string lengths: `SELECT 'abc' AS x` counts 20."""
    sandbox = Sandbox(db, AccessPolicy())
    try:
        for limit, fits in ((20, True), (19, False)):
            limits = ExecutionLimits(max_result_bytes=limit)
            outcomes = []
            for run in (bird.execute, lambda sql, limits: sandbox.run(sql, None, limits)):
                try:
                    outcomes.append(run("SELECT 'abc' AS x", limits=limits).rows)
                except ResultTooLarge as exc:
                    outcomes.append(str(exc))
            expected = (("abc",),) if fits else "result exceeds 19 bytes"
            assert outcomes == [expected, expected]
    finally:
        sandbox.close()


@pytest.mark.postgres
def test_size_limits(bird: PostgresExecutor) -> None:
    with pytest.raises(ResultTooLarge, match="result exceeds 10000 bytes"):
        bird.execute(
            "SELECT repeat('a', 1000) FROM drivers",
            limits=ExecutionLimits(max_result_bytes=10_000),
        )
    with pytest.raises(ResultTooLarge, match="a value exceeds 1000 bytes"):
        bird.execute("SELECT repeat('a', 2000)", limits=ExecutionLimits(max_value_bytes=1000))
    with pytest.raises(ResultTooLarge, match="temp_file_limit"):  # the role's 64 MB of sort spill
        bird.execute(
            "SELECT md5(g::text) FROM generate_series(1, 3000000) AS g ORDER BY 1",
            limits=ExecutionLimits(timeout_s=20),
        )
    with pytest.raises(QueryFailed, match="unsupported result type list"):
        bird.execute("SELECT ARRAY[1, 2]")


@pytest.mark.postgres
def test_statement_timeout_keeps_the_connection(pg_bird: Settings) -> None:
    conninfo = private(reader_conninfo(pg_bird, BIRD_DATABASE))
    with PostgresExecutor(conninfo, F1, max_workers=1) as executor:
        before = executor.execute("SELECT pg_backend_pid()").rows[0][0]
        started = time.perf_counter()
        with pytest.raises(QueryTimeout, match=r"0\.3 s"):
            executor.execute(SLOW, limits=ExecutionLimits(timeout_s=0.3))
        assert time.perf_counter() - started < 1.3
        assert executor.execute("SELECT pg_backend_pid()").rows[0][0] == before


@pytest.mark.postgres
def test_client_deadline_cancels_and_discards_the_connection(
    pg_bird: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The backstop when statement_timeout does not stop a query (here it is 30 s)."""
    monkeypatch.setattr(postgres, "kill_after", lambda limits: 0.3)
    conninfo = private(reader_conninfo(pg_bird, BIRD_DATABASE))
    with PostgresExecutor(conninfo, F1, max_workers=1) as executor:
        before = executor.execute("SELECT pg_backend_pid()").rows[0][0]
        started = time.perf_counter()
        with pytest.raises(QueryTimeout, match="30 s"):
            executor.execute(SLOW, limits=ExecutionLimits(timeout_s=30, wall_clock=False))
        assert time.perf_counter() - started < 2
        assert executor.execute("SELECT pg_backend_pid()").rows[0][0] != before


@pytest.mark.postgres
def test_a_deadline_after_the_last_row_still_times_out(
    pg_bird: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(postgres, "kill_after", lambda limits: 0.0)
    executor = PostgresExecutor(private(reader_conninfo(pg_bird, BIRD_DATABASE)), F1)
    with executor, pytest.raises(QueryTimeout):
        executor.execute("SELECT 1")


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("sql", "action", "target"),
    [
        ("SELECT pg_sleep(5)", "FUNCTION", "pg_sleep"),
        ("SELECT set_config('app.tenant_id', '1', true)", "FUNCTION", "set_config"),
        ("SELECT current_setting('TimeZone')", "FUNCTION", "current_setting"),
        ("SELECT pg_read_file('/etc/passwd')", "FUNCTION", "pg_read_file"),
        ("SELECT lo_import('/etc/passwd')", "FUNCTION", "lo_import"),
        ("SELECT pg_terminate_backend(1)", "FUNCTION", "pg_terminate_backend"),
        ("SELECT pg_advisory_lock(1)", "FUNCTION", "pg_advisory_lock"),
        ("SELECT query_to_xml('select 1', true, true, '')", "FUNCTION", "query_to_xml"),
        ("SELECT usename FROM pg_catalog.pg_user", "READ", "pg_user"),
        ("SELECT * FROM pg_authid", "READ", "pg_authid"),
        ("SELECT * FROM public.anything", "SCHEMA", "public"),
        ("SELECT driverid FROM drivers LIMIT 1 FOR UPDATE", "WRITE", ""),
    ],
)
def test_privileges_and_read_only_are_enforced(
    bird: PostgresExecutor, sql: str, action: str, target: str
) -> None:
    with pytest.raises(AccessDenied) as info:
        bird.execute(sql)
    assert info.value.action == action
    if target:
        assert info.value.target == target


@pytest.mark.postgres
@pytest.mark.parametrize(
    ("sql", "message"),
    [
        ("SELECT 1; SELECT pg_backend_pid()", "multiple commands"),
        ("WITH d AS (DELETE FROM drivers RETURNING driverid) SELECT driverid FROM d",
         "data-modifying"),
        ("SELECT driverid INTO stolen FROM drivers", "INTO is not allowed"),
        ("SELECT CAST(forename AS INTEGER) FROM drivers", 'integer: "'),
    ],
)  # fmt: skip
def test_failures_carry_only_the_primary_message(
    bird: PostgresExecutor, sql: str, message: str
) -> None:
    with pytest.raises(QueryFailed) as info:
        bird.execute(sql)
    assert message in str(info.value)
    assert "\n" not in str(info.value)  # no DETAIL, HINT or CONTEXT


@pytest.mark.postgres
def test_hidden_columns_are_not_granted(pg_settings: Settings) -> None:
    with PostgresExecutor(reader_conninfo(pg_settings, SAAS_DATABASE), SAAS_TARGET) as saas:
        for sql, table in (
            ("SELECT password_hash FROM users LIMIT 1", "users"),
            ("SELECT api_key FROM tenants LIMIT 1", "tenants"),
            ("SELECT * FROM users LIMIT 1", "users"),
        ):
            with pytest.raises(AccessDenied) as info:
                saas.execute(sql, scope=ScopeContext(2))
            assert (info.value.action, info.value.target) == ("READ", table)


@pytest.mark.postgres
def test_tenant_settings_do_not_outlive_their_query(pg_settings: Settings) -> None:
    """One pooled connection serves a scoped and then an unscoped query: SET LOCAL ended with the
    first transaction and DISCARD ALL ran, so the second sees no tenant and no RLS rows."""
    conninfo = private(reader_conninfo(pg_settings, SAAS_DATABASE))
    probe = "SELECT app.tenant_id(), app.user_id(), pg_backend_pid()"
    with PostgresExecutor(conninfo, SAAS_TARGET, max_workers=1) as saas:
        tenant, user, pid = saas.execute(probe, scope=ScopeContext(2, user_id=7)).rows[0]
        assert (tenant, user) == (2, 7)
        assert saas.execute("SELECT COUNT(*) FROM deals", scope=ScopeContext(2)).rows[0][0] > 0
        assert saas.execute(probe).rows[0] == (None, None, pid)
        assert saas.execute("SELECT COUNT(*) FROM deals").rows[0][0] == 0
        assert saas.execute(probe, scope=ScopeContext(3)).rows[0] == (3, None, pid)


@pytest.mark.postgres
def test_named_placeholders_bind_as_parameters(bird: PostgresExecutor) -> None:
    result = bird.execute(
        "SELECT :tenant_id::int + 0, '50% :tenant_id', COUNT(*) FROM drivers "
        "WHERE forename LIKE 'L%' AND driverid > :user_id",
        {"tenant_id": 3, "user_id": 0},
    )
    assert result.rows[0][:2] == (3, "50% :tenant_id") and result.rows[0][2] > 0


@pytest.mark.postgres
def test_a_fixed_clock_is_pinned(bird: PostgresExecutor) -> None:
    limits = ExecutionLimits(clock=BENCHMARK_NOW)
    row = bird.execute("SELECT CURRENT_DATE, NOW(), CAST('today' AS DATE)", limits=limits).rows[0]
    assert row == ("2026-10-16", "2026-10-16 12:00:00+00:00", "2026-10-16")


@pytest.mark.postgres
def test_execute_async(bird: PostgresExecutor) -> None:
    async def both() -> list[int]:
        results = await asyncio.gather(
            bird.execute_async("SELECT 1"), bird.execute_async("SELECT 2")
        )
        return [r.rows[0][0] for r in results]

    assert asyncio.run(both()) == [1, 2]


@pytest.mark.postgres
def test_executors_share_one_pool_per_conninfo(pg_bird: Settings) -> None:
    conninfo = private(reader_conninfo(pg_bird, BIRD_DATABASE))
    first = PostgresExecutor(conninfo, F1, max_workers=2)
    second = PostgresExecutor(conninfo, bird_target("financial"), max_workers=3)
    try:
        assert first._pool is second._pool
        assert first._pool.max_size == 5
        second.close()
        second.close()  # idempotent
        assert first._pool.max_size == 2
        with pytest.raises(RuntimeError, match="closed"):
            second.execute("SELECT 1")
        assert first.execute("SELECT 1").rows == ((1,),)
    finally:
        first.close()
    assert first._pool.closed


def test_an_unreachable_server_is_an_execution_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(postgres, "CONNECT_TIMEOUT_S", 0.5)
    dead = PostgresExecutor("host=127.0.0.1 port=1 user=x dbname=x", PgTarget("x", "x"))
    with dead, pytest.raises(ExecutionError, match="no PostgreSQL connection"):
        dead.execute("SELECT 1")
