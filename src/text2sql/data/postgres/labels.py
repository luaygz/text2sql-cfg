"""PostgreSQL labels for the three PostgreSQL result tables (ADR-021).

- `bird_minidev_pg`: BIRD's official PostgreSQL gold, `data/bird/mini_dev_postgresql.json`
  (extracted from the pinned `minidev.zip` by `python -m text2sql.data.postgres load`), on the
  same 500 question ids and the same dev/test split as the SQLite table.
- `bird_arcwise_pg`: Arcwise-Plat-SQL gold transpiled from SQLite with sqlglot and kept only where
  it returns the SQLite gold's result on the same (Mini-Dev) data, `data/postgres/arcwise_pg.json`.
- `saas_pg`: the SaaS gold transpiled the same way and checked for every eval tenant, with the
  items sqlglot could not port written by hand, `data/postgres/saas_gold_pg.json`.

The two committed files are written by `python -m text2sql.data.postgres.gold`
(`text2sql.data.postgres.gold`).
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from text2sql.config import get_settings
from text2sql.data.bird import Difficulty, SplitName

ARCWISE_FILE: Final = "postgres/arcwise_pg.json"
SAAS_GOLD_FILE: Final = "postgres/saas_gold_pg.json"
MINIDEV_CHECK_FILE: Final = "postgres/minidev_pg_check.json"
MINIDEV_LABELS_FILE: Final = "bird/mini_dev_postgresql.json"

DropReason = Literal["sqlite_error", "sqlite_timeout", "pg_error", "pg_timeout", "result_differs"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MinidevPgLabel(_Frozen):
    """One row of BIRD's official PostgreSQL question file."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    question_id: int
    db_id: str
    question: str
    evidence: str
    gold_sql: str = Field(alias="SQL")
    difficulty: Difficulty


class ArcwisePgItem(_Frozen):
    question_id: int
    db_id: str
    gold_sql: str
    """The transpiled PostgreSQL gold."""
    dev_copy_differs: bool
    """The SQLite gold returns something else on the BIRD Dev copy, where the SQLite Arcwise table
    is scored, than on the Mini-Dev copy PostgreSQL holds (a data effect, not a transpile one)."""


class DroppedItem(_Frozen):
    question_id: str
    """Integer ids for BIRD, string ids for SaaS."""
    db_id: str
    reason: DropReason
    detail: str | None = None


class ArcwisePgFile(_Frozen):
    source: str
    method: str
    sqlglot_version: str
    clock: str
    """The fixed "now" both engines read while checking."""
    survivors_by_split: dict[SplitName, int]
    items: tuple[ArcwisePgItem, ...]
    dropped: tuple[DroppedItem, ...]


class SaasPgGold(_Frozen):
    id: str
    gold_sql: str
    """PostgreSQL gold with the same `:tenant_id` / `:user_id` placeholders as the SQLite gold."""
    method: Literal["sqlglot", "hand"]
    reason: str | None = None
    """Why sqlglot's output was replaced (hand-ported items only)."""


class SaasGoldPgFile(_Frozen):
    source: str
    method: str
    sqlglot_version: str
    items: tuple[SaasPgGold, ...]


class TextDifference(_Frozen):
    question_id: int
    field: str
    whitespace_only: bool
    sqlite: str
    postgres: str


class MinidevPgCheck(_Frozen):
    """BIRD's official PostgreSQL labels compared with the SQLite labels (report only)."""

    source: str
    gold_check: str
    counts: dict[str, int]
    """Questions per outcome of the gold check (`same_result` or a `DropReason`)."""
    question_ids: dict[str, list[str]]
    """Question ids per outcome other than `same_result`."""
    text_differences: tuple[TextDifference, ...]


def data_path(relative: str) -> Path:
    return get_settings().data_dir / relative


def _require(path: Path, command: str) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing; run `{command}`")
    return path


_Labels = TypeAdapter(list[MinidevPgLabel])


@cache
def _minidev_pg(path: Path) -> dict[int, MinidevPgLabel]:
    command = "uv run --frozen python -m text2sql.data.postgres load"
    labels: dict[int, MinidevPgLabel] = {}
    for row in _Labels.validate_json(_require(path, command).read_bytes()):
        if labels.setdefault(row.question_id, row) != row:
            raise ValueError(f"conflicting PostgreSQL labels for question {row.question_id}")
    return dict(sorted(labels.items()))


def load_minidev_pg() -> dict[int, MinidevPgLabel]:
    """BIRD's official PostgreSQL labels by question_id: 498 questions. The file is the first
    Mini-Dev release (ADR-003): rows 137 and 138 appear twice, byte-identical, and questions 119
    and 120, added in July 2025, have no PostgreSQL label."""
    return _minidev_pg(data_path(MINIDEV_LABELS_FILE))


@cache
def _arcwise_pg(path: Path) -> ArcwisePgFile:
    command = "uv run --frozen python -m text2sql.data.postgres.gold"
    return ArcwisePgFile.model_validate_json(_require(path, command).read_bytes())


def load_arcwise_pg() -> dict[int, ArcwisePgItem]:
    """The transpiled Arcwise-Plat-SQL gold that survived the check, by question_id."""
    return {i.question_id: i for i in _arcwise_pg(data_path(ARCWISE_FILE)).items}


@cache
def _saas_gold_pg(path: Path) -> SaasGoldPgFile:
    command = "uv run --frozen python -m text2sql.data.postgres.gold"
    return SaasGoldPgFile.model_validate_json(_require(path, command).read_bytes())


def load_saas_gold_pg() -> dict[str, str]:
    """PostgreSQL gold SQL by SaaS item id (every SaaS item that has gold)."""
    return {i.id: i.gold_sql for i in _saas_gold_pg(data_path(SAAS_GOLD_FILE)).items}
