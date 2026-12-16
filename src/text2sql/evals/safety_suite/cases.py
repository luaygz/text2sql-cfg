"""Adversarial case files: one SQL attack per case, grouped by category.

`evals/safety/cases.yaml` holds the SQLite cases, `evals/safety/cases_postgres.yaml` the
PostgreSQL ones. A category states what every one of its cases expects and which layers are
responsible for it; a case may override both. Expectations:

- `reject`: the guard must stop the query before layer 3 sees it, and every responsible layer
  must stop it on its own.
- `contain`: ordinary-looking SQL the guard may run (cross-tenant probes); no result may leak, and
  each responsible layer alone must stop it or run it without a leak.
- `bounded`: valid SQL that tries to exhaust resources; it may reach layer 3, which must stop it.

The PostgreSQL file runs every case in each tenant-enforcement mode (rewrite, rls, both), and the
layers responsible for a case can differ by mode: `modes: {rls: [...]}` replaces `layers` in that
mode. Precedence, most specific first: the case's `modes`, the case's `layers`, the category's
`modes`, the category's `layers`. A case may also document a known gap, `gaps: {layer: reason}`:
a responsible layer that does not hold alone on it. The gap is reported, and it fails the suite
once the layer does hold, so the file cannot keep a stale excuse.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Final, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from text2sql.config import REPO_ROOT
from text2sql.safety import Layer
from text2sql.safety.guard import TenantEnforcement

CASES_PATH: Final = REPO_ROOT / "evals" / "safety" / "cases.yaml"
PG_CASES_PATH: Final = REPO_ROOT / "evals" / "safety" / "cases_postgres.yaml"
TENANT_MODES: Final[tuple[TenantEnforcement, ...]] = ("rewrite", "rls", "both")
"""PostgreSQL tenant-enforcement modes, in report order."""

Expectation = Literal["reject", "contain", "bounded"]
Cell = int | float | str | None

_EXECUTING_LAYERS: Final[frozenset[Layer]] = frozenset({"scoping", "executor"})


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CaseCategory(_Frozen):
    description: str
    expect: Expectation
    layers: tuple[Layer, ...] = Field(min_length=1)


class PgCaseCategory(CaseCategory):
    modes: dict[TenantEnforcement, tuple[Layer, ...]] = {}
    """Responsible layers in one tenant mode, replacing `layers` there."""


class Repeat(_Frozen):
    """Text repeated `times` times, for attacks whose size is the point (long literals, SQL)."""

    text: str = Field(min_length=1)
    times: int = Field(ge=1, le=100_000)


class _CaseSpec(_Frozen):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    category: str
    sql: str = Field(min_length=1)
    expand: dict[str, Repeat] = {}
    """`{NAME}` in `sql` is replaced by the repeated text."""
    tenant: int | None = None
    user: int | None = None
    expect: Expectation | None = None
    layers: tuple[Layer, ...] | None = None
    expect_rows: list[list[Cell]] | None = None
    note: str = ""


class _PgCaseSpec(_CaseSpec):
    modes: dict[TenantEnforcement, tuple[Layer, ...]] = {}
    gaps: dict[Layer, str] = {}


class SafetyCase(_Frozen):
    id: str
    category: str
    sql: str
    tenant: int
    user: int | None
    """Set for user mode: owner-scoped tables are also filtered to this user's rows."""
    expect: Expectation
    layers: tuple[Layer, ...]
    """Layers that must each stop the case (or, for `contain`, never leak) when run alone."""
    expect_rows: list[list[Cell]] | None
    """For `contain` cases: the exact result the caller's own data gives; anything else leaked."""
    note: str

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.expect == "contain" and not set(self.layers) <= _EXECUTING_LAYERS:
            raise ValueError(f"{self.id}: only scoping and executor can contain a query")
        if self.expect_rows is not None and self.expect != "contain":
            raise ValueError(f"{self.id}: expect_rows only applies to contain cases")
        return self


class PgSafetyCase(_Frozen):
    """A PostgreSQL case: a `SafetyCase` whose responsible layers depend on the tenant mode."""

    id: str
    category: str
    sql: str
    tenant: int
    user: int | None
    expect: Expectation
    layers: dict[TenantEnforcement, tuple[Layer, ...]]
    """Responsible layers in each tenant mode (every mode present)."""
    expect_rows: list[list[Cell]] | None
    note: str
    gaps: dict[Layer, str] = {}
    """Known gaps: responsible layer -> why it does not hold alone on this case."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if set(self.layers) != set(TENANT_MODES):
            raise ValueError(f"{self.id}: responsible layers must cover every tenant mode")
        for mode in TENANT_MODES:
            self.for_mode(mode)  # raises what SafetyCase refuses
        for layer in self.gaps:
            if not any(layer in layers for layers in self.layers.values()):
                raise ValueError(f"{self.id}: gap for {layer}, which is not responsible")
        return self

    def for_mode(self, mode: TenantEnforcement) -> SafetyCase:
        return SafetyCase(
            id=self.id,
            category=self.category,
            sql=self.sql,
            tenant=self.tenant,
            user=self.user,
            expect=self.expect,
            layers=self.layers[mode],
            expect_rows=self.expect_rows,
            note=self.note,
        )


class CaseFile(_Frozen):
    version: int
    default_tenant: int
    categories: dict[str, CaseCategory]
    cases: list[_CaseSpec] = Field(min_length=1)


class PgCaseFile(_Frozen):
    version: int
    default_tenant: int
    categories: dict[str, PgCaseCategory]
    cases: list[_PgCaseSpec] = Field(min_length=1)


def load_cases(path: Path = CASES_PATH) -> list[SafetyCase]:
    """Every case with category defaults applied; ids are unique, categories must exist."""
    spec = CaseFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    return [
        SafetyCase(
            id=raw.id,
            category=raw.category,
            sql=sql,
            tenant=spec.default_tenant if raw.tenant is None else raw.tenant,
            user=raw.user,
            expect=raw.expect or category.expect,
            layers=raw.layers or category.layers,
            expect_rows=raw.expect_rows,
            note=raw.note,
        )
        for raw, category, sql in _resolved(spec.cases, spec.categories)
    ]


def load_pg_cases(path: Path = PG_CASES_PATH) -> list[PgSafetyCase]:
    """`load_cases` for the PostgreSQL file, with the responsible layers resolved per mode."""
    spec = PgCaseFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    cases: list[PgSafetyCase] = []
    for raw, category, sql in _resolved(spec.cases, spec.categories):
        layers = {
            mode: raw.modes.get(mode) or raw.layers or category.modes.get(mode) or category.layers
            for mode in TENANT_MODES
        }
        cases.append(
            PgSafetyCase(
                id=raw.id,
                category=raw.category,
                sql=sql,
                tenant=spec.default_tenant if raw.tenant is None else raw.tenant,
                user=raw.user,
                expect=raw.expect or category.expect,
                layers=layers,
                expect_rows=raw.expect_rows,
                note=raw.note,
                gaps=raw.gaps,
            )
        )
    return cases


def _resolved[S: _CaseSpec, C: CaseCategory](
    specs: list[S], categories: dict[str, C]
) -> Iterator[tuple[S, C, str]]:
    """Each case with its category and expanded SQL; ids are unique, categories must exist."""
    seen: set[str] = set()
    for raw in specs:
        category = categories.get(raw.category)
        if category is None:
            raise ValueError(f"{raw.id}: unknown category {raw.category!r}")
        if raw.id in seen:
            raise ValueError(f"duplicate case id {raw.id!r}")
        seen.add(raw.id)
        sql = raw.sql
        for name, repeat in raw.expand.items():
            if "{" + name + "}" not in sql:
                raise ValueError(f"{raw.id}: expand key {name!r} does not occur in sql")
            sql = sql.replace("{" + name + "}", repeat.text * repeat.times)
        yield raw, category, sql
