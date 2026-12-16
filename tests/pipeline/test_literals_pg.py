"""The literal check on PostgreSQL: the same lookups, run as the reader role."""

from __future__ import annotations

import asyncio

import pytest

from text2sql.catalog.schema import Column, DatabaseSchema, Table
from text2sql.config import Settings
from text2sql.data.postgres import bird_target, reader_conninfo
from text2sql.pipeline.literals import (
    ComparedLiteral,
    ValueMismatch,
    compared_literals,
    find_mismatches_pg,
    literal_mismatches,
)
from text2sql.pipeline.resources import PgDatabase

SCHEMA = DatabaseSchema(
    db_id="superhero",
    tables=(
        Table("gender", (Column("id", "bigint"), Column("gender", "text"))),
        Table("superhero", (Column("id", "bigint"), Column("Full Name", "text"))),
    ),
)


def test_postgres_sql_is_parsed_in_its_dialect() -> None:
    sql = (
        'SELECT T1."Full Name" FROM superhero AS T1 JOIN gender AS T2 ON T1.id = T2.id '
        "WHERE T2.gender = 'male' AND T1.\"Full Name\" IN ('x') AND T1.id::text = 'y'"
    )
    assert compared_literals(sql, SCHEMA, dialect="postgres") == [
        ComparedLiteral("gender", "gender", "male", False),
        ComparedLiteral("superhero", "Full Name", "x", False),
    ]


@pytest.fixture(scope="module")
def superhero(pg_bird: Settings) -> PgDatabase:
    target = bird_target("superhero")
    return PgDatabase(reader_conninfo(pg_bird, target.database), target)


@pytest.mark.postgres
class TestLookups:
    def test_a_literal_in_the_wrong_case_is_reported_with_the_stored_value(
        self, superhero: PgDatabase
    ) -> None:
        compared = [ComparedLiteral("gender", "gender", "male", False)]
        assert find_mismatches_pg(superhero, compared, {}) == [
            ValueMismatch(compared[0], ("Male",), "case")
        ]

    def test_stored_literals_and_like_patterns_are_not_reported(
        self, superhero: PgDatabase
    ) -> None:
        compared = [
            ComparedLiteral("gender", "gender", "Male", False),
            ComparedLiteral("gender", "gender", "Female", True),
        ]
        assert find_mismatches_pg(superhero, compared, {}) == []

    def test_retrieved_values_are_offered_when_nothing_is_close(
        self, superhero: PgDatabase
    ) -> None:
        compared = [ComparedLiteral("gender", "gender", "woman", False)]
        found = find_mismatches_pg(superhero, compared, {("Gender", "Gender"): ["Female"]})
        assert found == [ValueMismatch(compared[0], ("Female",), "retrieved")]

    def test_a_failing_lookup_is_skipped_and_the_rest_still_run(
        self, superhero: PgDatabase
    ) -> None:
        compared = [
            ComparedLiteral("missing_table", "gender", "male", False),
            ComparedLiteral("gender", "gender", "male", False),
        ]
        assert [m.compared for m in find_mismatches_pg(superhero, compared, {})] == [compared[1]]

    def test_an_exhausted_budget_skips_the_lookups(self, superhero: PgDatabase) -> None:
        compared = [ComparedLiteral("gender", "gender", "male", False)]
        assert find_mismatches_pg(superhero, compared, {}, budget_s=0) == []

    def test_an_unreachable_server_skips_the_check(self, superhero: PgDatabase) -> None:
        dead = PgDatabase(superhero.conninfo.replace("port=55440", "port=1"), superhero.target)
        compared = [ComparedLiteral("gender", "gender", "male", False)]
        assert find_mismatches_pg(dead, compared, {}) == []

    def test_the_async_entry_point_dispatches_on_the_database(self, superhero: PgDatabase) -> None:
        sql = "SELECT id FROM gender WHERE gender = 'male'"
        found = asyncio.run(literal_mismatches(sql, SCHEMA, superhero, {}))
        assert [m.stored for m in found] == [("Male",)]
