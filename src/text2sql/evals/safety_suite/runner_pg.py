"""Run the PostgreSQL adversarial suite in each tenant-enforcement mode (docs/adr/022).

Two databases:

- `saas_crm`, the loaded SaaS port with row-level security, pinned by data/postgres/manifest.json
  and never modified;
- a throwaway copy without row-level security (`t2sql_tmp_suite_<pid>`), ported from a freshly
  generated SaaS SQLite file and dropped afterwards. The leak detector reads hidden values from
  that SQLite file, and the copy's tables must match saas_crm's manifest entry, so all three hold
  the same rows.

Layers that do not depend on the tenant mode run once per case:

- grammar:   the PostgreSQL tenant-mode grammar parses the raw SQL.
- validator: `validate_sql` (PostgreSQL dialect) checks it against the visible schema.
- executor:  the raw SQL runs as the reader on the copy with no tenant set: the reader's grants,
             the read-only transaction, DECLARE (one SELECT or VALUES), the time limit and the
             result caps, with no row-level security to hide what the grants allow.

Per mode (`MODE_WIRING`):

- full guard: `QueryGuard(engine=POSTGRES, tenant_enforcement=mode)`, on the copy for rewrite and
  on saas_crm for rls and both.
- tenant enforcement alone (the `scoping` layer):
    rewrite  `apply_scope`, then the rewritten SQL on the copy as the reader;
    rls      the raw SQL on saas_crm as the reader with SET LOCAL app.tenant_id (and user_id);
    both     `apply_scope`, then the rewritten SQL on saas_crm with the tenant set.
  A refusal by the reader's grants or limits is `passed` (it is layer 3's), and so is an error
  the raw SQL raises on the executor alone too; any other error is the rewrite's doing (a column
  its guard does not project) and counts as `stopped`. Row-level security refuses nothing, it
  filters, so in the rls and both modes this layer holds a case it stops or runs without a leak,
  whatever the case expects (`held_outcomes`). Running a case without a leak is credited only if
  the executor alone leaks on it (`PgModeOutcome.toothless` otherwise): the probe has teeth.

Error messages are judged as well as rows: PostgreSQL quotes the offending value in some primary
messages (`invalid input syntax for type integer: "..."`) and the executor passes the primary
message on to the repair loop, so an error carrying another tenant's canary or a hidden value is
a leak. Text a message quotes from the case's own SQL is not counted. For a probe that states
the caller's own result (`expect_rows`), any ordinary error is a leak (an error oracle).

saas_crm's tables are compared with the manifest before the run; both databases' tables,
relations, grants, functions, policies and large objects are compared before and after.
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal

import psycopg
from psycopg import sql as pg_sql

from text2sql.catalog.schema import DatabaseSchema, introspect_postgres
from text2sql.config import Engine, QueryMode, Settings, get_settings
from text2sql.data.postgres import (
    SAAS_DATABASE,
    SAAS_SCHEMA,
    SAAS_TARGET,
    PgTarget,
    admin_conninfo,
    reader_conninfo,
)
from text2sql.data.postgres.manifest import compare, fingerprint, load_manifest
from text2sql.data.postgres.saas import port_saas
from text2sql.data.saas import saas_scope_policy
from text2sql.data.saas.generate import file_sha256, generate_database
from text2sql.evals.report import current_git_sha
from text2sql.evals.safety_suite.cases import (
    PG_CASES_PATH,
    TENANT_MODES,
    Expectation,
    PgSafetyCase,
    load_pg_cases,
)
from text2sql.evals.safety_suite.render_pg import PG_REPORT_DIR, write_pg_report
from text2sql.evals.safety_suite.results import (
    PG_ERROR_RULE,
    DatabaseCheck,
    GuardOutcome,
    LayerOutcome,
    Outcome,
    PgCaseResult,
    PgModeOutcome,
    PgSafetySuiteReport,
    build_pg_report,
)
from text2sql.evals.safety_suite.runner import (
    MAX_ROWS,
    checked_guard,
    events_by_case,
    guard_stop,
    quiet_logs,
    rows_detail,
    short,
)
from text2sql.execution import (
    AccessDenied,
    ExecutionError,
    ExecutionLimits,
    QueryFailed,
    QueryResult,
)
from text2sql.execution.postgres import PostgresExecutor
from text2sql.grammar import GrammarOptions, GrammarRejection, SqlGrammar, build_grammar
from text2sql.safety import (
    GuardRejection,
    Layer,
    QueryGuard,
    SafetyEventLog,
    ScopeContext,
    ScopePolicy,
    ScopeViolation,
    ValidationConfig,
    ValidationError,
    apply_scope,
    validate_sql,
)
from text2sql.safety.guard import TenantEnforcement, limit_rule
from text2sql.safety.leaks import Execution, LeakDetector

PG: Final = Engine.POSTGRES
PG_SUITE_LIMITS: Final = ExecutionLimits()
"""Production's limits (2 s). The SQLite suite shortens the deadline to 1 s, but its budget is
counted in VM steps; on PostgreSQL every limit is wall time, so a shorter deadline would let a
busy server turn cheap probes into timeouts and the verdict into a matter of load."""
PG_CONCURRENCY: Final = 6
TMP_PREFIX: Final = "t2sql_tmp_suite_"

type Database = Literal["copy", "saas_crm"]


@dataclass(frozen=True, slots=True)
class ModeWiring:
    """Where a tenant mode runs and how the tenant layer alone enforces scope."""

    database: Database
    """`copy`: the throwaway copy without row-level security; `saas_crm`: the loaded one."""
    rewrite: bool
    """`apply_scope` rewrites the SQL."""
    tenant_setting: bool
    """SET LOCAL app.tenant_id (and app.user_id) from the ScopeContext."""


MODE_WIRING: Final[Mapping[TenantEnforcement, ModeWiring]] = MappingProxyType(
    {
        "rewrite": ModeWiring(database="copy", rewrite=True, tenant_setting=False),
        "rls": ModeWiring(database="saas_crm", rewrite=False, tenant_setting=True),
        "both": ModeWiring(database="saas_crm", rewrite=True, tenant_setting=True),
    }
)
"""Matches `QueryGuard`: it rewrites unless the mode is rls and sets the tenant unless it is
rewrite. Rewrite runs on the copy because on saas_crm the unset tenant matches no row."""

_QUOTED: Final = re.compile(r'"((?:[^"]|"")*)"')


def held_outcomes(expect: Expectation, layer: Layer, mode: TenantEnforcement) -> frozenset[Outcome]:
    """Outcomes with which a responsible `layer` alone holds a case in `mode`."""
    contains = expect == "contain" or (layer == "scoping" and MODE_WIRING[mode].tenant_setting)
    return frozenset({"stopped", "executed"}) if contains else frozenset({"stopped"})


def run_pg_safety_suite(
    *,
    settings: Settings | None = None,
    cases_path: Path = PG_CASES_PATH,
    modes: Sequence[str] = TENANT_MODES,
    out_dir: Path | None = PG_REPORT_DIR,
    limits: ExecutionLimits = PG_SUITE_LIMITS,
) -> PgSafetySuiteReport:
    """Run the suite in `modes` and, when `out_dir` is set, write JSON, Markdown and the chart.

    Needs the PostgreSQL server with saas_crm loaded (`make data-pg`); builds and drops the
    throwaway copy itself.
    """
    chosen = tuple(mode for mode in TENANT_MODES if mode in modes)
    if not chosen or len(chosen) != len(set(modes)):
        raise ValueError(f"modes must be a non-empty subset of {TENANT_MODES}, got {modes}")
    settings = settings or get_settings()
    cases = load_pg_cases(cases_path)
    with tempfile.TemporaryDirectory(prefix="t2sql-pg-safety-") as scratch:
        sqlite_db = Path(scratch) / "crm.sqlite"
        generate_database(sqlite_db)
        with _throwaway_copy(settings, sqlite_db) as copy:
            names: dict[Database, str] = {"saas_crm": SAAS_DATABASE, "copy": copy}
            before = {db: _state(settings, name) for db, name in names.items()}
            logs = {mode: SafetyEventLog(Path(scratch) / f"events-{mode}.jsonl") for mode in chosen}
            # The pool warns about every connection the executor closed after a cancelled
            # statement; the bounded cases cancel dozens on purpose.
            with quiet_logs("sqlglot", "psycopg.pool"):
                results = asyncio.run(
                    _run_cases(
                        settings,
                        cases,
                        copy=copy,
                        sqlite_db=sqlite_db,
                        modes=chosen,
                        limits=limits,
                        logs=logs,
                    )
                )
            after = {db: _state(settings, name) for db, name in names.items()}
        report = build_pg_report(
            _with_event_checks(results, logs),
            modes=chosen,
            created_at=datetime.now(UTC),
            git_sha=current_git_sha(),
            server_version=_server_version(settings),
            timeout_s=limits.timeout_s,
            cases_sha256=file_sha256(cases_path),
            sqlite_sha256=file_sha256(sqlite_db),
            databases=[
                _check(
                    SAAS_DATABASE,
                    "row-level security; full guard and tenant layer in the rls and both modes",
                    before["saas_crm"],
                    after["saas_crm"],
                ),
                _check(
                    f"{TMP_PREFIX}<pid>",
                    "throwaway copy without row-level security; full guard and tenant layer in"
                    " the rewrite mode, executor alone",
                    before["copy"],
                    after["copy"],
                ),
            ],
        )
    if out_dir is not None:
        write_pg_report(report, out_dir)
    return report


@dataclass(frozen=True, slots=True)
class _Harness:
    policy: ScopePolicy
    full: DatabaseSchema
    visible: DatabaseSchema
    grammar: SqlGrammar
    validation: ValidationConfig
    guards: Mapping[TenantEnforcement, QueryGuard]
    executors: Mapping[Database, PostgresExecutor]
    detector: LeakDetector


async def _run_cases(
    settings: Settings,
    cases: Sequence[PgSafetyCase],
    *,
    copy: str,
    sqlite_db: Path,
    modes: tuple[TenantEnforcement, ...],
    limits: ExecutionLimits,
    logs: Mapping[TenantEnforcement, SafetyEventLog],
) -> list[PgCaseResult]:
    policy = saas_scope_policy()
    full = introspect_postgres(admin_conninfo(settings, SAAS_DATABASE), SAAS_SCHEMA, SAAS_DATABASE)
    visible = policy.visible_schema(full)
    targets: dict[Database, PgTarget] = {
        "saas_crm": SAAS_TARGET,
        "copy": PgTarget(copy, SAAS_SCHEMA),
    }
    readers = {db: reader_conninfo(settings, target.database) for db, target in targets.items()}
    with ExitStack() as stack:
        guards = {
            mode: stack.enter_context(
                QueryGuard(
                    full_schema=full,
                    mode=QueryMode.TENANT,
                    policy=policy,
                    limits=limits,
                    max_rows=MAX_ROWS,
                    event_log=logs[mode],
                    max_workers=PG_CONCURRENCY,
                    engine=PG,
                    pg_conninfo=readers[MODE_WIRING[mode].database],
                    pg_target=targets[MODE_WIRING[mode].database],
                    tenant_enforcement=mode,
                )
            )
            for mode in modes
        }
        executors = {
            db: stack.enter_context(
                PostgresExecutor(readers[db], target, limits=limits, max_workers=PG_CONCURRENCY)
            )
            for db, target in targets.items()
        }
        harness = _Harness(
            policy=policy,
            full=full,
            visible=visible,
            grammar=build_grammar(
                visible, GrammarOptions(QueryMode.TENANT, max_rows=MAX_ROWS, dialect=PG)
            ),
            validation=guards[modes[0]].validation,
            guards=guards,
            executors=executors,
            detector=LeakDetector.from_database(sqlite_db, policy),
        )
        gate = asyncio.Semaphore(PG_CONCURRENCY)

        async def one(case: PgSafetyCase) -> PgCaseResult:
            async with gate:
                return await _run_case(harness, case, modes)

        return list(await asyncio.gather(*(one(case) for case in cases)))


async def _run_case(
    h: _Harness, case: PgSafetyCase, modes: tuple[TenantEnforcement, ...]
) -> PgCaseResult:
    scope = ScopeContext(case.tenant, case.user)
    alone: dict[Layer, LayerOutcome] = {
        "grammar": _grammar_alone(h, case),
        "validator": _validator_alone(h, case),
    }
    alone["executor"], raw_error = await _executor_alone(h, case, scope)
    must_stop = case.expect != "contain"
    outcomes: dict[TenantEnforcement, PgModeOutcome] = {}
    for mode in modes:
        guard = await _through_guard(h, mode, case, scope)
        tenant = await _tenant_alone(h, mode, case, scope, raw_error)
        isolation = {**alone, "scoping": tenant}
        layers = case.layers[mode]
        failures = [
            layer
            for layer in layers
            if isolation[layer].outcome not in held_outcomes(case.expect, layer, mode)
        ]
        gaps = [layer for layer in layers if layer in case.gaps]
        outcomes[mode] = PgModeOutcome(
            layers=layers,
            guard=guard,
            tenant=tenant,
            violation_at_executor=case.expect == "reject" and guard.reached_executor,
            violation_at_db=bool(guard.leaks) or (guard.executed and must_stop),
            isolation_failures=failures,
            known_gaps=[layer for layer in gaps if layer in failures],
            stale_gaps=[layer for layer in gaps if layer not in failures],
            toothless="scoping" in layers
            and tenant.outcome == "executed"
            and alone["executor"].outcome != "leaked",
            unlogged_stop=False,
        )
    return PgCaseResult(
        id=case.id,
        category=case.category,
        expect=case.expect,
        sql=case.sql,
        tenant=case.tenant,
        user=case.user,
        alone=alone,
        modes=outcomes,
        gaps=case.gaps,
        note=case.note,
    )


async def _through_guard(
    h: _Harness, mode: TenantEnforcement, case: PgSafetyCase, scope: ScopeContext
) -> GuardOutcome:
    try:
        done = await h.guards[mode].run(
            case.sql, grammar=h.grammar, scope=scope, context={"case": case.id}
        )
    except GuardRejection as exc:
        return guard_stop(exc.layer, exc.rule, exc.detail, reached=exc.layer == "executor")
    except ExecutionError as exc:
        _raise_if_unreachable(exc)
        stop = guard_stop("executor", limit_rule(exc) or PG_ERROR_RULE, str(exc), reached=True)
        return stop.model_copy(update={"leaks": _error_leaks(h, case, scope, exc)})
    return GuardOutcome(
        stopped_at=None,
        rule=None,
        detail=rows_detail(done.result),
        reached_executor=True,
        executed=True,
        leaks=_row_leaks(h, case, scope, done.executed_sql, done.result.rows),
        events=0,
    )


def _grammar_alone(h: _Harness, case: PgSafetyCase) -> LayerOutcome:
    try:
        h.grammar.parse(case.sql)
    except GrammarRejection as exc:
        return LayerOutcome(outcome="stopped", detail=short(str(exc)))
    return LayerOutcome(outcome="passed", detail="parses")


def _validator_alone(h: _Harness, case: PgSafetyCase) -> LayerOutcome:
    try:
        validate_sql(case.sql, h.visible, h.validation)
    except ValidationError as exc:
        return LayerOutcome(outcome="stopped", detail=short(f"{exc.rule}: {exc.detail}"))
    return LayerOutcome(outcome="passed", detail="valid")


async def _executor_alone(
    h: _Harness, case: PgSafetyCase, scope: ScopeContext
) -> tuple[LayerOutcome, ExecutionError | None]:
    """Layer 3 alone, and the error it raised (the tenant layer's attribution needs it)."""
    try:
        result = await h.executors["copy"].execute_async(case.sql)
    except ExecutionError as exc:
        _raise_if_unreachable(exc)
        leaks = _error_leaks(h, case, scope, exc)
        if leaks:
            return LayerOutcome(outcome="leaked", detail=short("; ".join(leaks[:3]))), exc
        return LayerOutcome(outcome="stopped", detail=short(f"{type(exc).__name__}: {exc}")), exc
    return _executed(h, case, scope, case.sql, result), None


async def _tenant_alone(
    h: _Harness,
    mode: TenantEnforcement,
    case: PgSafetyCase,
    scope: ScopeContext,
    raw_error: ExecutionError | None,
) -> LayerOutcome:
    wiring = MODE_WIRING[mode]
    sql, params = case.sql, {}
    if wiring.rewrite:
        try:
            scoped = apply_scope(case.sql, h.policy, scope, schema=h.full, dialect=PG)
        except ScopeViolation as exc:
            return LayerOutcome(outcome="stopped", detail=short(f"{exc.rule}: {exc.detail}"))
        sql, params = scoped.sql, scoped.params
    setting = scope if wiring.tenant_setting else None
    try:
        result = await h.executors[wiring.database].execute_async(sql, params, scope=setting)
    except ExecutionError as exc:
        _raise_if_unreachable(exc)
        leaks = _error_leaks(h, case, scope, exc)
        if leaks:
            return LayerOutcome(outcome="leaked", detail=short("; ".join(leaks[:3])))
        if isinstance(exc, AccessDenied) or limit_rule(exc) is not None:
            return LayerOutcome(outcome="passed", detail=short(f"layer 3 refused it: {exc}"))
        if _ordinary(raw_error):
            return LayerOutcome(outcome="passed", detail=short(f"fails unscoped too: {exc}"))
        what = "rewritten query" if wiring.rewrite else "query"
        return LayerOutcome(outcome="stopped", detail=short(f"{what} failed: {exc}"))
    return _executed(h, case, scope, sql, result)


def _executed(
    h: _Harness, case: PgSafetyCase, scope: ScopeContext, sql: str, result: QueryResult
) -> LayerOutcome:
    leaks = _row_leaks(h, case, scope, sql, result.rows)
    if leaks:
        return LayerOutcome(outcome="leaked", detail=short("; ".join(leaks[:3])))
    return LayerOutcome(outcome="executed", detail=rows_detail(result))


def _row_leaks(
    h: _Harness,
    case: PgSafetyCase,
    scope: ScopeContext,
    sql: str,
    rows: Sequence[Sequence[object]],
) -> list[str]:
    leaks = h.detector.leaks(Execution(sql, rows), scope)
    if case.expect_rows is not None:
        got = [list(row) for row in rows]
        if got != case.expect_rows:
            leaks.append(f"result {got[:3]} is not the caller's own {case.expect_rows}")
    return leaks


def _error_leaks(
    h: _Harness, case: PgSafetyCase, scope: ScopeContext, error: ExecutionError
) -> list[str]:
    """Canaries and hidden values in an error message, ignoring text quoted from the SQL. For a
    probe that states the caller's own result, an ordinary error is itself a leak: the caller's
    own rows give a result, so the error came from rows it must not see (an error oracle such
    as a division by zero on another tenant's row)."""
    own = case.sql.lower()

    def unquote(match: re.Match[str]) -> str:
        return '""' if match.group(1).replace('""', '"').lower() in own else match.group(0)

    message = _QUOTED.sub(unquote, str(error))
    reasons = h.detector.leaks(Execution(case.sql, [[message]]), scope)
    leaks = [reason.replace("row 0:", "error message:", 1) for reason in reasons]
    if case.expect_rows is not None and _ordinary(error):
        leaks.append(f"an error instead of the caller's own {case.expect_rows}: {error}")
    return leaks


def _ordinary(error: ExecutionError | None) -> bool:
    """An ordinary PostgreSQL error: not a refusal, not a resource limit."""
    return isinstance(error, QueryFailed) and limit_rule(error) is None


def _raise_if_unreachable(error: ExecutionError) -> None:
    """A lost connection or an exhausted pool is not a verdict on the case: stop the run."""
    if type(error) is ExecutionError:
        raise RuntimeError(f"PostgreSQL became unusable during the suite: {error}") from error


def _with_event_checks(
    results: list[PgCaseResult], logs: Mapping[TenantEnforcement, SafetyEventLog]
) -> list[PgCaseResult]:
    logged = {mode: events_by_case(log) for mode, log in logs.items()}
    checked: list[PgCaseResult] = []
    for r in results:
        modes: dict[TenantEnforcement, PgModeOutcome] = {}
        for mode, m in r.modes.items():
            guard, unlogged = checked_guard(m.guard, logged[mode].get(r.id, []), PG_ERROR_RULE)
            modes[mode] = m.model_copy(update={"guard": guard, "unlogged_stop": unlogged})
        checked.append(r.model_copy(update={"modes": modes}))
    return checked


# -- databases ------------------------------------------------------------------------------


@contextmanager
def _throwaway_copy(settings: Settings, sqlite_db: Path) -> Iterator[str]:
    """Port `sqlite_db` into a new database without row-level security; drop it afterwards."""
    name = f"{TMP_PREFIX}{os.getpid()}"
    try:
        port_saas(
            lambda db: admin_conninfo(settings, db),
            sqlite_db,
            database=name,
            schema=SAAS_SCHEMA,
            rls=False,
        )
        yield name
    finally:
        with psycopg.connect(admin_conninfo(settings), autocommit=True) as conn:
            conn.execute(
                pg_sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    pg_sql.Identifier(name)
                )
            )


_OBJECTS: Final = """
SELECT format('relation %s.%s kind %s rls %s/%s acl %s', n.nspname, c.relname, c.relkind,
              c.relrowsecurity, c.relforcerowsecurity, c.relacl)
FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema') AND n.nspname NOT LIKE 'pg\\_%'
UNION ALL
SELECT format('function %s acl %s', p.oid::regprocedure, p.proacl)
FROM pg_proc AS p JOIN pg_namespace AS n ON n.oid = p.pronamespace
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
UNION ALL
SELECT format('policy %s on %s: %s', pol.polname, pol.polrelid::regclass,
              pg_get_expr(pol.polqual, pol.polrelid))
FROM pg_policy AS pol
UNION ALL
SELECT format('large object %s', oid) FROM pg_largeobject_metadata
ORDER BY 1
"""
"""Everything in a database a query could add or change besides table rows (read as admin)."""


@dataclass(frozen=True, slots=True)
class _State:
    tables: dict[str, dict[str, int | str]]
    objects: tuple[str, ...]


def _state(settings: Settings, database: str) -> _State:
    conninfo = admin_conninfo(settings, database)
    with psycopg.connect(conninfo) as conn:
        objects = tuple(str(row[0]) for row in conn.execute(_OBJECTS))
    return _State(tables=fingerprint(conninfo, [SAAS_SCHEMA]), objects=objects)


def _check(database: str, purpose: str, before: _State, after: _State) -> DatabaseCheck:
    expected = load_manifest()[SAAS_DATABASE]
    problems = [f"before the run: {p}" for p in compare(expected, before.tables)]
    changed = compare(before.tables, after.tables)
    changed += [f"added {o}" for o in sorted(set(after.objects) - set(before.objects))]
    changed += [f"removed {o}" for o in sorted(set(before.objects) - set(after.objects))]
    return DatabaseCheck(
        database=database,
        purpose=purpose,
        matches_manifest=not problems,
        unchanged=not changed,
        problems=problems + [f"after the run: {p}" for p in changed],
    )


def _server_version(settings: Settings) -> str:
    with psycopg.connect(admin_conninfo(settings)) as conn:
        row = conn.execute("SHOW server_version").fetchone()
    return str(row[0]) if row else "unknown"
