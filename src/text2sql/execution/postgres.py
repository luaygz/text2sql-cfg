"""Layer 3 for PostgreSQL: `PostgresExecutor` runs one statement as the reader role (ADR-022).

Each query runs on a pooled connection of `t2sql_reader` (autocommit on, so every transaction is
the executor's own):

    BEGIN READ ONLY
    SET LOCAL statement_timeout, lock_timeout, idle_in_transaction_session_timeout, work_mem,
              search_path = "<target schema>", TimeZone = 'UTC'
    SET LOCAL app.tenant_id = '<id>' [, app.user_id = '<id>']    -- only with a ScopeContext
    DECLARE "t2sql_result" NO SCROLL CURSOR FOR <sql>             -- extended protocol
    FETCH FORWARD <max_rows + 1> FROM "t2sql_result"              -- streamed row by row
    ROLLBACK

and the pool runs DISCARD ALL before the connection serves another query. SET LOCAL ends with the
transaction, so nothing a query sets reaches the next one; DISCARD ALL also resets anything that
could outlive it. The identity settings come from the caller's `ScopeContext`, whose fields are
ints by contract, never from the SQL text. The role's own defaults (`roles.ROLE_SETTINGS`) hold
the same limits in case a transaction ever skipped them.

What the database enforces rather than this module: read-only (the transaction, the role's
default, and grants of nothing but SELECT), which relations and columns can be read (column-level
grants; there is no authorizer, so `AccessPolicy` has no PostgreSQL counterpart), which functions
can be called (EXECUTE revoked from PUBLIC on the dangerous ones), and row-level security on the
SaaS tenant tables. DECLARE accepts a single SELECT or VALUES, and the extended protocol refuses
more than one statement, so a stacked or data-modifying statement fails before it runs.

Time: there is no step counter, so every limit is wall time. statement_timeout is `timeout_s` for
every statement; the server cancels a statement that reaches it and the connection stays usable.
A client-side deadline cancels whatever is running after `executor.kill_after(limits)`, the
moment SandboxedExecutor kills its worker: `timeout_s + 1 s` while `ExecutionLimits.wall_clock`
is on (a user is waiting), `max(5 x timeout_s, timeout_s + 10 s)` for evaluation runs. It covers
several statements adding up and a server that stops answering. Either raises `QueryTimeout`; a
connection cancelled by the deadline is closed rather than reused. Unlike steps, wall time
depends on load, so evaluation outcomes near the limit can differ between runs.

Size: rows arrive one at a time (libpq single-row mode), so the client holds one row beyond what
it has counted. `max_rows` and `max_result_bytes` are counted exactly as by the SQLite sandbox
(`sandbox.cell_bytes`); `max_value_bytes` applies to returned values only, since PostgreSQL has no
limit on values built during a query besides its own 1 GB, and `max_memory_bytes` does not apply
(no worker process). `ExecutionLimits.clock` is applied by `text2sql.safety.clock.pin_clock`.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import threading
import time
import weakref
from collections.abc import Generator
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from decimal import Decimal
from types import TracebackType
from typing import TYPE_CHECKING, Final, Self, cast
from uuid import UUID

import psycopg
from psycopg import errors as pg_errors
from psycopg import sql as pg_sql
from psycopg.rows import TupleRow
from psycopg_pool import ConnectionPool, PoolTimeout
from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import SqlglotError
from sqlglot.tokenizer_core import TokenType

from text2sql.config import Engine
from text2sql.data.postgres import TENANT_SETTING, USER_SETTING, PgTarget
from text2sql.execution.errors import (
    AccessDenied,
    ExecutionError,
    QueryFailed,
    QueryTimeout,
    ResultTooLarge,
)
from text2sql.execution.executor import kill_after
from text2sql.execution.models import Cell, ExecutionLimits, Params, QueryResult, Row
from text2sql.execution.sandbox import cell_bytes
from text2sql.safety.clock import pin_clock

if TYPE_CHECKING:
    from text2sql.safety.policy import ScopeContext

CURSOR: Final = "t2sql_result"
LOCK_TIMEOUT: Final = "500ms"
IDLE_IN_TRANSACTION_TIMEOUT: Final = "5s"
WORK_MEM: Final = "16MB"
CONNECT_TIMEOUT_S: Final = 10.0
"""Longest wait for a pooled connection (a new one when the pool has none free)."""
CANCEL_TIMEOUT_S: Final = 5.0
DEFAULT_LIMITS: Final = ExecutionLimits()

_TOKENIZER: Final = Dialect.get_or_raise("postgres")
_DENIED: Final = re.compile(r"permission denied for (materialized view|\w+) (.+)")
_READ_OBJECTS: Final = frozenset({"table", "view", "materialized view", "sequence", "column"})
_CALL_OBJECTS: Final = frozenset({"function", "procedure", "aggregate"})


def to_cell(value: object) -> Cell:  # noqa: PLR0911 - one case per value type
    """The one conversion of a psycopg value (default loaders, text format) to a `Cell`; the
    executor and the scoring of gold SQL both use it, so their results compare.

    None, str, int and float stay as they are (float4 arrives as PostgreSQL's shortest exact text,
    so CAST(0.1 AS REAL) is 0.1); bool becomes 1/0, as SQLite stores it. A Decimal with no
    fractional digits written (SUM of integers, an integral CAST to NUMERIC) becomes an int, any
    other a float (AVG, ROUND): the types SQLite returns for the same expressions. bytes-like
    values become bytes. Dates and times become ISO text: `2026-10-16`, `2026-10-16 12:00:00`,
    a timestamptz in UTC as `2026-10-16 12:00:00+00:00`, `12:00:00`. An interval (timedelta,
    which psycopg builds with 30-day months and 365-day years) becomes `str(timedelta)`, and a UUID
    its text. Anything else raises TypeError.
    """
    match value:
        case None | str() | float():
            return value
        case bool():
            return int(value)
        case int():
            return value
        case Decimal():
            exponent = value.as_tuple().exponent
            return int(value) if isinstance(exponent, int) and exponent >= 0 else float(value)
        case bytes():
            return value
        case bytearray() | memoryview():
            return bytes(value)
        case datetime() if value.tzinfo is None:
            return value.isoformat(sep=" ")
        case datetime():
            return value.astimezone(UTC).isoformat(sep=" ")
        case date() | clock_time():
            return value.isoformat()
        case timedelta() | UUID():
            return str(value)
    raise TypeError(f"unsupported result type {type(value).__name__}")


def bind_params(sql: str, params: Params | None) -> tuple[str, tuple[int | float | str, ...]]:
    """`sql` with the `:name` placeholders of `params` replaced by `$1`, `$2`, ... (in order of
    first use), and the values in that order.

    The placeholders are found on sqlglot's PostgreSQL tokens, so text inside literals and quoted
    identifiers is never touched, and the values are never written into the text. The executor
    runs the result through psycopg's raw cursor, which takes `$n` as they are and gives `%` no
    meaning. A `:name` not in `params` is left for PostgreSQL to reject; positional `$n` already
    in the text would receive these values, so it raises QueryFailed. Without params the text is
    returned unchanged.
    """
    if not params:
        return sql, ()
    try:
        tokens = _TOKENIZER.tokenize(sql)
    except SqlglotError as exc:
        raise QueryFailed(f"cannot read the query: {str(exc).splitlines()[0]}") from None
    numbers: dict[str, int] = {}
    edits: list[tuple[int, int, str]] = []
    for i, token in enumerate(tokens):
        if token.token_type is TokenType.PARAMETER:
            raise QueryFailed("positional parameters ($1, ...) are not accepted")
        following = tokens[i + 1] if i + 1 < len(tokens) else None
        if (
            token.token_type is TokenType.COLON
            and following is not None
            and following.token_type is TokenType.VAR
            and following.start == token.end + 1
            and following.text in params
        ):
            number = numbers.setdefault(following.text, len(numbers) + 1)
            edits.append((token.start, following.end, f"${number}"))
    for start, end, text in reversed(edits):
        sql = sql[:start] + text + sql[end + 1 :]
    return sql, tuple(params[name] for name in numbers)


class PostgresExecutor:
    """Runs model SQL against one schema of one database; safe to share between threads.

    `conninfo` must connect as the reader role (`text2sql.data.postgres.reader_conninfo`).
    Executors with the same conninfo share one connection pool, sized to the sum of their
    `max_workers`; each executor runs at most `max_workers` statements at once.
    """

    def __init__(
        self,
        conninfo: str,
        target: PgTarget,
        *,
        limits: ExecutionLimits = DEFAULT_LIMITS,
        max_workers: int = 2,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1")
        self._conninfo = conninfo
        self._target = target
        self._limits = limits
        self._max_workers = max_workers
        self._slots = threading.BoundedSemaphore(max_workers)
        self._lock = threading.Lock()
        self._closed = False
        self._gates: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
            weakref.WeakKeyDictionary()
        )
        self._pool = _POOLS.acquire(conninfo, max_workers)

    def execute(
        self,
        sql: str,
        params: Params | None = None,
        *,
        limits: ExecutionLimits | None = None,
        scope: ScopeContext | None = None,
    ) -> QueryResult:
        """Run one statement. Raises QueryTimeout, AccessDenied or QueryFailed; never retries.

        `params` binds the `:tenant_id` / `:user_id` placeholders the scoping layer emits;
        `scope` sets `app.tenant_id` (and `app.user_id`) for row-level security. `limits`
        overrides the executor's limits for this call, clock included.
        """
        limits = limits or self._limits
        if limits.clock is not None:
            sql = pin_clock(sql, limits.clock, Engine.POSTGRES)
        query, args = bind_params(sql, params)
        with self._slots:
            with self._lock:
                if self._closed:
                    raise RuntimeError("executor is closed")
            try:
                conn = self._pool.getconn()
            except PoolTimeout as exc:
                raise ExecutionError(
                    f"no PostgreSQL connection within {CONNECT_TIMEOUT_S:g} s"
                ) from exc
            try:
                return self._run(conn, query, args, limits, scope)
            finally:
                self._pool.putconn(conn)

    async def execute_async(
        self,
        sql: str,
        params: Params | None = None,
        *,
        limits: ExecutionLimits | None = None,
        scope: ScopeContext | None = None,
    ) -> QueryResult:
        """`execute` without blocking the event loop. Cancelling the awaiting task does not stop a
        statement already sent; it ends within its limits."""
        async with self._gate():
            return await asyncio.to_thread(self.execute, sql, params, limits=limits, scope=scope)

    def close(self) -> None:
        """Give up this executor's share of the pool; statements in flight finish first."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        _POOLS.release(self._conninfo, self._max_workers)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def _run(
        self,
        conn: psycopg.Connection,
        query: str,
        args: tuple[int | float | str, ...],
        limits: ExecutionLimits,
        scope: ScopeContext | None,
    ) -> QueryResult:
        started = time.perf_counter()
        deadline = _Deadline(conn, kill_after(limits))
        try:
            with deadline:
                conn.execute(self._begin(limits, scope))
                cursor = psycopg.RawCursor(conn)
                # binary=True makes psycopg use the extended protocol even without parameters,
                # and the extended protocol runs one statement: `SELECT 1; DROP ...` fails whole.
                # DECLARE returns no rows, so the result format affects nothing.
                declare = f'DECLARE "{CURSOR}" NO SCROLL CURSOR FOR {query}'
                cursor.execute(declare.encode(), args, binary=True)
                columns, rows, truncated = _fetch(cursor, limits)
        except psycopg.Error as exc:
            raise _classify(exc, limits, timed_out=deadline.fired) from None
        finally:
            _end(conn, discard=deadline.fired)
        if deadline.fired:
            raise QueryTimeout(limits.timeout_s)
        return QueryResult(
            columns=columns,
            rows=tuple(rows),
            truncated=truncated,
            elapsed_s=time.perf_counter() - started,
        )

    def _begin(self, limits: ExecutionLimits, scope: ScopeContext | None) -> pg_sql.Composed:
        def local(name: str, value: pg_sql.Composable) -> pg_sql.Composed:
            return pg_sql.SQL("SET LOCAL {} = {}").format(pg_sql.SQL(name), value)

        statements = [
            pg_sql.SQL("BEGIN READ ONLY"),
            local("statement_timeout", pg_sql.Literal(max(1, round(limits.timeout_s * 1000)))),
            local("lock_timeout", pg_sql.Literal(LOCK_TIMEOUT)),
            local(
                "idle_in_transaction_session_timeout", pg_sql.Literal(IDLE_IN_TRANSACTION_TIMEOUT)
            ),
            local("work_mem", pg_sql.Literal(WORK_MEM)),
            local("search_path", pg_sql.Identifier(self._target.schema)),
            local("TimeZone", pg_sql.Literal("UTC")),
        ]
        if scope is not None:
            statements.append(local(TENANT_SETTING, pg_sql.Literal(str(int(scope.tenant_id)))))
            if scope.user_id is not None:
                statements.append(local(USER_SETTING, pg_sql.Literal(str(int(scope.user_id)))))
        return pg_sql.SQL("; ").join(statements)

    def _gate(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        with self._lock:
            gate = self._gates.get(loop)
            if gate is None:
                gate = self._gates[loop] = asyncio.Semaphore(self._max_workers)
            return gate


def _fetch(
    cursor: psycopg.RawCursor[TupleRow], limits: ExecutionLimits
) -> tuple[tuple[str, ...], list[Row], bool]:
    """Columns, rows up to `max_rows`, and whether more existed (as `sandbox._fetch`)."""
    # psycopg returns a generator: closing it early cancels the rest of the FETCH.
    stream = cast(
        Generator[TupleRow],
        cursor.stream(f'FETCH FORWARD {limits.max_rows + 1} FROM "{CURSOR}"'.encode()),
    )
    columns: tuple[str, ...] | None = None
    size = 0
    rows: list[Row] = []
    try:
        for record in stream:
            if columns is None:
                columns = _columns(cursor)
                size = sum(cell_bytes(name) for name in columns)
            if len(rows) == limits.max_rows:
                return columns, rows, True  # closing the stream cancels the rest
            row = tuple(_cell(value, limits) for value in record)
            size += sum(cell_bytes(cell) for cell in row)
            if size > limits.max_result_bytes:
                raise ResultTooLarge(f"result exceeds {limits.max_result_bytes} bytes")
            rows.append(row)
    finally:
        stream.close()
    if columns is None:  # no rows: FETCH 0 at the end returns nothing but the description
        cursor.execute(f'FETCH FORWARD 0 FROM "{CURSOR}"'.encode())
        columns = _columns(cursor)
    return columns, rows, False


def _columns(cursor: psycopg.RawCursor[TupleRow]) -> tuple[str, ...]:
    return tuple(column.name for column in cursor.description or ())


def _cell(value: object, limits: ExecutionLimits) -> Cell:
    try:
        cell = to_cell(value)
    except TypeError as exc:
        raise QueryFailed(str(exc)) from None
    if isinstance(cell, str | bytes) and len(cell) > limits.max_value_bytes:
        raise ResultTooLarge(f"a value exceeds {limits.max_value_bytes} bytes")
    return cell


def _end(conn: psycopg.Connection, *, discard: bool) -> None:
    """Roll back; close instead when the deadline cancelled a statement or rollback fails."""
    if discard or conn.closed:
        conn.close()
        return
    try:
        conn.execute("ROLLBACK")
    except psycopg.Error:
        conn.close()


def _classify(  # noqa: PLR0911 - one case per error class
    exc: psycopg.Error, limits: ExecutionLimits, *, timed_out: bool
) -> ExecutionError:
    """The executor error for a psycopg error; messages carry only PostgreSQL's primary text,
    never DETAIL, HINT or CONTEXT, which can quote row data."""
    if timed_out or isinstance(exc, pg_errors.QueryCanceled):
        return QueryTimeout(limits.timeout_s)
    primary = exc.diag.message_primary
    if primary is None:  # raised by the client: a lost connection, or a value it cannot load
        first = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        if isinstance(exc, psycopg.OperationalError | psycopg.InterfaceError):
            return ExecutionError(f"PostgreSQL connection failed: {first}")
        return QueryFailed(first)
    if isinstance(exc, pg_errors.InsufficientPrivilege):
        return _access_denied(primary)
    if isinstance(exc, pg_errors.ReadOnlySqlTransaction):
        return AccessDenied("WRITE", primary)
    if exc.sqlstate is not None and (exc.sqlstate.startswith("53") or exc.sqlstate == "54000"):
        return ResultTooLarge(primary)  # out of memory, temp_file_limit, program limit exceeded
    return QueryFailed(primary)


def _access_denied(primary: str) -> AccessDenied:
    """`permission denied for table users` -> AccessDenied("READ", "users"), the action names
    the SQLite authorizer uses (READ, FUNCTION); other objects keep their kind."""
    match = _DENIED.fullmatch(primary)
    if match is None:
        return AccessDenied("PRIVILEGE", primary)
    kind, target = match.groups()
    if kind in _READ_OBJECTS:
        return AccessDenied("READ", target)
    if kind in _CALL_OBJECTS:
        return AccessDenied("FUNCTION", target)
    return AccessDenied(kind.upper(), target)


class _Deadline:
    """Cancels the connection's running statement once `seconds` of wall time have passed."""

    def __init__(self, conn: psycopg.Connection, seconds: float) -> None:
        self._conn = conn
        self._lock = threading.Lock()
        self._done = False
        self.fired = False
        self._timer = threading.Timer(seconds, self._fire)
        self._timer.daemon = True

    def __enter__(self) -> Self:
        self._timer.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        with self._lock:
            self._done = True
        self._timer.cancel()

    def _fire(self) -> None:
        with self._lock:
            if self._done:
                return
            self.fired = True
            with contextlib.suppress(psycopg.Error):
                self._conn.cancel_safe(timeout=CANCEL_TIMEOUT_S)


class _Pools:
    """One psycopg pool per conninfo, shared by every executor using it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pools: dict[str, tuple[ConnectionPool, int]] = {}

    def acquire(self, conninfo: str, size: int) -> ConnectionPool:
        with self._lock:
            entry = self._pools.get(conninfo)
            if entry is None:
                pool: ConnectionPool = ConnectionPool(
                    conninfo,
                    min_size=0,
                    max_size=size,
                    kwargs={"autocommit": True, "prepare_threshold": None, "connect_timeout": 5},
                    reset=_reset,
                    open=False,
                    timeout=CONNECT_TIMEOUT_S,
                    name="t2sql-reader",
                    num_workers=1,
                )
                pool.open()
                self._pools[conninfo] = (pool, size)
                return pool
            pool, capacity = entry
            pool.resize(0, capacity + size)
            self._pools[conninfo] = (pool, capacity + size)
            return pool

    def release(self, conninfo: str, size: int) -> None:
        with self._lock:
            pool, capacity = self._pools[conninfo]
            if capacity <= size:
                del self._pools[conninfo]
                pool.close()
                return
            pool.resize(0, capacity - size)
            self._pools[conninfo] = (pool, capacity - size)


def _reset(conn: psycopg.Connection) -> None:
    """Run by the pool before a returned connection is handed out again."""
    conn.execute("DISCARD ALL")


_POOLS: Final = _Pools()
