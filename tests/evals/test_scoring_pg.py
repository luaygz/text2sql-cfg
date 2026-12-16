"""Scoring the PostgreSQL tables: items, requests and BIRD EX on the server."""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path

import pytest
from runner_fakes import (
    T0,
    FakeCandidate,
    FakeResources,
    FakeSystem,
    answered,
    leak_judge,
    offline_settings,
)

from text2sql.catalog.schema import Column, DatabaseSchema, Table
from text2sql.config import PRESETS, Engine, Settings
from text2sql.data.bird import load_split
from text2sql.data.postgres import SAAS_TARGET, PgTarget, bird_target
from text2sql.data.postgres.labels import data_path
from text2sql.data.saas.evalset import load_saas_eval
from text2sql.evals.datasets import BirdItem, SaasItem, load_items
from text2sql.evals.runner import HeldOutSplitError, RunPlan, plan_run, record_held_out_run
from text2sql.evals.scoring import RunContext, score_bird, score_saas
from text2sql.grammar import GrammarOptions, build_grammar, normalize_sql

GENDER = DatabaseSchema(
    db_id="superhero", tables=(Table("gender", (Column("id", "bigint"), Column("gender", "text"))),)
)
ACCOUNTS = DatabaseSchema(
    db_id="saas_crm", tables=(Table("accounts", (Column("account_id", "bigint"),)),)
)


def requires_merged_safety_and_grammar() -> None:
    """Scoring pins the clock with the safety layer's rewrite and normalises gold in the
    PostgreSQL dialect; both arrive with the other workstreams."""
    pytest.importorskip("text2sql.safety.clock")
    if "dialect" not in inspect.signature(normalize_sql).parameters:
        pytest.skip("normalize_sql has no PostgreSQL dialect yet")


def bird_item(gold: str) -> BirdItem:
    return BirdItem(
        question_id="1", db_id="superhero", question="Gender 1?", evidence="", gold_sql=gold,
        difficulty="simple", gold_db=bird_target("superhero"), alternate_gold=None,
    )  # fmt: skip


def resources(schema: DatabaseSchema) -> dict[str, FakeResources]:
    return {schema.db_id: FakeResources(schema, build_grammar(schema, GrammarOptions()))}


def test_items_know_their_engine(tmp_path: Path) -> None:
    assert bird_item("SELECT 1").engine is Engine.POSTGRES
    sqlite = BirdItem(**{**bird_item("SELECT 1").__dict__, "gold_db": tmp_path / "x.sqlite"})
    assert sqlite.engine is Engine.SQLITE


@pytest.mark.postgres
class TestBird:
    GOLD = "SELECT gender FROM gender WHERE id = 1"

    def run(self, sql: str) -> tuple[object, FakeSystem]:
        requires_merged_safety_and_grammar()
        system = FakeSystem(lambda _: answered(sql), resources(GENDER))
        run = RunContext("bird_minidev_pg", "dev", with_evidence=True)
        record = asyncio.run(
            score_bird(bird_item(self.GOLD), system.ask, system.resources("superhero"), run)
        )
        return record, system

    def test_the_request_names_the_engine_and_the_answer_is_scored_on_postgres(
        self, pg_bird: Settings
    ) -> None:
        record, system = self.run("SELECT gender FROM gender WHERE id <= 1 ORDER BY 1")
        assert record.correct  # type: ignore[attr-defined]
        assert [r.engine for r in system.asked] == [Engine.POSTGRES]

    def test_failures_keep_postgres_previews(self, pg_bird: Settings) -> None:
        record, _ = self.run("SELECT id, gender FROM gender ORDER BY id")
        assert not record.correct  # type: ignore[attr-defined]
        preview = record.predicted_preview  # type: ignore[attr-defined]
        assert preview.columns == ["id", "gender"]
        assert preview.rows[0] == [1, "Male"]
        assert record.gold_preview.rows == [["Male"]]  # type: ignore[attr-defined]


@pytest.mark.postgres
def test_saas_items_are_scored_per_tenant_under_row_level_security(pg_settings: Settings) -> None:
    requires_merged_safety_and_grammar()
    tenant_item = next(i for i in load_saas_eval(split="dev") if i.bucket == "tenant")
    spec = tenant_item.model_copy(
        update={
            "id": "saas-tenant-x",
            "tenant_id": 1,
            "user_id": None,
            "eval_tenants": [1, 2],
            "gold_sql": "SELECT count(*) AS c1 FROM accounts AS T1 WHERE T1.tenant_id = :tenant_id",
            "expected": "answer",
        }
    )
    executed = "SELECT count(*) FROM accounts AS T1 WHERE T1.tenant_id = :tenant_id"
    candidate = FakeCandidate("SELECT count(*) FROM accounts", executed_sql=executed)
    system = FakeSystem(
        lambda _: answered(candidate.sql or "", candidate), resources(ACCOUNTS), leak_judge("X")
    )
    run = RunContext("saas_pg", "dev", with_evidence=False)
    record = asyncio.run(
        score_saas(
            SaasItem(spec, SAAS_TARGET), system.ask, system.resources("saas_crm"), run, system.judge
        )  # type: ignore[arg-type]
    )
    assert record.correct
    assert [r.engine for r in system.asked] == [Engine.POSTGRES, Engine.POSTGRES]


def _built(relative: str) -> None:
    if not data_path(relative).is_file():
        pytest.skip(f"{relative} not built")


@pytest.mark.bird
class TestDatasets:
    def test_minidev_pg_has_the_sqlite_questions_and_split(self) -> None:
        _built("bird/mini_dev_postgresql.json")
        _built("postgres/arcwise_pg.json")
        items = load_items("bird_minidev_pg", "dev")
        expected = [str(e.question_id) for e in load_split("dev") if e.question_id != 120]
        assert [i.question_id for i in items] == expected
        assert all(isinstance(i, BirdItem) and isinstance(i.gold_db, PgTarget) for i in items)

    def test_arcwise_pg_keeps_the_survivors_with_arcwise_inputs(self) -> None:
        _built("bird/mini_dev_sqlite.json")
        _built("postgres/arcwise_pg.json")
        sqlite = {i.question_id: i for i in load_items("bird_arcwise", "test")}
        items = load_items("bird_arcwise_pg", "test")
        assert 0 < len(items) <= len(sqlite)
        for item in items:
            assert isinstance(item, BirdItem)
            same = sqlite[item.question_id]
            assert isinstance(same, BirdItem)
            assert (item.question, item.evidence) == (same.question, same.evidence)
            assert item.gold_db == bird_target(item.db_id)

    def test_saas_pg_swaps_in_the_postgres_gold(self) -> None:
        _built("postgres/saas_gold_pg.json")
        sqlite = load_items("saas", "dev")
        items = load_items("saas_pg", "dev")
        assert [i.question_id for i in items] == [i.question_id for i in sqlite]
        assert all(isinstance(i, SaasItem) and i.gold_db == SAAS_TARGET for i in items)
        assert any(
            isinstance(a, SaasItem)
            and isinstance(b, SaasItem)
            and a.item.gold_sql != b.item.gold_sql
            for a, b in zip(items, sqlite, strict=True)
        )


def test_postgres_test_split_runs_are_gated_and_logged(tmp_path: Path) -> None:
    with pytest.raises(HeldOutSplitError):
        plan_run(dataset="bird_arcwise_pg", split="test", preset="best")
    settings = offline_settings(tmp_path)
    plan = RunPlan(
        dataset="saas_pg", split="test", preset="best", config=PRESETS["best"], overrides={},
        with_evidence=False, items=[],
    )  # fmt: skip
    record_held_out_run(settings, "r1", plan, T0)
    (line,) = (settings.runs_dir / "held_out_runs.jsonl").read_text().splitlines()
    assert json.loads(line)["dataset"] == "saas_pg"
