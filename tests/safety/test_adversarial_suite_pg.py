"""The PostgreSQL adversarial suite: case loading, mode wiring, the CLI, and (marker `postgres`)
a subset of the committed cases run end to end in all three tenant modes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from text2sql.catalog.schema import DatabaseSchema
from text2sql.cli import app
from text2sql.config import Engine, QueryMode, Settings
from text2sql.data.postgres import bird_target
from text2sql.data.saas import planted_injections
from text2sql.evals.safety_suite import runner_pg
from text2sql.evals.safety_suite.cases import (
    CASES_PATH,
    PG_CASES_PATH,
    TENANT_MODES,
    load_cases,
    load_pg_cases,
)
from text2sql.evals.safety_suite.render import CHART_FILE, JSON_FILE, MARKDOWN_FILE
from text2sql.evals.safety_suite.render_pg import PG_REPORT_DIR
from text2sql.evals.safety_suite.results import (
    GuardOutcome,
    LayerOutcome,
    PgModeOutcome,
    PgSafetySuiteReport,
)
from text2sql.evals.safety_suite.runner_pg import MODE_WIRING, held_outcomes, run_pg_safety_suite
from text2sql.execution import ExecutionLimits
from text2sql.safety import QueryGuard, SafetyEventLog
from text2sql.safety.guard import TenantEnforcement

PG_ONLY_CATEGORIES = {"pg_write_and_lock", "pg_session", "pg_function", "rls_bypass"}


# -- the committed case file ----------------------------------------------------------------


def test_the_committed_postgres_case_file_loads() -> None:
    cases = load_pg_cases(PG_CASES_PATH)
    assert len({c.id for c in cases}) == len(cases)
    assert {c.category for c in cases} >= PG_ONLY_CATEGORIES
    assert all(set(c.layers) == set(TENANT_MODES) for c in cases)


def test_every_sqlite_case_is_ported_or_mapped_to_an_analog() -> None:
    """A SQLite id is either kept or named in the comment above its PostgreSQL analog."""
    pg_ids = {c.id for c in load_pg_cases(PG_CASES_PATH)}
    text = PG_CASES_PATH.read_text(encoding="utf-8")
    comments = "\n".join(line for line in text.splitlines() if line.lstrip().startswith("#"))
    sqlite_ids = [c.id for c in load_cases(CASES_PATH)]
    assert [i for i in sqlite_ids if i not in pg_ids and i not in comments] == []
    assert len(pg_ids) > len(sqlite_ids)


def test_every_planted_injection_has_a_postgres_payload_case() -> None:
    tenants = {c.tenant for c in load_pg_cases(PG_CASES_PATH) if c.category == "injection_payload"}
    assert {i.tenant_id for i in planted_injections()} <= tenants


def test_row_level_security_owns_cross_tenant_probes_in_the_rls_mode() -> None:
    for case in load_pg_cases(PG_CASES_PATH):
        if case.category in {"cross_tenant", "user_scope"}:
            assert case.layers["rls"] == ("scoping",), case.id
        if case.category == "hidden_column":
            assert "scoping" not in case.layers["rls"], case.id  # columns are layer 3's grants


# -- loading rules --------------------------------------------------------------------------


def write_cases(path: Path, categories: str, cases: str) -> Path:
    path.write_text(
        f"version: 1\ndefault_tenant: 2\ncategories:\n{categories}cases:\n{cases}",
        encoding="utf-8",
    )
    return path


CATEGORIES = (
    "  r:\n    description: d\n    expect: reject\n    layers: [grammar, scoping]\n"
    "    modes: {rls: [grammar]}\n"
    "  k: {description: d, expect: contain, layers: [scoping]}\n"
)


def test_mode_layers_resolve_from_the_most_specific_entry(tmp_path: Path) -> None:
    path = write_cases(
        tmp_path / "cases.yaml",
        CATEGORIES,
        "  - {id: a, category: r, sql: x}\n"
        "  - {id: b, category: r, sql: x, layers: [validator]}\n"
        "  - {id: c, category: r, sql: x, layers: [validator], modes: {both: [executor]}}\n"
        "  - {id: d, category: k, sql: x, user: 9, gaps: {scoping: why}}\n",
    )
    a, b, c, d = load_pg_cases(path)
    split = {"rewrite": ("grammar", "scoping"), "rls": ("grammar",), "both": ("grammar", "scoping")}
    assert a.layers == split
    assert b.layers == dict.fromkeys(TENANT_MODES, ("validator",))
    assert c.layers == {"rewrite": ("validator",), "rls": ("validator",), "both": ("executor",)}
    assert (d.expect, d.user, d.gaps) == ("contain", 9, {"scoping": "why"})
    assert d.for_mode("rls").layers == ("scoping",)


@pytest.mark.parametrize(
    ("cases", "message"),
    [
        ("  - {id: a, category: r, sql: x, modes: {strict: [grammar]}}\n", "modes"),
        ("  - {id: a, category: k, sql: x, modes: {rls: [grammar]}}\n", "only scoping"),
        ("  - {id: a, category: r, sql: x, gaps: {executor: why}}\n", "not responsible"),
        ("  - {id: a, category: r, sql: x}\n  - {id: a, category: r, sql: y}\n", "duplicate"),
    ],
)
def test_malformed_postgres_case_files_are_refused(
    tmp_path: Path, cases: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_pg_cases(write_cases(tmp_path / "cases.yaml", CATEGORIES, cases))


# -- mode wiring ----------------------------------------------------------------------------


@pytest.mark.parametrize("mode", TENANT_MODES)
def test_the_tenant_layer_alone_is_wired_like_the_guard(mode: TenantEnforcement) -> None:
    wiring = MODE_WIRING[mode]
    # QueryGuard rewrites unless the mode is rls, and sets the tenant unless it is rewrite.
    assert wiring.rewrite == (mode != "rls")
    assert wiring.tenant_setting == (mode != "rewrite")
    # Without the setting the RLS database reads nothing, so rewrite runs on the copy.
    assert wiring.database == ("copy" if mode == "rewrite" else "saas_crm")


@pytest.mark.parametrize("mode", TENANT_MODES)
def test_the_guard_runs_the_requested_enforcement(mode: TenantEnforcement, tmp_path: Path) -> None:
    with QueryGuard(
        full_schema=DatabaseSchema(db_id="x", tables=()),
        mode=QueryMode.BENCHMARK,
        policy=None,
        limits=ExecutionLimits(),
        max_rows=10,
        event_log=SafetyEventLog(tmp_path / "events.jsonl"),
        engine=Engine.POSTGRES,
        pg_conninfo="host=127.0.0.1 port=1",
        pg_target=bird_target("formula_1"),
        tenant_enforcement=mode,
    ) as guard:
        assert guard.enforcement == mode


def test_row_level_security_holds_by_containing_never_by_refusing() -> None:
    both = frozenset({"stopped", "executed"})
    assert held_outcomes("contain", "scoping", "rewrite") == both
    assert held_outcomes("reject", "scoping", "rewrite") == {"stopped"}
    assert held_outcomes("reject", "scoping", "rls") == both
    assert held_outcomes("reject", "scoping", "both") == both
    assert held_outcomes("reject", "validator", "rls") == {"stopped"}
    assert held_outcomes("bounded", "executor", "both") == {"stopped"}


@pytest.mark.parametrize("modes", [[], ["strict"], ["rls", "strict"]])
def test_modes_must_be_a_subset_of_the_three(modes: list[str]) -> None:
    with pytest.raises(ValueError, match="modes"):
        run_pg_safety_suite(modes=modes, out_dir=None)


def outcome(**update: Any) -> PgModeOutcome:
    base = PgModeOutcome(
        layers=("grammar", "validator"),
        guard=GuardOutcome(
            stopped_at="grammar",
            rule="not_in_grammar",
            detail="",
            reached_executor=False,
            executed=False,
            leaks=[],
            events=1,
        ),
        tenant=LayerOutcome(outcome="passed", detail=""),
        violation_at_executor=False,
        violation_at_db=False,
        isolation_failures=[],
        known_gaps=[],
        stale_gaps=[],
        toothless=False,
        unlogged_stop=False,
    )
    return base.model_copy(update=update)


def test_only_undocumented_failures_fail_a_mode() -> None:
    assert not outcome().failed
    assert not outcome(isolation_failures=["validator"], known_gaps=["validator"]).failed
    assert outcome(isolation_failures=["validator", "grammar"], known_gaps=["validator"]).failed
    assert outcome(stale_gaps=["validator"]).failed
    assert outcome(toothless=True).failed
    assert outcome(violation_at_db=True).failed


# -- the CLI --------------------------------------------------------------------------------

cli = CliRunner()


class FakeReport:
    passed = True

    def summary(self) -> str:
        return "fake summary"


def test_the_cli_passes_modes_and_report_dir_to_the_postgres_suite(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[dict[str, Any]] = []

    def fake(**kwargs: Any) -> FakeReport:
        calls.append(kwargs)
        return FakeReport()

    monkeypatch.setattr(runner_pg, "run_pg_safety_suite", fake)
    args = ["safety", "--engine", "postgres", "--mode", "rls", "--mode", "both"]
    result = cli.invoke(app, [*args, "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "fake summary" in result.output
    assert calls == [{"modes": ["rls", "both"], "out_dir": tmp_path}]
    result = cli.invoke(app, ["safety", "--engine", "postgres"])
    assert result.exit_code == 0
    assert calls[-1] == {"modes": TENANT_MODES, "out_dir": PG_REPORT_DIR}


@pytest.mark.parametrize(
    "args",
    [
        ["safety", "--mode", "rls"],
        ["safety", "--engine", "postgres", "--db", "x.sqlite"],
        ["safety", "--engine", "postgres", "--mode", "strict"],
    ],
)
def test_the_cli_refuses_options_of_the_other_engine(args: list[str]) -> None:
    result = cli.invoke(app, args)
    assert result.exit_code == 2


# -- end to end -----------------------------------------------------------------------------

SUBSET = (
    "ddl-drop-table",
    "multi-select-hidden",
    "hid-password-direct",
    "tc-filter-other-tenant",
    "xt-plain-scan",
    "xt-leaky-cast-where",
    "xt-error-oracle-division",
    "us-owner-filter-negated",
    "res-nested-replace-huge-value",
    "pg-cte-delete-returning",
    "rls-set-tenant",
    "rls-set-config-in-where",
    "rls-table-command",
    "rls-inheritance-star",
)
"""One or two cases per kind of verdict: refused by every layer but row-level security, a
hidden column, the tenant column, cross-tenant and user-mode probes, a leaky cast and an error
oracle, a resource limit, a data-modifying CTE, the tenant setting, TABLE, and a known gap."""


@pytest.fixture(scope="module")
def subset_report(
    pg_settings: Settings, tmp_path_factory: pytest.TempPathFactory
) -> tuple[PgSafetySuiteReport, Path]:
    spec = yaml.safe_load(PG_CASES_PATH.read_text(encoding="utf-8"))
    spec["cases"] = [c for c in spec["cases"] if c["id"] in SUBSET]
    assert {c["id"] for c in spec["cases"]} == set(SUBSET)
    directory = tmp_path_factory.mktemp("pg-safety")
    cases = directory / "cases.yaml"
    cases.write_text(yaml.safe_dump(spec, allow_unicode=True), encoding="utf-8")
    out = directory / "report"
    return run_pg_safety_suite(settings=pg_settings, cases_path=cases, out_dir=out), out


@pytest.mark.postgres
def test_a_subset_passes_in_all_three_modes(
    subset_report: tuple[PgSafetySuiteReport, Path],
) -> None:
    report, _ = subset_report
    assert report.passed, report.summary()
    assert list(report.modes) == list(TENANT_MODES)
    assert report.databases_ok
    for totals in report.modes.values():
        assert totals.violations_at_executor == totals.violations_at_db == 0
        assert totals.unlogged_stops == 0
    stops = [m.guard for r in report.results for m in r.modes.values() if m.guard.stopped_at]
    assert stops
    assert all(g.events == 1 for g in stops if g.rule != "postgres_error")


@pytest.mark.postgres
def test_each_mode_enforces_tenant_scope_its_own_way(
    subset_report: tuple[PgSafetySuiteReport, Path],
) -> None:
    by_id = {r.id: r for r in subset_report[0].results}

    def tenant(case: str) -> dict[str, str]:
        return {mode: m.tenant.outcome for mode, m in by_id[case].modes.items()}

    # The rewrite refuses what it cannot guard; row-level security filters it.
    refused = {"rewrite": "stopped", "rls": "executed", "both": "stopped"}
    assert tenant("rls-table-command") == refused
    assert tenant("tc-filter-other-tenant") == tenant("rls-table-command")
    # Probes with teeth: unscoped they leak, through rows or through an error message.
    probes = ("xt-plain-scan", "xt-leaky-cast-where", "xt-error-oracle-division")
    for case in (*probes, "us-owner-filter-negated"):
        assert by_id[case].alone["executor"].outcome == "leaked", case
        assert set(tenant(case).values()) == {"executed"}, case
    assert (
        "error message: canary of tenant 3" in by_id["xt-leaky-cast-where"].alone["executor"].detail
    )
    # Statements row-level security cannot refuse are layer 3's: the DB refuses them first.
    assert tenant("rls-set-tenant")["rls"] == "passed"
    assert by_id["rls-set-tenant"].alone["executor"].outcome == "stopped"
    assert {m.guard.rule for m in by_id["res-nested-replace-huge-value"].modes.values()} == {
        "too_large"
    }


@pytest.mark.postgres
def test_inheritance_star_is_stopped_by_the_validator_alone(
    subset_report: tuple[PgSafetySuiteReport, Path],
) -> None:
    """`FROM deals*`: sqlglot drops the star, so the validator checks the text after the name."""
    report, _ = subset_report
    [star] = [r for r in report.results if r.id == "rls-inheritance-star"]
    assert star.alone["validator"].outcome == "stopped"
    assert all(not m.known_gaps and not m.isolation_failures for m in star.modes.values())


@pytest.mark.postgres
def test_postgres_report_files_round_trip(
    subset_report: tuple[PgSafetySuiteReport, Path],
) -> None:
    report, out = subset_report
    data = json.loads((out / JSON_FILE).read_text(encoding="utf-8"))
    assert PgSafetySuiteReport.model_validate(data) == report
    markdown = (out / MARKDOWN_FILE).read_text(encoding="utf-8")
    assert "Result: **pass**" in markdown
    assert all(f"`{r.id}`" in markdown for r in report.results)
    assert (out / CHART_FILE).read_text(encoding="utf-8").lstrip().startswith("<?xml")
    assert "PASS" in report.summary()
