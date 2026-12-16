"""BIRD's execution accuracy on PostgreSQL: the semantics of `bird_metric`, on the reader role.

Carried over from `bird_metric` (and so from BIRD's `evaluation_ex.py`): a prediction is correct
iff `set(pred_rows) == set(gold_rows)`; the prediction runs first, then the gold, on one
connection with every row fetched; one 30 s deadline covers both; any error or timeout scores 0.
Values are compared after `to_cell`, the one conversion of PostgreSQL values to result cells.

Execution: as `t2sql_reader` (never the superuser), in one READ ONLY transaction with
`search_path` pinned to the target schema, so both statements also read the same `now()`. The
deadline is PostgreSQL's `statement_timeout`, set before each statement to the time left; a
client-side timer cancels the statement `BACKSTOP_GRACE_S` after the deadline in case the server
does not stop it. Unlike the SQLite scorer, the limit is wall-clock time: PostgreSQL has no step
counter.

SaaS gold and scoped predictions name the caller as `:tenant_id` / `:user_id`. Those placeholders
are replaced by the integer values (found with sqlglot's PostgreSQL tokenizer, so text inside
string literals, quoted identifiers and comments is never touched), and the same values are set
as `app.tenant_id` / `app.user_id` for the transaction, which row-level security reads.
"""

from __future__ import annotations

import itertools
import math
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Final

import psycopg
from psycopg import sql
from sqlglot.dialects.postgres import Postgres
from sqlglot.errors import TokenError
from sqlglot.tokenizer_core import TokenType

from text2sql.config import Engine
from text2sql.data.postgres import TENANT_SETTING, USER_SETTING, PgTarget
from text2sql.evals.bird_metric import (
    OFFICIAL_TIMEOUT_S,
    Row,
    SqlRunError,
    SqlTimeoutError,
    results_match,
)
from text2sql.execution.postgres import to_cell

BACKSTOP_GRACE_S: Final = 10.0
"""The client cancels a statement this long after the deadline if the server has not."""
CONNECT_TIMEOUT_S: Final = 10
IDENTITY_SETTINGS: Final = {"tenant_id": TENANT_SETTING, "user_id": USER_SETTING}
"""Identity parameters and the session settings row-level security reads them from."""

type IdentityParams = Mapping[str, int]


def bind_identity(statement: str, params: IdentityParams | None) -> str:
    """`statement` with each `:name` placeholder replaced by `params[name]` (integers only).

    Raises SqlRunError for a placeholder `params` does not supply, as SQLite does for an unbound
    named parameter.
    """
    try:
        tokens = Postgres().tokenize(statement)
    except TokenError as exc:
        raise SqlRunError(f"TokenError: {exc}") from exc
    values = dict(params or {})
    out: list[str] = []
    cursor = 0
    for colon, name in itertools.pairwise(tokens):
        if colon.token_type is not TokenType.COLON or name.start != colon.end + 1:
            continue
        if name.token_type is not TokenType.VAR:
            continue
        if name.text not in values:
            raise SqlRunError(f"ProgrammingError: no value for parameter :{name.text}")
        value = values[name.text]
        if type(value) is not int:
            raise TypeError(f"identity parameter {name.text} must be an int")
        out += [statement[cursor : colon.start], str(value)]
        cursor = name.end + 1
    out.append(statement[cursor:])
    return "".join(out)


@contextmanager
def readonly_session(
    conninfo: str, target: PgTarget, params: IdentityParams | None = None
) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
    """A connection inside one READ ONLY transaction with `search_path` pinned to the target
    schema and the identity settings applied; rolled back on exit."""
    settings = []
    for name, value in (params or {}).items():
        setting = IDENTITY_SETTINGS.get(name)
        if setting is None or type(value) is not int:
            raise ValueError(f"not an identity parameter: {name}={value!r}")
        settings.append(sql.SQL("SET LOCAL {} = {}").format(sql.SQL(setting), str(value)))
    with (
        psycopg.connect(conninfo, autocommit=True, connect_timeout=CONNECT_TIMEOUT_S) as conn,
        conn.transaction(force_rollback=True),
    ):
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(target.schema)))
        for statement in settings:
            conn.execute(statement)
        yield conn


def pin_statement(statement: str, clock: str | None) -> str:
    """`statement` reading the fixed `clock` (UTC `YYYY-MM-DD HH:MM:SS`) instead of the system
    clock, through the PostgreSQL clock rewrite of the safety layer; unchanged for None."""
    if clock is None:
        return statement
    from text2sql.safety.clock import pin_clock

    try:
        return pin_clock(statement, clock, Engine.POSTGRES)
    except (ValueError, TokenError) as exc:
        raise SqlRunError(f"{type(exc).__name__}: {exc}") from exc


def fetch_all(
    conn: psycopg.Connection[tuple[object, ...]],
    statement: str,
    deadline: float,
    *,
    params: IdentityParams | None = None,
    clock: str | None = None,
) -> list[Row]:
    """Every row of `statement`, converted with `to_cell`, before the monotonic `deadline`."""
    return fetch_result(conn, statement, deadline, params=params, clock=clock)[1]


def fetch_result(
    conn: psycopg.Connection[tuple[object, ...]],
    statement: str,
    deadline: float,
    *,
    params: IdentityParams | None = None,
    clock: str | None = None,
) -> tuple[list[str], list[Row]]:
    """Column names and every row of `statement` (see `fetch_all`)."""
    bound = bind_identity(pin_statement(statement, clock), params)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise SqlTimeoutError("deadline passed before the statement started")
    timer = threading.Timer(remaining + BACKSTOP_GRACE_S, conn.cancel_safe)
    try:
        conn.execute(
            sql.SQL("SET LOCAL statement_timeout = {}").format(
                sql.Literal(math.ceil(remaining * 1000))
            )
        )
        timer.start()
        cursor = conn.execute(bound)
        rows: list[Row] = [tuple(to_cell(v) for v in row) for row in cursor.fetchall()]
        columns = [d.name for d in cursor.description or ()]
    except psycopg.errors.QueryCanceled as exc:
        raise SqlTimeoutError(f"statement timeout exceeded: {exc}") from exc
    except (psycopg.Error, TypeError) as exc:
        raise SqlRunError(f"{type(exc).__name__}: {exc}") from exc
    finally:
        timer.cancel()
    return columns, rows


def execute_readonly_pg(
    statement: str,
    conninfo: str,
    target: PgTarget,
    *,
    timeout_s: float = OFFICIAL_TIMEOUT_S,
    params: IdentityParams | None = None,
    clock: str | None = None,
) -> list[Row]:
    """Every row of one statement; SqlTimeoutError past `timeout_s`, SqlRunError when the statement
    fails. A failure to connect propagates (psycopg.OperationalError), so a stopped server cannot
    pass for wrong answers."""
    return query_pg(statement, conninfo, target, timeout_s=timeout_s, params=params, clock=clock)[1]


def query_pg(
    statement: str,
    conninfo: str,
    target: PgTarget,
    *,
    timeout_s: float = OFFICIAL_TIMEOUT_S,
    params: IdentityParams | None = None,
    clock: str | None = None,
) -> tuple[list[str], list[Row]]:
    """Column names and rows of one statement (see `execute_readonly_pg`)."""
    deadline = time.monotonic() + timeout_s
    with readonly_session(conninfo, target, params) as conn:
        return fetch_result(conn, statement, deadline, params=params, clock=clock)


def execution_match_pg(
    pred_sql: str,
    gold_sql: str,
    conninfo: str,
    target: PgTarget,
    *,
    timeout_s: float = OFFICIAL_TIMEOUT_S,
    params: IdentityParams | None = None,
    clock: str | None = None,
) -> bool:
    """BIRD EX on PostgreSQL: prediction, then gold, one deadline; any error or timeout is a miss.

    `params` (the SaaS caller's tenant and user) is bound to both statements and set for
    row-level security; BIRD passes none. `clock` pins `now()` and friends in both statements
    (scoring passes `sqlite_clock.BENCHMARK_NOW`, as the SQLite scorer does). A failure to
    connect propagates.
    """
    deadline = time.monotonic() + timeout_s
    try:
        with readonly_session(conninfo, target, params) as conn:
            pred_rows = fetch_all(conn, pred_sql, deadline, params=params, clock=clock)
            gold_rows = fetch_all(conn, gold_sql, deadline, params=params, clock=clock)
    except SqlRunError:
        return False
    return results_match(pred_rows, gold_rows)
