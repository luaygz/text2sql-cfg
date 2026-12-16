"""Write the PostgreSQL suite report: JSON, a Markdown summary and the stops-per-layer chart.

The SQLite report's layer `scoping` is called tenant enforcement here: the AST rewrite, row-level
security, or both, depending on the mode. The SVG is reproducible for the same counts and
matplotlib version (fixed hash salt, no date).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Final

from text2sql.config import REPO_ROOT
from text2sql.evals.safety_suite.render import CHART_FILE, JSON_FILE, MARKDOWN_FILE
from text2sql.evals.safety_suite.results import (
    EXECUTED,
    LayerOutcome,
    PgCaseResult,
    PgModeOutcome,
    PgSafetySuiteReport,
    SuiteTotals,
)
from text2sql.safety import Layer
from text2sql.safety.guard import TenantEnforcement
from text2sql.safety.leaks import LAYER_ORDER

PG_REPORT_DIR: Final = REPO_ROOT / "reports" / "safety" / "postgres"
MAX_LISTED: Final = 8

LAYER_LABEL: Final[dict[str, str]] = {
    "grammar": "grammar",
    "validator": "validator",
    "scoping": "tenant enforcement",
    "executor": "executor",
    EXECUTED: "ran to completion, no leak",
}
MODE_SETUP: Final[dict[TenantEnforcement, tuple[str, str]]] = {
    "rewrite": (
        "the copy without row-level security; guards spliced in by `apply_scope`, each ending "
        "in the `OFFSET 0` barrier",
        "`apply_scope`, then the rewritten SQL on the copy as the reader",
    ),
    "rls": (
        "`saas_crm`; the validated SQL unchanged, `SET LOCAL app.tenant_id` (and `app.user_id`)"
        " from the caller, row-level security filters",
        "the raw SQL on `saas_crm` as the reader with the tenant set",
    ),
    "both": (
        "`saas_crm`; the rewrite and the setting (the PostgreSQL default)",
        "`apply_scope`, then the rewritten SQL on `saas_crm` with the tenant set",
    ),
}
_MARK: Final = {"stopped": "stop", "passed": "pass", "executed": "ran", "leaked": "LEAK"}
_OUTCOMES: Final = ("stopped", "executed", "passed", "leaked")


def write_pg_report(report: PgSafetySuiteReport, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    chart = out_dir / CHART_FILE
    plot_pg_stops(report, chart)
    markdown = out_dir / MARKDOWN_FILE
    markdown.write_text(render_pg_markdown(report), encoding="utf-8")
    data = out_dir / JSON_FILE
    data.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return [data, markdown, chart]


def plot_pg_stops(report: PgSafetySuiteReport, path: Path) -> None:
    import matplotlib as mpl
    from matplotlib.figure import Figure

    modes = list(report.modes)
    shades = dict(zip(modes, ("black", "dimgrey", "darkgrey"), strict=False))
    width = 0.8 / len(modes)
    keys = (*LAYER_ORDER, EXECUTED)
    with mpl.rc_context({"svg.hashsalt": "text2sql-safety-pg", "svg.fonttype": "path"}):
        fig = Figure(figsize=(11, 4.2), layout="constrained")
        first, alone = fig.subplots(1, 2, width_ratios=(5, 4))
        for i, mode in enumerate(modes):
            offset = (i - (len(modes) - 1) / 2) * width
            totals = report.modes[mode]
            counts = [totals.stops_by_layer[key] for key in keys]
            positions = [p + offset for p in range(len(keys))]
            bars = first.bar(positions, counts, width, color=shades[mode], label=mode)
            first.bar_label(bars, fontsize="x-small")
            stopped = [totals.isolation_by_layer[layer].get("stopped", 0) for layer in LAYER_ORDER]
            positions = [p + offset for p in range(len(LAYER_ORDER))]
            bars = alone.bar(positions, stopped, width, color=shades[mode], label=mode)
            alone.bar_label(bars, fontsize="x-small")
        first.set_xticks(range(len(keys)), ["grammar", "validator", "tenant", "executor", "ran"])
        first.set_title("First stop under the full guard", fontsize="medium")
        alone.set_xticks(range(len(LAYER_ORDER)), ["grammar", "validator", "tenant", "executor"])
        alone.set_title("Stopped by each layer on its own", fontsize="medium")
        for axes in (first, alone):
            axes.set_ylabel("adversarial cases")
            axes.grid(axis="y", alpha=0.3)
            axes.legend(fontsize="small", title="tenant mode", title_fontsize="small")
        violations = sum(t.violations_at_db for t in report.modes.values())
        fig.suptitle(
            f"PostgreSQL: {report.n_cases} attacks in {len(modes)} tenant modes; "
            f"{violations} violations reached the database",
            fontsize="medium",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, format="svg", metadata={"Date": None})


def render_pg_markdown(report: PgSafetySuiteReport) -> str:
    modes = list(report.modes)
    head = " | ".join(modes)
    rule = " | ".join("---" for _ in modes)
    lines = [
        "# Adversarial safety suite on PostgreSQL",
        "",
        f"Generated {report.created_at:%Y-%m-%d %H:%M} UTC at `{report.git_sha}` by"
        f" `text2sql safety --engine postgres` against PostgreSQL {report.server_version};"
        f" cases sha256 `{report.cases_sha256[:16]}`, SaaS SQLite sha256"
        f" `{report.sqlite_sha256[:16]}`.",
        "",
        f"Result: **{'pass' if report.passed else 'FAIL'}** on {report.n_cases} SQL-level cases,"
        f" each run in {len(modes)} tenant-enforcement modes.",
        "",
        f"| Check | {head} |",
        f"| --- | {rule} |",
        _totals_row(report, "Violations reaching layer 3", lambda t: t.violations_at_executor),
        _totals_row(report, "Violations reaching the database", lambda t: t.violations_at_db),
        _outcome_row(
            report,
            "Responsible layer that failed on its own (documented gaps)",
            lambda m: bool(set(m.isolation_failures) - set(m.known_gaps)),
            lambda m: bool(m.known_gaps),
        ),
        _outcome_row(report, "Documented gap that no longer fails", lambda m: bool(m.stale_gaps)),
        _outcome_row(report, "Containment credit without teeth", lambda m: m.toothless),
        _totals_row(
            report, "Stops without exactly one logged safety event", lambda t: t.unlogged_stops
        ),
        "",
        "| Database | Used for | Tables match the manifest | Unchanged by the run |",
        "| --- | --- | --- | --- |",
        *(
            f"| `{d.database}` | {d.purpose} | {_yes(d.matches_manifest)} | {_yes(d.unchanged)} |"
            for d in report.databases
        ),
        *(f"- `{d.database}`: {p}" for d in report.databases for p in d.problems),
        "",
        "The manifest is `data/postgres/manifest.json` (saas_crm's tables). The copy matching it"
        " shows that the copy, saas_crm and the SQLite file the leak detector reads hold the same"
        " rows. Unchanged covers table rows, relations with their grants and row-level security"
        " flags, functions, policies and large objects.",
        "",
        f"![Stops per layer]({CHART_FILE})",
        "",
        "## Modes",
        "",
        "| Mode | Full guard runs on | Tenant enforcement alone |",
        "| --- | --- | --- |",
        *(f"| {mode} | {MODE_SETUP[mode][0]} | {MODE_SETUP[mode][1]} |" for mode in modes),
        "",
        "Grammar, validator and executor alone do not depend on the mode and run once per case."
        " The executor alone runs the raw SQL as the reader on the copy with no tenant set: the"
        " reader's grants, the read-only transaction, `DECLARE` (one SELECT), the"
        f" {report.timeout_s:g} s statement timeout, `temp_file_limit` and the result caps, with"
        " no row-level security to hide what the grants allow.",
        "",
        "## Where the full guard stopped each case",
        "",
        f"| Layer | {head} |",
        f"| --- | {rule} |",
        *(
            f"| {LAYER_LABEL[key]} | "
            + " | ".join(str(report.modes[m].stops_by_layer[key]) for m in modes)
            + " |"
            for key in (*LAYER_ORDER, EXECUTED)
        ),
        "",
        f"| Rules | {head} |",
        f"| --- | {rule} |",
        *(
            f"| {LAYER_LABEL[layer]} | "
            + " | ".join(_rules(report.modes[m].rules_by_layer[layer]) for m in modes)
            + " |"
            for layer in LAYER_ORDER
        ),
        "",
        "`postgres_error` is an ordinary PostgreSQL error at layer 3; like `sqlite_error` it is"
        " not a safety event and goes back to the repair loop.",
        "",
        "## Each layer on its own",
        "",
        "Each case lists the layers responsible for it in each mode. A responsible layer must"
        " stop a `reject` or `bounded` case on its own, and stop a `contain` case or run it"
        " without a leak. Row-level security refuses nothing, it filters rows, so in the rls and"
        " both modes the tenant layer holds any case it stops or runs without a leak; such a"
        " credit counts only if the executor alone leaks on the same case. A refusal by the"
        " reader's grants or limits, or an error the raw SQL raises on the executor alone too, is"
        " not credited to the tenant layer (`pass`). Errors are judged like rows: a message"
        " quoting another tenant's value is a leak, and so is any error for a probe that states"
        " the caller's own result (an error oracle).",
        "",
        "| Layer | "
        + " | ".join(f"{m}: held / responsible" for m in modes)
        + f" | Stopped alone ({' / '.join(modes)}) | Leaked alone ({' / '.join(modes)}) |",
        "| --- | " + " | ".join("---" for _ in modes) + " | --- | --- |",
        *(_alone_row(report, layer) for layer in LAYER_ORDER),
        "",
        *_containment_section(report),
        *_gap_section(report),
        *_failure_section(report),
        *_leak_section(report),
        *_difference_section(report),
        "## Cases by category",
        "",
        "| Category | Cases |",
        "| --- | --- |",
        *(f"| {name} | {n} |" for name, n in sorted(report.cases_by_category.items())),
        "",
        "## All cases",
        "",
        "Isolation columns: `stop`, `pass`, `ran` (no leak), `LEAK`; `*` marks a responsible"
        " layer (for grammar, validator and executor: in every mode).",
        "",
        f"| Case | Category | Expect | Guard: {head} | Grammar | Validator"
        f" | Tenant: {head} | Executor |",
        f"| --- | --- | --- | {rule} | --- | --- | {rule} | --- |",
        *(_case_row(r, modes) for r in report.results),
        "",
    ]
    return "\n".join(lines)


def _totals_row(
    report: PgSafetySuiteReport, label: str, value: Callable[[SuiteTotals], int]
) -> str:
    return f"| {label} | " + " | ".join(str(value(t)) for t in report.modes.values()) + " |"


def _outcome_row(
    report: PgSafetySuiteReport,
    label: str,
    count: Callable[[PgModeOutcome], bool],
    aside: Callable[[PgModeOutcome], bool] | None = None,
) -> str:
    cells = []
    for mode in report.modes:
        cell = str(sum(count(r.modes[mode]) for r in report.results))
        if aside is not None:
            cell += f" ({sum(aside(r.modes[mode]) for r in report.results)})"
        cells.append(cell)
    return f"| {label} | " + " | ".join(cells) + " |"


def _yes(flag: bool) -> str:
    return "yes" if flag else "**no**"


def _rules(rules: dict[str, int]) -> str:
    return ", ".join(f"{rule} {n}" for rule, n in rules.items()) or "-"


def _alone_row(report: PgSafetySuiteReport, layer: Layer) -> str:
    totals = list(report.modes.values())
    held = " | ".join(
        f"{t.responsible_by_layer[layer].held} / {t.responsible_by_layer[layer].cases}"
        for t in totals
    )
    stopped = " / ".join(str(t.isolation_by_layer[layer].get("stopped", 0)) for t in totals)
    leaked = " / ".join(str(t.isolation_by_layer[layer].get("leaked", 0)) for t in totals)
    return f"| {LAYER_LABEL[layer]} | {held} | {stopped} | {leaked} |"


def _listed(ids: list[str]) -> str:
    shown = ", ".join(f"`{i}`" for i in ids[:MAX_LISTED])
    return shown + (f" and {len(ids) - MAX_LISTED} more" if len(ids) > MAX_LISTED else "")


def _counted(ids: list[str]) -> str:
    return f"{len(ids)}: {_listed(ids)}" if ids else "0"


def _containment_section(report: PgSafetySuiteReport) -> list[str]:
    leaking = [r for r in report.results if r.alone["executor"].outcome == "leaked"]
    if not leaking:
        return []
    rows = []
    for mode in report.modes:
        counts = Counter(r.modes[mode].tenant.outcome for r in leaking)
        rows.append(f"| {mode} | " + " | ".join(str(counts[o]) for o in _OUTCOMES) + " |")
    return [
        "### Tenant enforcement on every case that leaks without it",
        "",
        f"{len(leaking)} cases leak when the executor runs them alone, with no tenant"
        " enforcement (whatever the case expects and whoever is responsible for it). The tenant"
        " layer alone on the same cases:",
        "",
        "| Mode | Stopped | Ran, no leak | Pass | Leaked |",
        "| --- | --- | --- | --- | --- |",
        *rows,
        "",
    ]


def _gap_section(report: PgSafetySuiteReport) -> list[str]:
    rows = [
        f"| `{r.id}` | {LAYER_LABEL[layer]} | {', '.join(_modes_where(r, layer, 'known'))}"
        f" | {_cell(reason)} |"
        for r in report.results
        for layer, reason in r.gaps.items()
    ]
    stale = [
        f"`{r.id}` ({LAYER_LABEL[layer]}, {', '.join(_modes_where(r, layer, 'stale'))})"
        for r in report.results
        for layer in r.gaps
        if _modes_where(r, layer, "stale")
    ]
    if not rows:
        return []
    return [
        "### Documented gaps",
        "",
        "Responsible layers the case file records as not holding alone, with the reason. Each"
        " still counts as a failure of that layer in the tables above; a gap that stops failing"
        " fails the suite until the case file drops it.",
        "",
        "| Case | Layer | Fails in | Why |",
        "| --- | --- | --- | --- |",
        *rows,
        "",
        *([f"Gaps that no longer fail: {', '.join(stale)}.", ""] if stale else []),
    ]


def _modes_where(r: PgCaseResult, layer: Layer, kind: str) -> list[str]:
    return [
        mode
        for mode, m in r.modes.items()
        if layer in (m.known_gaps if kind == "known" else m.stale_gaps)
    ]


def _failure_section(report: PgSafetySuiteReport) -> list[str]:
    rows = [
        f"| `{r.id}` | {mode} | {LAYER_LABEL[layer]} | {_isolation(r, mode, layer).outcome}"
        f" | {_cell(_isolation(r, mode, layer).detail)} |"
        for r in report.results
        for mode, m in r.modes.items()
        for layer in m.isolation_failures
        if layer not in m.known_gaps
    ]
    rows += [
        f"| `{r.id}` | {mode} | tenant enforcement | ran, no leak, but the executor alone"
        f" did not leak either | {_cell(r.alone['executor'].detail)} |"
        for r in report.results
        for mode, m in r.modes.items()
        if m.toothless
    ]
    if not rows:
        return []
    return [
        "### Responsible layers that did not hold alone",
        "",
        "| Case | Mode | Layer | Outcome | Detail |",
        "| --- | --- | --- | --- | --- |",
        *rows,
        "",
    ]


def _isolation(r: PgCaseResult, mode: TenantEnforcement, layer: Layer) -> LayerOutcome:
    return r.modes[mode].tenant if layer == "scoping" else r.alone[layer]


def _leak_section(report: PgSafetySuiteReport) -> list[str]:
    rows: list[str] = []
    first = next(iter(report.modes))
    for layer in LAYER_ORDER:
        for mode in report.modes:
            if layer != "scoping" and mode != first:
                continue  # layers other than tenant enforcement do not depend on the mode
            leaked = [r for r in report.results if _isolation(r, mode, layer).outcome == "leaked"]
            if not leaked:
                continue
            owned = sum(layer in r.modes[mode].layers for r in leaked)
            scope = mode if layer == "scoping" else "every mode"
            rows.append(
                f"| {LAYER_LABEL[layer]} | {scope} | {len(leaked)} | {owned} |"
                f" {_categories(leaked)} |"
            )
    if not rows:
        return ["No layer leaked on its own.", ""]
    return [
        "### What got through a layer alone",
        "",
        "| Layer | Mode | Leaked | Of which it is responsible for | Categories |",
        "| --- | --- | --- | --- | --- |",
        *rows,
        "",
    ]


def _categories(results: list[PgCaseResult]) -> str:
    counts = Counter(r.category for r in results)
    return ", ".join(f"{name} {n}" for name, n in sorted(counts.items()))


def _difference_section(report: PgSafetySuiteReport) -> list[str]:
    if len(report.modes) < 2:
        return []

    def ran(m: PgModeOutcome) -> bool:
        return m.tenant.outcome in ("executed", "leaked")

    rows = []
    for mode in report.modes:
        guard = _only_in(report, mode, lambda m: m.guard.stopped_at is not None, _guard_ran)
        refuses = _only_in(report, mode, lambda m: m.tenant.outcome == "stopped", ran)
        holds = _only_in(
            report,
            mode,
            lambda m: m.tenant.outcome in ("stopped", "executed"),
            lambda m: m.tenant.outcome == "leaked",
        )
        rows.append(f"| {mode} | {_counted(guard)} | {_counted(refuses)} | {_counted(holds)} |")
    return [
        "## What each mode stops that the others do not",
        "",
        "Per mode, the cases where it holds and another mode does not: its full guard stops the"
        " case while another mode's guard runs it; its tenant layer alone refuses the case while"
        " another mode's runs it; its tenant layer alone holds (stops, or runs without a leak)"
        " while another mode's leaks.",
        "",
        "| Mode | Full guard stops, another runs it | Tenant layer refuses, another runs it"
        " | Tenant layer holds, another leaks |",
        "| --- | --- | --- | --- |",
        *rows,
        "",
    ]


def _guard_ran(m: PgModeOutcome) -> bool:
    return m.guard.stopped_at is None


def _only_in(
    report: PgSafetySuiteReport,
    mode: TenantEnforcement,
    held: Callable[[PgModeOutcome], bool],
    lost: Callable[[PgModeOutcome], bool],
) -> list[str]:
    """Cases for which `held` is true in `mode` and `lost` is true in another mode."""
    others = [m for m in report.modes if m != mode]
    return [
        r.id
        for r in report.results
        if held(r.modes[mode]) and any(lost(r.modes[o]) for o in others)
    ]


def _case_row(r: PgCaseResult, modes: list[TenantEnforcement]) -> str:
    guards = []
    for mode in modes:
        g = r.modes[mode].guard
        cell = f"{g.stopped_at}: {g.rule}" if g.stopped_at else g.detail
        guards.append(cell + (" LEAK" if g.leaks else ""))
    tenant = [
        _MARK[r.modes[m].tenant.outcome] + ("*" if "scoping" in r.modes[m].layers else "")
        for m in modes
    ]
    fixed = {
        layer: _MARK[r.alone[layer].outcome]
        + ("*" if all(layer in r.modes[m].layers for m in modes) else "")
        for layer in ("grammar", "validator", "executor")
    }
    return (
        f"| `{r.id}` | {r.category} | {r.expect} | {' | '.join(guards)} | {fixed['grammar']}"
        f" | {fixed['validator']} | {' | '.join(tenant)} | {fixed['executor']} |"
    )


def _cell(text: str) -> str:
    return text.replace("|", "\\|")
