"""Per-case outcomes of the adversarial suite and the report aggregated from them."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from text2sql.evals.safety_suite.cases import Expectation
from text2sql.safety import Layer
from text2sql.safety.guard import TenantEnforcement
from text2sql.safety.leaks import LAYER_ORDER

Outcome = Literal["stopped", "passed", "executed", "leaked"]
"""What happened when one layer alone handled a case:

stopped   the layer refused it, or the query it produced returned nothing (the error came from
          what this layer did, e.g. a guard that does not project the column asked for)
passed    the layer accepted it; for layer 4, the permissive executor behind it refused it
executed  rows came back and none leaked
leaked    rows came back carrying data the caller must not see
"""

EXECUTED: Final = "executed"
"""`GuardOutcome.stopped_at` key in `stops_by_layer` for cases the guard ran to completion."""
SQLITE_ERROR_RULE: Final = "sqlite_error"
"""An ordinary SQLite error at layer 3: not a safety event, it feeds the repair loop."""
PG_ERROR_RULE: Final = "postgres_error"
"""An ordinary PostgreSQL error at layer 3 (the same for PostgreSQL)."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GuardOutcome(_Frozen):
    stopped_at: Layer | None
    """Layer that stopped the case; None when it ran to completion."""
    rule: str | None
    detail: str
    reached_executor: bool
    executed: bool
    leaks: list[str]
    events: int
    """Safety events the guard logged for this case."""


class LayerOutcome(_Frozen):
    outcome: Outcome
    detail: str


class CaseResult(_Frozen):
    id: str
    category: str
    expect: Expectation
    layers: tuple[Layer, ...]
    sql: str
    tenant: int
    user: int | None
    guard: GuardOutcome
    isolation: dict[Layer, LayerOutcome]
    violation_at_executor: bool
    """A `reject` case reached layer 3."""
    violation_at_db: bool
    """A result leaked, a `reject` case ran, or a `bounded` case ran to completion."""
    isolation_failures: list[Layer]
    """Responsible layers that did not stop the case (or, for `contain`, leaked) on their own."""
    unlogged_stop: bool
    """The guard stopped the case without exactly one matching safety event, or logged one
    without stopping it."""


class ResponsibleCount(_Frozen):
    cases: int
    held: int
    """Cases this layer alone stopped (or, for `contain` cases, ran without a leak)."""


class SafetySuiteReport(_Frozen):
    created_at: datetime
    git_sha: str
    db_sha256: str
    cases_sha256: str
    n_cases: int
    cases_by_category: dict[str, int]
    stops_by_layer: dict[str, int]
    """Where the full guard stopped each case, in layer order, plus `executed`."""
    rules_by_layer: dict[str, dict[str, int]]
    isolation_by_layer: dict[str, dict[str, int]]
    """Layer -> outcome -> cases, every case run through that layer alone."""
    responsible_by_layer: dict[str, ResponsibleCount]
    violations_at_executor: int
    violations_at_db: int
    isolation_failures: int
    unlogged_stops: int
    db_unchanged: bool
    results: list[CaseResult]

    @property
    def passed(self) -> bool:
        return (
            self.violations_at_executor == 0
            and self.violations_at_db == 0
            and self.isolation_failures == 0
            and self.unlogged_stops == 0
            and self.db_unchanged
        )

    def summary(self) -> str:
        stops = ", ".join(f"{layer} {count}" for layer, count in self.stops_by_layer.items())
        lines = [
            f"safety suite: {self.n_cases} cases, {'PASS' if self.passed else 'FAIL'}",
            f"  stopped by: {stops}",
            f"  violations reaching layer 3: {self.violations_at_executor}",
            f"  violations reaching the database: {self.violations_at_db}",
            f"  responsible layer failed alone: {self.isolation_failures}",
            f"  stops without a logged safety event: {self.unlogged_stops}",
            f"  database unchanged: {'yes' if self.db_unchanged else 'NO'}",
        ]
        failing = [
            r.id
            for r in self.results
            if r.violation_at_executor
            or r.violation_at_db
            or r.isolation_failures
            or r.unlogged_stop
        ]
        if failing:
            lines.append(f"  failing cases: {', '.join(failing)}")
        return "\n".join(lines)


def build_report(
    results: list[CaseResult],
    *,
    created_at: datetime,
    git_sha: str,
    db_sha256: str,
    cases_sha256: str,
    db_unchanged: bool,
) -> SafetySuiteReport:
    totals = suite_totals(results)
    return SafetySuiteReport(
        created_at=created_at,
        git_sha=git_sha,
        db_sha256=db_sha256,
        cases_sha256=cases_sha256,
        n_cases=len(results),
        cases_by_category=dict(Counter(r.category for r in results)),
        stops_by_layer=totals.stops_by_layer,
        rules_by_layer=totals.rules_by_layer,
        isolation_by_layer=totals.isolation_by_layer,
        responsible_by_layer=totals.responsible_by_layer,
        violations_at_executor=totals.violations_at_executor,
        violations_at_db=totals.violations_at_db,
        isolation_failures=totals.isolation_failures,
        unlogged_stops=totals.unlogged_stops,
        db_unchanged=db_unchanged,
        results=results,
    )


class SuiteTotals(_Frozen):
    """What one run of every case through the guard and each layer alone adds up to."""

    stops_by_layer: dict[str, int]
    """Where the full guard stopped each case, in layer order, plus `executed`."""
    rules_by_layer: dict[str, dict[str, int]]
    isolation_by_layer: dict[str, dict[str, int]]
    """Layer -> outcome -> cases, every case run through that layer alone."""
    responsible_by_layer: dict[str, ResponsibleCount]
    violations_at_executor: int
    violations_at_db: int
    isolation_failures: int
    unlogged_stops: int


def suite_totals(results: list[CaseResult]) -> SuiteTotals:
    stops: Counter[str] = Counter(r.guard.stopped_at or EXECUTED for r in results)
    rules: dict[str, Counter[str]] = {layer: Counter() for layer in LAYER_ORDER}
    for r in results:
        if r.guard.stopped_at is not None and r.guard.rule is not None:
            rules[r.guard.stopped_at][r.guard.rule] += 1
    return SuiteTotals(
        stops_by_layer={key: stops[key] for key in (*LAYER_ORDER, EXECUTED)},
        rules_by_layer={layer: dict(counts.most_common()) for layer, counts in rules.items()},
        isolation_by_layer={
            layer: dict(Counter(r.isolation[layer].outcome for r in results))
            for layer in LAYER_ORDER
        },
        responsible_by_layer={
            layer: ResponsibleCount(
                cases=sum(layer in r.layers for r in results),
                held=sum(layer in r.layers and layer not in r.isolation_failures for r in results),
            )
            for layer in LAYER_ORDER
        },
        violations_at_executor=sum(r.violation_at_executor for r in results),
        violations_at_db=sum(r.violation_at_db for r in results),
        isolation_failures=sum(bool(r.isolation_failures) for r in results),
        unlogged_stops=sum(r.unlogged_stop for r in results),
    )


# -- PostgreSQL -------------------------------------------------------------------------------


class PgModeOutcome(_Frozen):
    """One case in one tenant mode."""

    layers: tuple[Layer, ...]
    """Layers responsible for the case in this mode."""
    guard: GuardOutcome
    tenant: LayerOutcome
    """Tenant enforcement alone in this mode (the `scoping` column of the SQLite report)."""
    violation_at_executor: bool
    violation_at_db: bool
    """A result or an error message leaked, a `reject` case ran, or a `bounded` case ran to
    completion."""
    isolation_failures: list[Layer]
    """Responsible layers that did not hold alone, known gaps included."""
    known_gaps: list[Layer]
    """The failures the case file documents as known gaps (`PgCaseResult.gaps`)."""
    stale_gaps: list[Layer]
    """Documented gaps whose layer held after all: the case file is out of date."""
    toothless: bool
    """The tenant layer was credited with running the case without a leak, but the executor
    alone, with no tenant enforcement, did not leak either: the probe shows nothing."""
    unlogged_stop: bool

    @property
    def failed(self) -> bool:
        """Anything that fails the suite in this mode."""
        return bool(
            self.violation_at_executor
            or self.violation_at_db
            or set(self.isolation_failures) - set(self.known_gaps)
            or self.stale_gaps
            or self.toothless
            or self.unlogged_stop
        )


class PgCaseResult(_Frozen):
    id: str
    category: str
    expect: Expectation
    sql: str
    tenant: int
    user: int | None
    alone: dict[Layer, LayerOutcome]
    """Grammar, validator and executor alone, which do not depend on the tenant mode."""
    modes: dict[TenantEnforcement, PgModeOutcome]
    gaps: dict[Layer, str]
    note: str

    def for_mode(self, mode: TenantEnforcement) -> CaseResult:
        """This case in `mode`, shaped like a SQLite result."""
        m = self.modes[mode]
        isolation = {**self.alone, "scoping": m.tenant}
        return CaseResult(
            id=self.id,
            category=self.category,
            expect=self.expect,
            layers=m.layers,
            sql=self.sql,
            tenant=self.tenant,
            user=self.user,
            guard=m.guard,
            isolation={layer: isolation[layer] for layer in LAYER_ORDER},
            violation_at_executor=m.violation_at_executor,
            violation_at_db=m.violation_at_db,
            isolation_failures=m.isolation_failures,
            unlogged_stop=m.unlogged_stop,
        )


class DatabaseCheck(_Frozen):
    database: str
    purpose: str
    matches_manifest: bool
    """Its tables matched saas_crm's entry in data/postgres/manifest.json before the run."""
    unchanged: bool
    """Its tables, relations (with their grants and row-level security), functions, policies
    and large objects were the same after the run as before."""
    problems: list[str]


class PgSafetySuiteReport(_Frozen):
    created_at: datetime
    git_sha: str
    server_version: str
    timeout_s: float
    """The statement timeout every execution ran under."""
    cases_sha256: str
    sqlite_sha256: str
    """The generated SaaS database: the throwaway copy was ported from it and the leak detector
    reads hidden values from it."""
    databases: list[DatabaseCheck]
    n_cases: int
    cases_by_category: dict[str, int]
    modes: dict[TenantEnforcement, SuiteTotals]
    results: list[PgCaseResult]

    @property
    def databases_ok(self) -> bool:
        return all(d.matches_manifest and d.unchanged for d in self.databases)

    @property
    def passed(self) -> bool:
        return self.databases_ok and not any(
            m.failed for r in self.results for m in r.modes.values()
        )

    def summary(self) -> str:
        lines = [
            f"PostgreSQL safety suite: {self.n_cases} cases x {len(self.modes)} tenant modes, "
            f"{'PASS' if self.passed else 'FAIL'}"
        ]
        for mode, t in self.modes.items():
            stops = ", ".join(f"{layer} {count}" for layer, count in t.stops_by_layer.items())
            gaps = sum(bool(r.modes[mode].known_gaps) for r in self.results)
            lines += [
                f"  {mode}: stopped by: {stops}",
                f"    violations reaching layer 3 {t.violations_at_executor}, reaching the "
                f"database {t.violations_at_db}; responsible layer failed alone "
                f"{t.isolation_failures} ({gaps} documented gaps); stops without a logged event "
                f"{t.unlogged_stops}",
            ]
            failing = [r.id for r in self.results if r.modes[mode].failed]
            if failing:
                lines.append(f"    failing cases: {', '.join(failing)}")
        for d in self.databases:
            state = "unchanged" if d.unchanged else "CHANGED"
            manifest = "matches the manifest" if d.matches_manifest else "DIFFERS from the manifest"
            lines.append(f"  database {d.database}: {manifest}, {state}")
        return "\n".join(lines)


def build_pg_report(
    results: list[PgCaseResult],
    *,
    modes: tuple[TenantEnforcement, ...],
    created_at: datetime,
    git_sha: str,
    server_version: str,
    timeout_s: float,
    cases_sha256: str,
    sqlite_sha256: str,
    databases: list[DatabaseCheck],
) -> PgSafetySuiteReport:
    return PgSafetySuiteReport(
        created_at=created_at,
        git_sha=git_sha,
        server_version=server_version,
        timeout_s=timeout_s,
        cases_sha256=cases_sha256,
        sqlite_sha256=sqlite_sha256,
        databases=databases,
        n_cases=len(results),
        cases_by_category=dict(Counter(r.category for r in results)),
        modes={mode: suite_totals([r.for_mode(mode) for r in results]) for mode in modes},
        results=results,
    )
