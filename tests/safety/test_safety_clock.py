"""`text2sql.safety.clock`: pinning PostgreSQL clock reads in the SQL text, detecting the rest."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import psycopg
import pytest

from text2sql.config import Engine, Settings
from text2sql.data.postgres import BIRD_DATABASE, reader_conninfo
from text2sql.safety.clock import pin_clock, reads_clock
from text2sql.sqlite_clock import BENCHMARK_NOW

PG = Engine.POSTGRES
NOW = "2026-10-16 12:00:00"

PINNED = [
    ("SELECT CURRENT_DATE", "SELECT DATE '2026-10-16'"),
    ("SELECT CURRENT_TIMESTAMP", "SELECT TIMESTAMPTZ '2026-10-16 12:00:00+00'"),
    ("SELECT CURRENT_TIMESTAMP(3)", "SELECT TIMESTAMPTZ '2026-10-16 12:00:00+00'"),
    ("SELECT current_time (2), localtime", "SELECT TIMETZ '12:00:00+00', TIME '12:00:00'"),
    ("SELECT LOCALTIMESTAMP(0)", "SELECT TIMESTAMP '2026-10-16 12:00:00'"),
    (
        'SELECT NOW(), now ( ), "now"()',
        "SELECT " + ", ".join(["TIMESTAMPTZ '2026-10-16 12:00:00+00'"] * 3),
    ),
    (
        "SELECT transaction_timestamp(), statement_timestamp(), clock_timestamp()",
        "SELECT " + ", ".join(["TIMESTAMPTZ '2026-10-16 12:00:00+00'"] * 3),
    ),
    ("SELECT CAST('now' AS DATE)", "SELECT CAST('2026-10-16 12:00:00+00' AS DATE)"),
    ("SELECT CAST(' Today ' AS TIMESTAMP)", "SELECT CAST('2026-10-16' AS TIMESTAMP)"),
    ("SELECT 'tomorrow'::date", "SELECT '2026-10-17'::date"),
    ("SELECT TIMESTAMPTZ 'yesterday'", "SELECT TIMESTAMPTZ '2026-10-15'"),
    (
        "SELECT EXTRACT(YEAR FROM AGE(CURRENT_DATE, T1.Birthday)) FROM Patient AS T1 "
        "WHERE T1.x = 'CURRENT_DATE' AND \"CURRENT_DATE\" > 1",
        "SELECT EXTRACT(YEAR FROM AGE(DATE '2026-10-16', T1.Birthday)) FROM Patient AS T1 "
        "WHERE T1.x = 'CURRENT_DATE' AND \"CURRENT_DATE\" > 1",
    ),
    ("SELECT 'now', 'today'::text", "SELECT 'now', 'today'::text"),
    ("SELECT 1", "SELECT 1"),
]


@pytest.mark.parametrize(("sql", "pinned"), PINNED)
def test_pin_clock_splices_typed_literals(sql: str, pinned: str) -> None:
    assert pin_clock(sql, NOW, PG) == pinned


def test_pin_clock_is_idempotent() -> None:
    for sql, pinned in PINNED:
        assert pin_clock(pinned, NOW, PG) == pinned, sql


STILL_READS = [
    "SELECT d FROM t WHERE d > 'today'",
    "SELECT CAST('today 10:00' AS TIMESTAMP)",
    "SELECT 'now()'::timestamp",
    "SELECT AGE(T1.birthday) FROM t AS T1",
    "SELECT AGE((T1.birthday)) FROM t AS T1",
    "SELECT timeofday()",
    "SELECT pg_catalog.now()",
    "SELECT name FROM t WHERE name = 'Apocalypse Now'",
    "SELECT $$now$$::date",
    "SELECT E'today'::date",
    "SELECT timestamp with time zone 'now'",
    "SELECT 'unterminated",
]


@pytest.mark.parametrize("sql", STILL_READS)
def test_reads_clock_reports_what_pinning_cannot_reach(sql: str) -> None:
    assert reads_clock(pin_clock(sql, NOW, PG), PG)


@pytest.mark.parametrize("sql", [sql for sql, _ in PINNED[:-2]])
def test_reads_clock_sees_every_pinned_form_before_pinning(sql: str) -> None:
    assert reads_clock(sql, PG)
    assert not reads_clock(pin_clock(sql, NOW, PG), PG)


NO_CLOCK = [
    "SELECT 1",
    "SELECT AGE(T1.a, T1.b), AGE(CAST(T1.a AS DATE), DATE '2020-01-01') FROM t AS T1",
    "SELECT AGE()",
    "SELECT nowhere, \"NOW\"(), 'snow', 'nowadays', 'epoch'::date FROM t",
    'SELECT "CURRENT_DATE" FROM t',
    "SELECT COUNT(*) FROM t WHERE x IN (1, 2)",
]


@pytest.mark.parametrize("sql", NO_CLOCK)
def test_reads_clock_ignores_lookalikes(sql: str) -> None:
    assert not reads_clock(sql, PG)
    assert pin_clock(sql, NOW, PG) == sql


def test_age_with_an_unbalanced_argument_list_counts_its_arguments() -> None:
    assert reads_clock("SELECT AGE(x", PG)
    assert not reads_clock("SELECT AGE(x, y", PG)


def test_pin_clock_refuses_sqlite_and_bad_instants() -> None:
    with pytest.raises(ValueError, match="sqlite_clock"):
        pin_clock("SELECT CURRENT_DATE", NOW, Engine.SQLITE)
    with pytest.raises(ValueError):
        pin_clock("SELECT CURRENT_DATE", "2026-10-16T12:00:00", PG)


def test_pin_clock_normalizes_the_instant() -> None:
    assert pin_clock("SELECT NOW()", "2026-10-16 1:2:3", PG) == (
        "SELECT TIMESTAMPTZ '2026-10-16 01:02:03+00'"
    )


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT CURRENT_DATE", True),
        ("SELECT date('now')", True),
        ("SELECT date('NOW', '+1 day')", True),
        ("SELECT date()", True),
        ("SELECT strftime('%Y')", True),
        ("SELECT julianday(d) - julianday('2020-01-01') FROM t", False),
        ("SELECT strftime('%Y', d), date(d, '+1 month') FROM t", False),
        ("SELECT \"now\", 'today' FROM t", False),
        ("SELECT 'unterminated", True),
    ],
)
def test_reads_clock_on_sqlite(sql: str, expected: bool) -> None:
    assert reads_clock(sql, Engine.SQLITE) is expected


@pytest.mark.postgres
def test_pinned_sql_runs_on_postgres_as_the_fixed_instant(pg_bird: Settings) -> None:
    sql = (
        "SELECT CURRENT_DATE, CURRENT_TIMESTAMP, LOCALTIMESTAMP, LOCALTIME, CURRENT_TIME, "
        "CAST('now' AS DATE), CAST('now' AS TIME), CAST('tomorrow' AS TIMESTAMP), "
        "EXTRACT(YEAR FROM AGE(CURRENT_DATE, DATE '2000-10-17'))"
    )
    pinned = pin_clock(sql, BENCHMARK_NOW, PG)
    assert not reads_clock(pinned, PG)
    with psycopg.connect(reader_conninfo(pg_bird, BIRD_DATABASE)) as conn:
        row = conn.execute(pinned).fetchone()
    assert row is not None
    fixed = datetime.strptime(BENCHMARK_NOW, "%Y-%m-%d %H:%M:%S")
    assert row[:4] == (fixed.date(), fixed.replace(tzinfo=UTC), fixed, fixed.time())
    assert row[4].replace(tzinfo=None) == fixed.time()
    assert row[5:8] == (fixed.date(), time(12), datetime(2026, 10, 17))
    assert row[8] == 25
    assert row[5] == date(2026, 10, 16)
