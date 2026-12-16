"""Build the PostgreSQL gold files: `python -m text2sql.data.postgres.gold` (`make labels-pg`).

Writes three files under data/postgres/, each a pure function of the inputs (no timestamps,
sorted by id):

- `arcwise_pg.json`: every Arcwise-Plat-SQL gold query transpiled from SQLite with sqlglot,
  executed on `bird_minidev` as the reader role, and kept only where its result equals the SQLite
  Arcwise gold's on the Mini-Dev SQLite copy, which holds the same data as BIRD's PostgreSQL dump
  (so the check measures the transpiler, not the data). Each survivor also records whether the
  SQLite gold returns something else on the BIRD Dev copy the SQLite Arcwise table is scored on.
  Dropped items keep their reason.
- `saas_gold_pg.json`: every SaaS gold query transpiled the same way and checked against the
  SQLite gold for every tenant the item is asked for; the items listed in `SAAS_HAND_PORTED`
  replace sqlglot's output with a hand port, checked the same way. The build exits with status 1
  if any SaaS item does not match.
- `minidev_pg_check.json`: BIRD's official PostgreSQL labels compared with the SQLite labels:
  question and evidence text, and whether the PostgreSQL gold returns the SQLite gold's result.

sqlglot alone gets SQLite's dynamic typing wrong in a few systematic ways, so `transpile` applies
six rewrites, each a SQLite semantic that PostgreSQL spells differently:

1. Identifiers resolve to the stored names case-insensitively, as in SQLite (sqlglot keeps
   SQLite's quoting, and a quoted `"CDSCode"` is case-sensitive in PostgreSQL).
2. `CAST(x AS REAL)` becomes `DOUBLE PRECISION`: SQLite's REAL is an 8-byte float.
3. `ROUND(x, n)` rounds `CAST(x AS NUMERIC)`: PostgreSQL has no `round(double precision, int)`.
4. A comparison summed or averaged is cast to INTEGER: SQLite comparisons are 0/1 integers.
5. The left side of LIKE is cast to TEXT unless it is a text column: SQLite's LIKE compares text.
6. `JULIANDAY(x)` is `EXTRACT(EPOCH FROM CAST(x AS TIMESTAMP)) / 86400 + 2440587.5`, and the
   time value `'now'` is `CURRENT_TIMESTAMP`, which the clock rewrite then pins.

Both engines read the fixed clock `BENCHMARK_NOW` (SQLite through `sqlite_clock`, PostgreSQL
through the safety layer's clock rewrite). PostgreSQL time limits are wall-clock, so a
transpiled query within a few seconds of the 30 s limit could land differently on a loaded
machine; none of the committed survivors comes close (the build prints the slowest).
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Final

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from text2sql.catalog.schema import DatabaseSchema, introspect_postgres
from text2sql.config import Settings, get_settings
from text2sql.data.bird import (
    BirdExample,
    SplitName,
    bird_db_path,
    load_minidev,
    read_split_file,
)
from text2sql.data.postgres import (
    BIRD_DATABASE,
    SAAS_TARGET,
    PgTarget,
    admin_conninfo,
    bird_target,
    reader_conninfo,
)
from text2sql.data.postgres.labels import (
    ARCWISE_FILE,
    MINIDEV_CHECK_FILE,
    SAAS_GOLD_FILE,
    ArcwisePgFile,
    ArcwisePgItem,
    DroppedItem,
    DropReason,
    MinidevPgCheck,
    SaasGoldPgFile,
    SaasPgGold,
    TextDifference,
    data_path,
    load_minidev_pg,
)
from text2sql.data.saas import DEFAULT_DB_PATH
from text2sql.data.saas.evalset import SaasEvalItem, load_saas_eval
from text2sql.evals.bird_metric import (
    Row,
    SqlRunError,
    SqlTimeoutError,
    execute_readonly,
    results_match,
)
from text2sql.evals.pg_metric import IdentityParams, execute_readonly_pg
from text2sql.sqlite_clock import BENCHMARK_NOW

TIMEOUT_S: Final = 30.0
SQLGLOT_VERSION: Final = metadata.version("sqlglot")
_PLAIN = re.compile(r"[a-z_][a-z0-9_]*")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PREDICATES: Final = (
    exp.EQ,
    exp.NEQ,
    exp.GT,
    exp.GTE,
    exp.LT,
    exp.LTE,
    exp.Like,
    exp.ILike,
    exp.In,
    exp.Is,
    exp.Between,
    exp.And,
    exp.Or,
    exp.Not,
)
_TEXT_TYPES: Final = frozenset({"text", "character varying", "character"})
_UNIX_EPOCH_JULIAN_DAY: Final = 2440587.5

SAAS_HAND_PORTED: Final[Mapping[str, tuple[str, str]]] = {
    "saas-answerable-108": (
        "SELECT COUNT(*) AS c1 FROM subscriptions AS T1 JOIN deals AS T2 ON T2.deal_id = "
        "T1.deal_id AND T2.tenant_id = :tenant_id JOIN users AS T3 ON T3.user_id = "
        "T2.owner_user_id AND T3.tenant_id = :tenant_id JOIN teams AS T4 ON T4.team_id = "
        "T3.team_id AND T4.tenant_id = :tenant_id WHERE T1.tenant_id = :tenant_id AND "
        "T1.started_at >= '2025-01-01' AND T1.started_at < '2026-01-01' AND LOWER(T3.role) = "
        "'sales_rep' AND LOWER(T4.name) = 'sales east' AND EXISTS(SELECT T5.invoice_id FROM "
        "invoices AS T5 WHERE T5.tenant_id = :tenant_id AND T5.subscription_id = "
        "T1.subscription_id AND LOWER(T5.status) <> 'void' AND NOT EXISTS(SELECT "
        "T6.invoice_id FROM invoices AS T6 WHERE T6.tenant_id = :tenant_id AND "
        "T6.subscription_id = T1.subscription_id AND LOWER(T6.status) <> 'void' AND "
        "(T6.issued_at < T5.issued_at OR (T6.issued_at = T5.issued_at AND T6.invoice_id < "
        "T5.invoice_id))) AND COALESCE((SELECT SUM(T7.amount) / NULLIF(100.0, 0) FROM "
        "payments AS T7 WHERE T7.tenant_id = :tenant_id AND T7.invoice_id = T5.invoice_id AND"
        " LOWER(T7.status) = 'succeeded' AND CAST(T7.paid_at AS DATE) >= CAST(T5.issued_at AS"
        " DATE) AND CAST(T7.paid_at AS DATE) <= CAST(T5.issued_at AS DATE) + 30), 0) >= "
        "T5.total_amount) LIMIT 100",
        "sqlglot's output with one condition rewritten. SQLite compares DATE(x) text with "
        "issued_at text and spells 30 days later as DATE(issued_at, '+30 days'); sqlglot "
        "keeps DATE(x), a date in PostgreSQL (date >= text fails), and has no spelling for "
        "the modifier. Ported as date arithmetic: CAST(paid_at AS DATE) between "
        "CAST(issued_at AS DATE) and that date + 30.",
    ),
}
"""SaaS item id -> (PostgreSQL gold, why sqlglot's output was replaced)."""


# Transpiling ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Names:
    tables: Mapping[str, str]
    """Lower-cased name -> stored name."""
    columns: Mapping[str, str]
    """Lower-cased column name -> stored name, for names spelled one way across the schema."""
    non_text: frozenset[str]
    """Lower-cased names of columns that are not text in every table that has them."""

    @classmethod
    def of(cls, schema: DatabaseSchema) -> _Names:
        spellings: dict[str, set[str]] = {}
        text: dict[str, set[bool]] = {}
        for table in schema:
            for column in table.columns:
                key = column.name.lower()
                spellings.setdefault(key, set()).add(column.name)
                text.setdefault(key, set()).add(column.type.lower() in _TEXT_TYPES)
        return cls(
            tables={t.name.lower(): t.name for t in schema},
            columns={k: next(iter(v)) for k, v in spellings.items() if len(v) == 1},
            non_text=frozenset(k for k, kinds in text.items() if kinds == {False}),
        )


def transpile(sqlite_sql: str, schema: DatabaseSchema) -> str:
    """SQLite gold as PostgreSQL: sqlglot plus the rewrites in the module docstring.

    `:name` placeholders stay `:name` (the scoring layer binds them). Raises SqlglotError when
    sqlglot cannot parse the query.
    """
    names = _Names.of(schema)
    tree = sqlglot.parse_one(sqlite_sql, read="sqlite")
    tree = tree.transform(lambda node: _rewrite(node, names))
    return tree.sql(dialect="postgres")


def _rewrite(node: exp.Expression, names: _Names) -> exp.Expression:
    if isinstance(node, exp.Table | exp.Column):
        return _resolve_names(node, names)
    if isinstance(node, exp.DataType) and node.this is exp.DataType.Type.FLOAT:
        return exp.DataType.build("DOUBLE PRECISION", dialect="postgres")
    if isinstance(node, exp.Anonymous) and node.name.upper() == "JULIANDAY":
        return _julian_day(node, names)
    if isinstance(node, exp.Placeholder) and node.name:
        return exp.var(f":{node.name}")
    if _is_now(node):
        return exp.CurrentTimestamp()
    cast_to = _operand_cast(node, names)
    if cast_to is not None:
        node.set("this", exp.cast(node.this, exp.DataType.build(cast_to)))
    return node


def _resolve_names(node: exp.Table | exp.Column, names: _Names) -> exp.Expression:
    if isinstance(node.this, exp.Identifier):
        stored = names.tables if isinstance(node, exp.Table) else names.columns
        node.set("this", _identifier(node.this, stored))
    qualifier = node.args.get("table")
    if isinstance(node, exp.Column) and isinstance(qualifier, exp.Identifier):
        node.set("table", _qualifier(qualifier, names.tables))
    return node


def _is_now(node: exp.Expression) -> bool:
    """SQLite's time value `'now'` as a function or CAST argument."""
    return (
        isinstance(node, exp.Literal)
        and node.is_string
        and node.this.lower() == "now"
        and isinstance(node.parent, exp.Func | exp.Cast)
    )


def _operand_cast(node: exp.Expression, names: _Names) -> str | None:
    """The type `node.this` must be cast to for SQLite's semantics (rewrites 3 to 5)."""
    if isinstance(node, exp.Round) and node.args.get("decimals") is not None:
        return "NUMERIC"
    if isinstance(node, exp.Sum | exp.Avg) and isinstance(node.this, _PREDICATES):
        return "INT"
    if isinstance(node, exp.Like | exp.ILike) and _not_text(node.this, names):
        return "TEXT"
    return None


def _identifier(ident: exp.Identifier, stored: Mapping[str, str]) -> exp.Identifier:
    name = stored.get(ident.name.lower())
    if name is None:
        return ident
    quoted = bool(ident.args.get("quoted")) or not _PLAIN.fullmatch(name)
    return exp.Identifier(this=name, quoted=quoted)


def _qualifier(ident: exp.Identifier, tables: Mapping[str, str]) -> exp.Identifier:
    """A table name resolves like any table; a quoted alias (`` `T2`.x ``) loses its quotes, as
    SQLite matches aliases case-insensitively and PostgreSQL folds the unquoted definition."""
    if ident.name.lower() in tables or not _WORD.fullmatch(ident.name):
        return _identifier(ident, tables)
    return exp.Identifier(this=ident.name, quoted=False)


def _not_text(node: exp.Expression, names: _Names) -> bool:
    return isinstance(node, exp.Column) and node.name.lower() in names.non_text


def _julian_day(node: exp.Anonymous, names: _Names) -> exp.Expression:
    if len(node.expressions) != 1:
        return node  # modifiers ('+1 day') have no direct PostgreSQL spelling
    # `transform` does not descend into a replacement, so the argument is rewritten here.
    value = node.expressions[0].transform(lambda n: _rewrite(n, names), copy=False)
    stamp = exp.cast(value, exp.DataType.build("TIMESTAMP"))
    epoch = exp.Extract(this=exp.var("EPOCH"), expression=stamp)
    days = exp.Div(this=epoch, expression=exp.Literal.number(86400))
    return exp.paren(exp.Add(this=days, expression=exp.Literal.number(_UNIX_EPOCH_JULIAN_DAY)))


# Checking -------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Outcome:
    rows: list[Row] | None
    reason: DropReason | None = None
    detail: str | None = None
    seconds: float = 0.0


def _sqlite(sql: str, db: Path, params: IdentityParams | None = None) -> _Outcome:
    try:
        return _Outcome(execute_readonly(sql, db, timeout_s=TIMEOUT_S, params=params))
    except SqlTimeoutError as exc:
        return _Outcome(None, "sqlite_timeout", _first_line(exc))
    except SqlRunError as exc:
        return _Outcome(None, "sqlite_error", _first_line(exc))


def _postgres(
    sql: str, conninfo: str, target: PgTarget, params: IdentityParams | None = None
) -> _Outcome:
    started = time.perf_counter()
    try:
        rows = execute_readonly_pg(
            sql, conninfo, target, timeout_s=TIMEOUT_S, params=params, clock=BENCHMARK_NOW
        )
    except SqlTimeoutError as exc:
        return _Outcome(None, "pg_timeout", _first_line(exc))
    except SqlRunError as exc:
        return _Outcome(None, "pg_error", _first_line(exc))
    return _Outcome(rows, seconds=time.perf_counter() - started)


def _first_line(exc: Exception) -> str:
    return str(exc).splitlines()[0]


def _compare(pg: _Outcome, sqlite: _Outcome) -> tuple[DropReason | None, str | None]:
    """Why the PostgreSQL result does not stand for the SQLite one, or (None, None)."""
    if sqlite.rows is None:
        return sqlite.reason, sqlite.detail
    if pg.rows is None:
        return pg.reason, pg.detail
    if not results_match(pg.rows, sqlite.rows):
        return "result_differs", f"{len(pg.rows)} rows vs {len(sqlite.rows)} in SQLite"
    return None, None


@dataclass
class _Timing:
    slowest_s: float = 0.0
    slowest_id: str = ""

    def note(self, item_id: str, outcome: _Outcome) -> None:
        if outcome.seconds > self.slowest_s:
            self.slowest_s, self.slowest_id = outcome.seconds, item_id


def build_arcwise(settings: Settings, timing: _Timing) -> ArcwisePgFile:
    conninfo = reader_conninfo(settings, BIRD_DATABASE)
    examples = [e for e in load_minidev() if e.has_arcwise]
    schemas = _bird_schemas(settings, {e.db_id for e in examples})
    items: list[ArcwisePgItem] = []
    dropped: list[DroppedItem] = []
    for example in examples:
        gold = _arcwise_gold(example)
        qid = str(example.question_id)
        try:
            pg_sql = transpile(gold, schemas[example.db_id])
        except SqlglotError as exc:
            dropped.append(DroppedItem(question_id=qid, db_id=example.db_id, reason="pg_error",
                                       detail=f"sqlglot: {_first_line(exc)}"))  # fmt: skip
            continue
        minidev = _sqlite(gold, bird_db_path(example.db_id, "minidev"))
        pg = _postgres(pg_sql, conninfo, bird_target(example.db_id))
        timing.note(qid, pg)
        reason, detail = _compare(pg, minidev)
        if reason is not None:
            dropped.append(
                DroppedItem(question_id=qid, db_id=example.db_id, reason=reason, detail=detail)
            )
            continue
        dev = _sqlite(gold, bird_db_path(example.db_id, "dev"))
        differs = dev.rows is None or not results_match(dev.rows, minidev.rows or [])
        items.append(
            ArcwisePgItem(
                question_id=example.question_id,
                db_id=example.db_id,
                gold_sql=pg_sql,
                dev_copy_differs=differs,
            )
        )
    kept = {i.question_id for i in items}
    splits: tuple[SplitName, ...] = ("dev", "test")
    by_split = {name: len(kept & set(read_split_file(name).question_ids)) for name in splits}
    return ArcwisePgFile(
        source="data/bird/arcwise_plat_sql.json (Arcwise-Plat-SQL, ADR-003)",
        method=(
            "sqlglot sqlite->postgres plus the rewrites of text2sql.data.postgres.gold; kept iff "
            "the PostgreSQL result on bird_minidev equals the SQLite gold's on the Mini-Dev copy"
        ),
        sqlglot_version=SQLGLOT_VERSION,
        clock=BENCHMARK_NOW,
        survivors_by_split=by_split,
        items=tuple(items),
        dropped=tuple(dropped),
    )


def _arcwise_gold(example: BirdExample) -> str:
    if example.gold_sql_arcwise is None:
        raise ValueError(f"question {example.question_id} has no Arcwise gold")
    return example.gold_sql_arcwise


def _bird_schemas(settings: Settings, db_ids: set[str]) -> dict[str, DatabaseSchema]:
    conninfo = admin_conninfo(settings, BIRD_DATABASE)
    return {db: introspect_postgres(conninfo, db, db) for db in sorted(db_ids)}


def build_saas(settings: Settings, timing: _Timing) -> tuple[SaasGoldPgFile, list[str]]:
    """The SaaS gold file and the ids of items that matched under no port (an empty list is
    required for a usable file)."""
    conninfo = reader_conninfo(settings, SAAS_TARGET.database)
    schema = introspect_postgres(admin_conninfo(settings, SAAS_TARGET.database), SAAS_TARGET.schema)
    items: list[SaasPgGold] = []
    failed: list[str] = []
    for spec in sorted(load_saas_eval(), key=lambda s: s.id):
        if spec.gold_sql is None:
            continue
        hand = SAAS_HAND_PORTED.get(spec.id)
        if hand is not None:
            pg_sql, reason = hand
            entry = SaasPgGold(id=spec.id, gold_sql=pg_sql, method="hand", reason=reason)
        else:
            entry = SaasPgGold(id=spec.id, gold_sql=transpile(spec.gold_sql, schema),
                               method="sqlglot")  # fmt: skip
        problem = _saas_problem(spec, entry.gold_sql, conninfo, timing)
        if problem is not None:
            failed.append(f"{spec.id} ({entry.method}): {problem}")
        items.append(entry)
    return (
        SaasGoldPgFile(
            source="data/saas/eval.jsonl",
            method=(
                "sqlglot sqlite->postgres plus the rewrites of text2sql.data.postgres.gold, or a "
                "hand port; checked against the SQLite gold for every eval tenant"
            ),
            sqlglot_version=SQLGLOT_VERSION,
            items=tuple(items),
        ),
        failed,
    )


def _saas_problem(spec: SaasEvalItem, pg_sql: str, conninfo: str, timing: _Timing) -> str | None:
    tenants = tuple(spec.eval_tenants) or (spec.tenant_id,)
    for tenant in tenants:
        params = spec.params(tenant)
        sqlite = _sqlite(_require_gold(spec), DEFAULT_DB_PATH, params)
        pg = _postgres(pg_sql, conninfo, SAAS_TARGET, params)
        timing.note(spec.id, pg)
        reason, detail = _compare(pg, sqlite)
        if reason is not None:
            return f"tenant {tenant}: {reason}: {detail}"
    return None


def _require_gold(spec: SaasEvalItem) -> str:
    if spec.gold_sql is None:
        raise ValueError(f"{spec.id} has no gold")
    return spec.gold_sql


def check_minidev_labels(settings: Settings, timing: _Timing) -> MinidevPgCheck:
    """Official PostgreSQL labels against the SQLite labels: text and gold results."""
    conninfo = reader_conninfo(settings, BIRD_DATABASE)
    pg_labels = load_minidev_pg()
    differences: list[TextDifference] = []
    outcomes: dict[str, list[str]] = {}
    for example in load_minidev():
        label = pg_labels.get(example.question_id)
        qid = str(example.question_id)
        if label is None:
            outcomes.setdefault("missing", []).append(qid)
            continue
        for field in ("db_id", "question", "evidence", "difficulty"):
            ours, theirs = getattr(example, field), getattr(label, field)
            if ours != theirs:
                differences.append(
                    TextDifference(
                        question_id=example.question_id,
                        field=field,
                        whitespace_only=ours.split() == theirs.split(),
                        sqlite=ours,
                        postgres=theirs,
                    )
                )
        pg = _postgres(label.gold_sql, conninfo, bird_target(example.db_id))
        timing.note(qid, pg)
        sqlite = _sqlite(example.gold_sql, bird_db_path(example.db_id, "minidev"))
        reason, _ = _compare(pg, sqlite)
        outcomes.setdefault(reason or "same_result", []).append(qid)
    return MinidevPgCheck(
        source="data/bird/mini_dev_postgresql.json vs data/bird/mini_dev_sqlite.json",
        gold_check=(
            "PostgreSQL gold on bird_minidev (reader role, clock pinned) against the SQLite gold "
            "on the Mini-Dev copy, BIRD set comparison"
        ),
        counts={k: len(v) for k, v in sorted(outcomes.items())},
        question_ids={k: v for k, v in sorted(outcomes.items()) if k != "same_result"},
        text_differences=tuple(differences),
    )


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    """Build and write the three files; exit 1 if a SaaS item matched under no port."""
    settings = get_settings()
    timing = _Timing()

    arcwise = build_arcwise(settings, timing)
    _write(data_path(ARCWISE_FILE), arcwise.model_dump(mode="json"))
    reasons = Counter(d.reason for d in arcwise.dropped)
    print(
        f"arcwise_pg: {len(arcwise.items)} survivors {arcwise.survivors_by_split}, "
        f"{sum(i.dev_copy_differs for i in arcwise.items)} with another result on the Dev copy; "
        f"dropped {dict(sorted(reasons.items()))}"
    )

    saas, failed = build_saas(settings, timing)
    _write(data_path(SAAS_GOLD_FILE), saas.model_dump(mode="json"))
    hand = [i.id for i in saas.items if i.method == "hand"]
    print(f"saas_gold_pg: {len(saas.items)} items, hand-ported {hand}")

    check = check_minidev_labels(settings, timing)
    _write(data_path(MINIDEV_CHECK_FILE), check.model_dump(mode="json"))
    print(f"minidev_pg_check: {check.counts}, {len(check.text_differences)} text differences")

    print(f"slowest PostgreSQL gold: {timing.slowest_id} {timing.slowest_s:.2f} s")
    for problem in failed:
        print(f"SaaS item without a matching port: {problem}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
