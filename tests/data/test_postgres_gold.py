"""PostgreSQL gold: the SQLite-to-PostgreSQL rewrites and the committed label files."""

from __future__ import annotations

import json

import pytest

from text2sql.catalog.schema import Column, DatabaseSchema, Table
from text2sql.config import Settings, get_settings
from text2sql.data.postgres import BIRD_DATABASE, bird_target, reader_conninfo
from text2sql.data.postgres.gold import SAAS_HAND_PORTED, transpile
from text2sql.data.postgres.labels import (
    ARCWISE_FILE,
    MINIDEV_CHECK_FILE,
    SAAS_GOLD_FILE,
    ArcwisePgFile,
    MinidevPgCheck,
    SaasGoldPgFile,
    data_path,
)
from text2sql.evals.pg_metric import execute_readonly_pg

SCHEMA = DatabaseSchema(
    db_id="shop",
    tables=(
        Table(
            "frpm",
            (
                Column("cdscode", "text"),
                Column("Enrollment (K-12)", "double precision"),
                Column("opened", "date"),
                Column("name", "text"),
            ),
        ),
        Table("player", (Column("id", "bigint"), Column("name", "text"))),
        Table("order", (Column("id", "bigint"),)),
    ),
)


def pg(sqlite_sql: str) -> str:
    return transpile(sqlite_sql, SCHEMA)


class TestTranspile:
    def test_identifiers_resolve_case_insensitively_to_stored_names(self) -> None:
        assert pg('SELECT `CDSCode`, "Enrollment (k-12)" FROM "FRPM"') == (
            'SELECT "cdscode", "Enrollment (K-12)" FROM "frpm"'
        )
        assert pg("SELECT T1.CDSCode FROM frpm AS T1") == "SELECT T1.cdscode FROM frpm AS T1"

    def test_quoted_alias_qualifiers_fold_like_their_definitions(self) -> None:
        assert pg("SELECT `T1`.name FROM player AS T1") == "SELECT T1.name FROM player AS T1"
        assert pg('SELECT "Player".name FROM player') == 'SELECT "player".name FROM player'

    def test_reserved_names_stay_quoted(self) -> None:
        assert pg("SELECT id FROM `order`") == 'SELECT id FROM "order"'

    def test_real_is_an_eight_byte_float(self) -> None:
        assert pg("SELECT CAST(name AS REAL) FROM player") == (
            "SELECT CAST(name AS DOUBLE PRECISION) FROM player"
        )

    def test_round_with_digits_rounds_a_numeric(self) -> None:
        assert pg("SELECT ROUND(id, 2), ROUND(id) FROM player") == (
            "SELECT ROUND(CAST(id AS DECIMAL), 2), ROUND(id) FROM player"
        )

    def test_summed_comparisons_are_integers(self) -> None:
        assert pg("SELECT SUM(name = 'a'), AVG(id > 1), SUM(id) FROM player") == (
            "SELECT SUM(CAST(name = 'a' AS INT)), AVG(CAST(id > 1 AS INT)), SUM(id) FROM player"
        )

    def test_like_compares_the_text_form_of_non_text_columns(self) -> None:
        assert pg("SELECT 1 FROM frpm WHERE opened LIKE '2012%' AND name LIKE 'A%'") == (
            "SELECT 1 FROM frpm WHERE CAST(opened AS TEXT) LIKE '2012%' AND name LIKE 'A%'"
        )

    def test_julian_days_and_now(self) -> None:
        assert pg("SELECT JULIANDAY('now') - JULIANDAY(T1.Opened) FROM frpm AS T1") == (
            "SELECT (CAST(EXTRACT(EPOCH FROM CAST(CURRENT_TIMESTAMP AS TIMESTAMP)) AS DOUBLE "
            "PRECISION) / 86400 + 2440587.5) - (CAST(EXTRACT(EPOCH FROM CAST(T1.opened AS "
            "TIMESTAMP)) AS DOUBLE PRECISION) / 86400 + 2440587.5) FROM frpm AS T1"
        )
        # Modifiers have no direct spelling: left for the check to reject.
        assert "JULIANDAY" in pg("SELECT JULIANDAY(opened, '+1 day') FROM frpm")

    def test_identity_placeholders_are_kept(self) -> None:
        assert pg("SELECT id FROM player WHERE id = :tenant_id AND name = ':user_id'") == (
            "SELECT id FROM player WHERE id = :tenant_id AND name = ':user_id'"
        )


def _file(relative: str) -> str:
    path = data_path(relative)
    if not path.is_file():
        pytest.skip(f"{path} not built")
    return path.read_text(encoding="utf-8")


class TestCommittedFiles:
    def test_arcwise_file_counts_are_consistent(self) -> None:
        built = ArcwisePgFile.model_validate_json(_file(ARCWISE_FILE))
        kept = {i.question_id for i in built.items}
        assert sum(built.survivors_by_split.values()) == len(kept) == len(built.items)
        assert not kept & {int(d.question_id) for d in built.dropped}
        assert len(kept) + len(built.dropped) == 498
        assert built.clock == "2026-10-16 12:00:00"

    def test_every_saas_gold_item_has_a_postgres_port(self) -> None:
        built = SaasGoldPgFile.model_validate_json(_file(SAAS_GOLD_FILE))
        from text2sql.data.saas.evalset import load_saas_eval

        with_gold = {i.id for i in load_saas_eval() if i.gold_sql is not None}
        assert {i.id for i in built.items} == with_gold
        assert {i.id for i in built.items if i.method == "hand"} == set(SAAS_HAND_PORTED)
        assert all(i.reason for i in built.items if i.method == "hand")
        assert all(":tenant_id" in i.gold_sql for i in built.items)

    def test_files_are_stable_json(self) -> None:
        for relative in (ARCWISE_FILE, SAAS_GOLD_FILE, MINIDEV_CHECK_FILE):
            text = _file(relative)
            assert text == json.dumps(json.loads(text), indent=1, ensure_ascii=False) + "\n"
        check = MinidevPgCheck.model_validate_json(_file(MINIDEV_CHECK_FILE))
        assert sum(check.counts.values()) == 500


@pytest.mark.postgres
def test_survivors_still_run_on_the_server(pg_bird: Settings) -> None:
    """A sample of the committed survivors executes as the reader role."""
    built = ArcwisePgFile.model_validate_json(_file(ARCWISE_FILE))
    conninfo = reader_conninfo(pg_bird, BIRD_DATABASE)
    for item in built.items[::50]:
        execute_readonly_pg(item.gold_sql, conninfo, bird_target(item.db_id), timeout_s=30)
    assert get_settings().data_dir == pg_bird.data_dir
