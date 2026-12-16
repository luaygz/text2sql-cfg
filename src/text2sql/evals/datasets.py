"""Evaluation items for the result tables: original Mini-Dev, Arcwise-Plat-SQL and SaaS, each on
SQLite and on PostgreSQL.

Original Mini-Dev gold is scored on the Mini-Dev database package; Arcwise-Plat-SQL gold on the
BIRD Dev release, where Jin et al. checked it (ADR-003). The pipeline itself always runs on the
Mini-Dev package, so an Arcwise item whose question and evidence Arcwise left unchanged sends the
exact request of the original item and replays its responses from the cache at no cost. Only
the 125 reworded items need new calls.

The PostgreSQL tables (ADR-021) ask the same questions on the same splits against
`bird_minidev` and `saas_crm`. `bird_minidev_pg` uses BIRD's official PostgreSQL gold (498
questions, with BIRD's PostgreSQL wording of question and evidence); `bird_arcwise_pg` the
transpiled Arcwise gold that returned the SQLite gold's result (fewer items), scored on the
Mini-Dev data BIRD's dump holds; `saas_pg` the transpiled SaaS gold.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from text2sql.config import Engine, QueryMode
from text2sql.data.bird import BirdExample, bird_db_path, load_minidev, load_split
from text2sql.data.postgres import SAAS_TARGET, PgTarget, bird_target
from text2sql.data.postgres.labels import (
    ArcwisePgItem,
    load_arcwise_pg,
    load_minidev_pg,
    load_saas_gold_pg,
)
from text2sql.data.saas import DEFAULT_DB_PATH, SAAS_DB_ID
from text2sql.data.saas.evalset import SaasEvalItem, load_saas_eval
from text2sql.evals.records import Dataset, Split, is_saas

SAMPLE_SEED = 20261016
"""Seed of the `--limit` sample, so a limited run always picks the same questions."""

type GoldDatabase = Path | PgTarget
"""Where gold and predictions are executed for scoring: a SQLite file or a PostgreSQL schema."""


def gold_engine(gold_db: GoldDatabase) -> Engine:
    return Engine.POSTGRES if isinstance(gold_db, PgTarget) else Engine.SQLITE


@dataclass(frozen=True)
class BirdItem:
    question_id: str
    db_id: str
    question: str
    evidence: str
    gold_sql: str
    difficulty: str
    gold_db: GoldDatabase
    """Database the gold and the predicted SQL are executed on for scoring."""
    alternate_gold: str | None
    """For an original Mini-Dev item, the Arcwise-Plat-SQL gold: if it returns a different
    result, the original label is suspect."""

    @property
    def engine(self) -> Engine:
        return gold_engine(self.gold_db)


@dataclass(frozen=True)
class SaasItem:
    item: SaasEvalItem
    gold_db: GoldDatabase

    @property
    def question_id(self) -> str:
        return self.item.id

    @property
    def db_id(self) -> str:
        return SAAS_DB_ID

    @property
    def engine(self) -> Engine:
        return gold_engine(self.gold_db)

    @property
    def tenants(self) -> tuple[int, ...]:
        """Tenants to ask the question for; the requesting tenant first."""
        return tuple(self.item.eval_tenants) or (self.item.tenant_id,)


type EvalItem = BirdItem | SaasItem


def query_mode(dataset: Dataset) -> QueryMode:
    return QueryMode.TENANT if is_saas(dataset) else QueryMode.BENCHMARK


def load_items(dataset: Dataset, split: Split) -> list[EvalItem]:
    """Every item of one dataset split, in dataset order."""
    if dataset == "saas":
        return [SaasItem(item, DEFAULT_DB_PATH) for item in load_saas_eval(split=split)]
    if dataset == "saas_pg":
        return [_saas_pg(item) for item in load_saas_eval(split=split)]
    examples = load_minidev() if split == "all" else load_split(split)
    if dataset == "bird_minidev":
        return [_original(e) for e in examples]
    if dataset == "bird_minidev_pg":
        return _original_pg(examples)
    if dataset == "bird_arcwise_pg":
        kept = load_arcwise_pg()
        return [_arcwise_pg(e, kept[e.question_id]) for e in examples if e.question_id in kept]
    return [_arcwise(e) for e in examples if e.has_arcwise]


def _original(example: BirdExample) -> BirdItem:
    return BirdItem(
        question_id=str(example.question_id),
        db_id=example.db_id,
        question=example.question,
        evidence=example.evidence,
        gold_sql=example.gold_sql,
        difficulty=example.difficulty,
        gold_db=bird_db_path(example.db_id, "minidev"),
        alternate_gold=example.gold_sql_arcwise,
    )


def _original_pg(examples: Sequence[BirdExample]) -> list[EvalItem]:
    """Official PostgreSQL labels, which cover 498 of the 500 questions (not 119 and 120). The
    alternate gold is the transpiled Arcwise gold where it survived the check, so `gold_suspect`
    is only known for those questions."""
    labels = load_minidev_pg()
    corrected = load_arcwise_pg()
    items: list[EvalItem] = []
    for example in examples:
        label = labels.get(example.question_id)
        if label is None:
            continue
        arcwise = corrected.get(example.question_id)
        items.append(
            BirdItem(
                question_id=str(label.question_id),
                db_id=label.db_id,
                question=label.question,
                evidence=label.evidence,
                gold_sql=label.gold_sql,
                difficulty=label.difficulty,
                gold_db=bird_target(label.db_id),
                alternate_gold=None if arcwise is None else arcwise.gold_sql,
            )
        )
    return items


def _arcwise_inputs(example: BirdExample) -> tuple[str, str]:
    """Question and evidence of the Arcwise table: Arcwise's wording where it changed them."""
    question, evidence = example.question_arcwise, example.evidence_arcwise
    if question is None or evidence is None:
        raise ValueError(f"question {example.question_id} has no Arcwise-Plat-SQL label")
    if not example.arcwise_inputs_changed:
        return example.question, example.evidence
    return question, evidence


def _arcwise(example: BirdExample) -> BirdItem:
    question, evidence = _arcwise_inputs(example)
    if example.gold_sql_arcwise is None:
        raise ValueError(f"question {example.question_id} has no Arcwise-Plat-SQL label")
    return BirdItem(
        question_id=str(example.question_id),
        db_id=example.db_id,
        question=question,
        evidence=evidence,
        gold_sql=example.gold_sql_arcwise,
        difficulty=example.difficulty,
        gold_db=bird_db_path(example.db_id, "dev"),
        alternate_gold=None,
    )


def _arcwise_pg(example: BirdExample, corrected: ArcwisePgItem) -> BirdItem:
    question, evidence = _arcwise_inputs(example)
    return BirdItem(
        question_id=str(example.question_id),
        db_id=example.db_id,
        question=question,
        evidence=evidence,
        gold_sql=corrected.gold_sql,
        difficulty=example.difficulty,
        gold_db=bird_target(example.db_id),
        alternate_gold=None,
    )


def _saas_pg(item: SaasEvalItem) -> SaasItem:
    if item.gold_sql is None:
        return SaasItem(item, SAAS_TARGET)
    gold = load_saas_gold_pg().get(item.id)
    if gold is None:
        raise ValueError(f"{item.id} has no PostgreSQL gold; rebuild data/postgres/")
    return SaasItem(item.model_copy(update={"gold_sql": gold}), SAAS_TARGET)


def sample_items(items: Sequence[EvalItem], limit: int | None) -> list[EvalItem]:
    """A seeded sample of `limit` items (all of them for None), kept in dataset order."""
    if limit is None or limit >= len(items):
        return list(items)
    if limit < 1:
        raise ValueError(f"limit must be positive, got {limit}")
    picked = sorted(random.Random(SAMPLE_SEED).sample(range(len(items)), limit))
    return [items[i] for i in picked]
