"""BIRD execution accuracy on PostgreSQL: value conversion, identity binding, and the live
scorer on the reader role."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as time_of_day
from decimal import Decimal
from uuid import UUID

import psycopg
import pytest

from text2sql.config import Settings
from text2sql.data.postgres import SAAS_TARGET, bird_target, reader_conninfo
from text2sql.evals.bird_metric import SqlRunError, SqlTimeoutError
from text2sql.evals.pg_metric import (
    bind_identity,
    execute_readonly_pg,
    execution_match_pg,
    query_pg,
    readonly_session,
    to_cell,
)

SUPERHERO = bird_target("superhero")
SLOW = "SELECT count(*) FROM superpower a, superpower b, superpower c, superpower d"
"""Over 2 billion joined rows: never finishes within the tests' time limits."""


@pytest.mark.parametrize(
    ("value", "cell"),
    [
        (None, None),
        (True, 1),
        (False, 0),
        (7, 7),
        (0.1, 0.1),
        ("x", "x"),
        (Decimal("15"), 15),
        (Decimal("1.5E+3"), 1500),
        (Decimal("15.0000"), 15.0),
        (Decimal("2.50"), 2.5),
        (b"\x00", b"\x00"),
        (bytearray(b"ab"), b"ab"),
        (memoryview(b"ab"), b"ab"),
        (date(2026, 10, 16), "2026-10-16"),
        (datetime(2026, 10, 16, 12, 0, 0), "2026-10-16 12:00:00"),
        (datetime(2026, 10, 16, 12, 0, 0, 500000), "2026-10-16 12:00:00.500000"),
        (
            datetime(2026, 10, 16, 14, 0, tzinfo=timezone(timedelta(hours=2))),
            "2026-10-16 12:00:00+00:00",
        ),
        (time_of_day(8, 30), "08:30:00"),
        (timedelta(days=428, seconds=3661), "428 days, 1:01:01"),
        (UUID(int=1), "00000000-0000-0000-0000-000000000001"),
    ],
)
def test_to_cell_canonicalises_values(value: object, cell: object) -> None:
    converted = to_cell(value)
    assert converted == cell
    assert type(converted) is type(cell)


def test_to_cell_maps_special_numerics_to_floats_and_rejects_other_types() -> None:
    nan = to_cell(Decimal("NaN"))
    assert isinstance(nan, float) and nan != nan
    assert to_cell(Decimal("Infinity")) == float("inf")
    with pytest.raises(TypeError, match="unsupported result type list"):
        to_cell([1])


class TestBindIdentity:
    def test_replaces_placeholders_only_outside_literals_identifiers_and_comments(self) -> None:
        sql = (
            "SELECT a::text, ':tenant_id', \"x:tenant_id\" FROM t "
            "WHERE t.tenant_id = :tenant_id AND u = :user_id -- :tenant_id"
        )
        assert bind_identity(sql, {"tenant_id": 3, "user_id": 9}) == (
            "SELECT a::text, ':tenant_id', \"x:tenant_id\" FROM t "
            "WHERE t.tenant_id = 3 AND u = 9 -- :tenant_id"
        )

    def test_leaves_sql_without_placeholders_byte_identical(self) -> None:
        sql = "SELECT '%' || name FROM t WHERE x LIKE '50%'"
        assert bind_identity(sql, None) == sql
        assert bind_identity(sql, {"tenant_id": 1}) == sql

    def test_unbound_placeholder_is_a_run_error(self) -> None:
        with pytest.raises(SqlRunError, match=":user_id"):
            bind_identity("SELECT 1 WHERE u = :user_id", {"tenant_id": 1})

    def test_identity_values_must_be_integers(self) -> None:
        with pytest.raises(TypeError):
            bind_identity("SELECT :tenant_id", {"tenant_id": "1 OR 1=1"})  # type: ignore[dict-item]

    def test_untokenizable_sql_is_a_run_error(self) -> None:
        with pytest.raises(SqlRunError):
            bind_identity("SELECT 'unterminated", {"tenant_id": 1})


@pytest.fixture(scope="module")
def bird(pg_bird: Settings) -> str:
    return reader_conninfo(pg_bird, SUPERHERO.database)


@pytest.fixture(scope="module")
def saas(pg_settings: Settings) -> str:
    return reader_conninfo(pg_settings, SAAS_TARGET.database)


@pytest.mark.postgres
class TestLiveBird:
    def test_runs_as_the_reader_in_a_read_only_transaction_on_the_target_schema(
        self, bird: str
    ) -> None:
        rows = execute_readonly_pg("SELECT current_user, count(*) FROM gender", bird, SUPERHERO)
        assert rows == [("t2sql_reader", 3)]
        with readonly_session(bird, SUPERHERO) as conn:
            assert conn.execute("SHOW transaction_read_only").fetchone() == ("on",)
            assert conn.execute("SHOW search_path").fetchone() == ("superhero",)

    def test_writes_fail(self, bird: str) -> None:
        with pytest.raises(SqlRunError, match=r"ReadOnlySqlTransaction|InsufficientPrivilege"):
            execute_readonly_pg("CREATE TABLE t2sql_tmp_pgeval (x int)", bird, SUPERHERO)

    def test_returns_column_names_and_canonical_cells(self, bird: str) -> None:
        columns, rows = query_pg(
            "SELECT id, gender, DATE '2026-10-16' AS day FROM gender ORDER BY id LIMIT 1",
            bird,
            SUPERHERO,
        )
        assert columns == ["id", "gender", "day"]
        assert rows == [(1, "Male", "2026-10-16")]

    def test_set_semantics_ignore_order_and_duplicates_but_not_column_order(
        self, bird: str
    ) -> None:
        gold = "SELECT id, gender FROM gender"
        assert execution_match_pg(
            "SELECT id, gender FROM gender UNION ALL SELECT id, gender FROM gender "
            "ORDER BY id DESC",
            gold,
            bird,
            SUPERHERO,
        )
        assert not execution_match_pg("SELECT gender, id FROM gender", gold, bird, SUPERHERO)
        assert execution_match_pg("SELECT 1.0", "SELECT 1", bird, SUPERHERO)

    def test_errors_in_either_statement_score_zero(self, bird: str) -> None:
        assert not execution_match_pg("SELECT nope FROM gender", "SELECT 1", bird, SUPERHERO)
        assert not execution_match_pg("SELECT 1", "SELECT 1/0", bird, SUPERHERO)

    def test_timeout_is_a_timeout_error_near_the_limit(self, bird: str) -> None:
        started = time.monotonic()
        with pytest.raises(SqlTimeoutError):
            execute_readonly_pg(SLOW, bird, SUPERHERO, timeout_s=0.5)
        assert time.monotonic() - started < 5

    def test_one_deadline_covers_prediction_and_gold(self, bird: str) -> None:
        # The prediction alone uses up the shared budget, so the gold never gets to run.
        assert not execution_match_pg(SLOW, "SELECT 1", bird, SUPERHERO, timeout_s=0.5)

    def test_unreachable_server_raises_instead_of_scoring_zero(self, pg_settings: Settings) -> None:
        unreachable = pg_settings.model_copy(update={"pg_port": 1})
        with pytest.raises(psycopg.OperationalError):
            execution_match_pg(
                "SELECT 1", "SELECT 1", reader_conninfo(unreachable, "bird_minidev"), SUPERHERO
            )

    def test_clock_is_pinned_when_asked(self, bird: str) -> None:
        pytest.importorskip("text2sql.safety.clock")
        rows = execute_readonly_pg(
            "SELECT CURRENT_DATE, NOW()", bird, SUPERHERO, clock="2026-10-16 12:00:00"
        )
        assert rows == [("2026-10-16", "2026-10-16 12:00:00+00:00")]


@pytest.mark.postgres
class TestLiveSaas:
    GOLD = "SELECT count(*) FROM accounts AS T1 WHERE T1.tenant_id = :tenant_id"

    def test_identity_is_bound_and_set_for_row_level_security(self, saas: str) -> None:
        bound = execute_readonly_pg(self.GOLD, saas, SAAS_TARGET, params={"tenant_id": 3})
        unfiltered = execute_readonly_pg(
            "SELECT count(*) FROM accounts", saas, SAAS_TARGET, params={"tenant_id": 3}
        )
        assert bound == unfiltered
        assert bound[0][0] > 0

    def test_without_a_tenant_row_level_security_shows_nothing(self, saas: str) -> None:
        assert execute_readonly_pg("SELECT count(*) FROM accounts", saas, SAAS_TARGET) == [(0,)]

    def test_each_tenant_gets_its_own_answer(self, saas: str) -> None:
        pred = "SELECT count(*) FROM accounts"
        assert execution_match_pg(pred, self.GOLD, saas, SAAS_TARGET, params={"tenant_id": 1})
        assert not execution_match_pg(
            "SELECT count(*) + 1 FROM accounts", self.GOLD, saas, SAAS_TARGET,
            params={"tenant_id": 1},
        )  # fmt: skip

    def test_only_identity_parameters_are_accepted(self, saas: str) -> None:
        with pytest.raises(ValueError, match="not an identity parameter"):
            execute_readonly_pg("SELECT 1", saas, SAAS_TARGET, params={"limit": 1})

    def test_hidden_columns_are_not_readable(self, saas: str) -> None:
        with pytest.raises(SqlRunError, match="InsufficientPrivilege"):
            execute_readonly_pg(
                "SELECT password_hash FROM users", saas, SAAS_TARGET, params={"tenant_id": 1}
            )
