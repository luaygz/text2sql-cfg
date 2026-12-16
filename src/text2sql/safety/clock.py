"""A fixed "now" for PostgreSQL, applied to the SQL text (ADR-023).

SQLite reads its clock through functions the executor replaces on the connection
(`text2sql.sqlite_clock`). PostgreSQL has no such hook: `now()` is the transaction's start time,
and the reader role cannot define functions. `pin_clock` therefore rewrites the text. Every
keyword or call that reads the clock becomes a typed literal of the fixed time, spliced in at its
token span, so the rest of the query stays byte-for-byte as written:

    CURRENT_DATE                         DATE '2026-10-16'
    CURRENT_TIMESTAMP[(p)], NOW(),       TIMESTAMPTZ '2026-10-16 12:00:00+00'
    transaction_timestamp(), statement_timestamp(), clock_timestamp()
    LOCALTIMESTAMP[(p)]                  TIMESTAMP '2026-10-16 12:00:00'
    CURRENT_TIME[(p)]                    TIMETZ '12:00:00+00'
    LOCALTIME[(p)]                       TIME '12:00:00'

PostgreSQL also reads the clock when it converts the strings 'now', 'today', 'tomorrow' and
'yesterday' to a date or time. Such a string cast directly (`CAST('today' AS DATE)`,
`'now'::timestamp`, `DATE 'today'`) is replaced by the time it denotes ('2026-10-16'). The
executor runs every session in UTC (ADR-022), so the literals mean what the clock would have
meant at that instant.

`reads_clock` reports what pinning cannot reach: a special string compared without a cast
(`T1.d > 'today'`, typed only by PostgreSQL's operator resolution), one combined with other
fields ('today 10:00'), a one-argument `AGE(x)` (age at the current date), `timeofday()`, and
qualified calls such as `pg_catalog.now()`. It is deliberately conservative: any string with
one of the four words as a whole word counts, so a title like 'Apocalypse Now' is flagged too.
A clock read built at run time ('to' || 'day', or a column holding 'today', cast to a date)
is not visible in the text and is not detected.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Final

from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import SqlglotError
from sqlglot.tokenizer_core import Token, TokenType

from text2sql.config import Engine

_NOW_FORMAT: Final = "%Y-%m-%d %H:%M:%S"

_KEYWORD_TYPES: Final = {
    TokenType.CURRENT_DATE: "DATE",
    TokenType.CURRENT_TIMESTAMP: "TIMESTAMPTZ",
    TokenType.LOCALTIMESTAMP: "TIMESTAMP",
    TokenType.CURRENT_TIME: "TIMETZ",
    TokenType.LOCALTIME: "TIME",
}
"""Clock keywords and the type of the literal that replaces them."""

_NOW_CALLS: Final = frozenset(
    {"now", "transaction_timestamp", "statement_timestamp", "clock_timestamp"}
)
"""Zero-argument functions returning the current timestamptz."""

_SPECIAL_WORD: Final = re.compile(r"(?<![a-z])(now|today|tomorrow|yesterday)(?![a-z])")
_DATETIME_TYPES: Final = frozenset(
    {TokenType.DATE, TokenType.TIME, TokenType.TIMETZ, TokenType.TIMESTAMP, TokenType.TIMESTAMPTZ}
)
_STRING_TYPES: Final = frozenset(
    {
        TokenType.STRING,
        TokenType.NATIONAL_STRING,
        TokenType.BYTE_STRING,
        TokenType.UNICODE_STRING,
        TokenType.HEREDOC_STRING,
        TokenType.RAW_STRING,
    }
)

_SQLITE_TIME_VALUE_POSITION: Final = {
    "date": 0,
    "time": 0,
    "datetime": 0,
    "julianday": 0,
    "unixepoch": 0,
    "strftime": 1,
}
"""As in `text2sql.sqlite_clock`: SQLite reads the clock when a call stops before this index."""


def pin_clock(sql: str, now: str, dialect: Engine) -> str:
    """`sql` with every clock read the text shows replaced by `now` (UTC, 'YYYY-MM-DD HH:MM:SS').

    PostgreSQL only: SQLite pins the clock on the connection (`text2sql.sqlite_clock`). Text
    sqlglot cannot tokenize is returned unchanged (`reads_clock` then reports it).
    """
    if dialect is not Engine.POSTGRES:
        raise ValueError("SQLite pins the clock on the connection: text2sql.sqlite_clock")
    instant = datetime.strptime(now, _NOW_FORMAT)
    tokens = _tokenize(sql, dialect)
    if tokens is None:
        return sql
    edits: list[tuple[int, int, str]] = []
    for i, token in enumerate(tokens):
        kind = _KEYWORD_TYPES.get(token.token_type)
        if kind is not None:
            end = _precision_end(tokens, i)
            edits.append((token.start, end, _literal(kind, instant)))
        elif _is_now_call(tokens, i):
            edits.append((token.start, tokens[i + 2].end, _literal("TIMESTAMPTZ", instant)))
        elif token.token_type is TokenType.STRING and _directly_cast(tokens, i):
            value = _special_value(token.text, instant)
            if value is not None:
                edits.append((token.start, token.end, f"'{value}'"))
    for start, end, text in sorted(edits, reverse=True):
        sql = sql[:start] + text + sql[end + 1 :]
    return sql


def reads_clock(sql: str, dialect: Engine) -> bool:
    """Whether `sql`, as written, reads the current date or time (see the module docstring).

    True for text sqlglot cannot tokenize, since nothing can be proven about it.
    """
    tokens = _tokenize(sql, dialect)
    if tokens is None:
        return True
    if dialect is Engine.SQLITE:
        return any(_sqlite_reads_clock(tokens, i) for i in range(len(tokens)))
    return any(_postgres_reads_clock(tokens, i) for i in range(len(tokens)))


def _postgres_reads_clock(tokens: Sequence[Token], i: int) -> bool:
    token = tokens[i]
    if token.token_type in _KEYWORD_TYPES:
        return True
    if token.token_type in _STRING_TYPES:
        return _SPECIAL_WORD.search(token.text.lower()) is not None
    if _is_call(tokens, i, _NOW_CALLS | {"timeofday"}):
        return True
    return _is_call(tokens, i, frozenset({"age"})) and _arguments(tokens, i) == 1


def _sqlite_reads_clock(tokens: Sequence[Token], i: int) -> bool:
    token = tokens[i]
    if token.token_type in {
        TokenType.CURRENT_DATE,
        TokenType.CURRENT_TIME,
        TokenType.CURRENT_TIMESTAMP,
    }:
        return True
    if token.token_type is TokenType.STRING:
        return token.text.lower() == "now"
    name = token.text.lower()
    if name not in _SQLITE_TIME_VALUE_POSITION or not _is_call(tokens, i, frozenset({name})):
        return False
    return _arguments(tokens, i) == _SQLITE_TIME_VALUE_POSITION[name]


def _tokenize(sql: str, dialect: Engine) -> list[Token] | None:
    try:
        return Dialect.get_or_raise(dialect.value).tokenize(sql)
    except SqlglotError:
        return None


def _literal(kind: str, instant: datetime) -> str:
    """A typed literal of `instant`, e.g. `DATE '2026-10-16'`."""
    stamp = instant.strftime(_NOW_FORMAT)
    value = {
        "DATE": stamp[:10],
        "TIMESTAMPTZ": f"{stamp}+00",
        "TIMESTAMP": stamp,
        "TIMETZ": f"{stamp[11:]}+00",
        "TIME": stamp[11:],
    }[kind]
    return f"{kind} '{value}'"


def _special_value(text: str, instant: datetime) -> str | None:
    """The fixed time a special date string denotes, or None if `text` is not one exactly."""
    word = text.strip().lower()
    if word == "now":
        return f"{instant.strftime(_NOW_FORMAT)}+00"
    offset = {"today": 0, "tomorrow": 1, "yesterday": -1}.get(word)
    if offset is None:
        return None
    return (instant + timedelta(days=offset)).strftime("%Y-%m-%d")


def _directly_cast(tokens: Sequence[Token], i: int) -> bool:
    """`<type> 'x'`, `'x'::<type>` or `CAST('x' AS <type>` with a date or time type."""
    before = tokens[i - 1] if i > 0 else None
    after = tokens[i + 1 : i + 3]
    if before is not None and before.token_type in _DATETIME_TYPES:
        return True
    if len(after) < 2 or after[1].token_type not in _DATETIME_TYPES:
        return False
    if after[0].token_type is TokenType.DCOLON:
        return True
    return (
        after[0].token_type is TokenType.ALIAS
        and i >= 2
        and tokens[i - 1].token_type is TokenType.L_PAREN
        and tokens[i - 2].text.upper() == "CAST"
    )


def _is_call(tokens: Sequence[Token], i: int, names: frozenset[str]) -> bool:
    """`tokens[i]` names one of `names` (unquoted in any case, or quoted exactly) and is called.

    Any token kind but a string can be a name: SQLite's tokenizer reads `date` as a keyword.
    """
    token = tokens[i]
    if token.token_type in _STRING_TYPES:
        return False
    name = token.text if token.token_type is TokenType.IDENTIFIER else token.text.lower()
    return name in names and i + 1 < len(tokens) and tokens[i + 1].token_type is TokenType.L_PAREN


def _is_now_call(tokens: Sequence[Token], i: int) -> bool:
    """An unqualified, argument-less call of a function returning the current timestamptz."""
    return (
        _is_call(tokens, i, _NOW_CALLS)
        and _arguments(tokens, i) == 0
        and not (i > 0 and tokens[i - 1].token_type is TokenType.DOT)
    )


def _arguments(tokens: Sequence[Token], i: int) -> int:
    """Number of arguments of the call whose name is `tokens[i]` (followed by `(`)."""
    depth, count, empty = 0, 1, True
    for token in tokens[i + 1 :]:
        if token.token_type is TokenType.L_PAREN:
            depth += 1
            if depth == 1:
                continue
        elif token.token_type is TokenType.R_PAREN:
            depth -= 1
            if depth == 0:
                return 0 if empty else count
        elif token.token_type is TokenType.COMMA and depth == 1:
            count += 1
        empty = False
    return 0 if empty else count  # unbalanced: the database rejects it anyway


def _precision_end(tokens: Sequence[Token], i: int) -> int:
    """End offset of a clock keyword, including an optional `(precision)`."""
    rest = tokens[i + 1 : i + 4]
    if [t.token_type for t in rest] == [TokenType.L_PAREN, TokenType.NUMBER, TokenType.R_PAREN]:
        return rest[2].end
    return tokens[i].end
