"""Parsing shared by the validator and the scoping layer, in the request's SQL dialect.

Both layers parse with sqlglot's dialect for the engine and compare identifiers the way that
engine does. SQLite folds ASCII letters only: Python's `str.lower()` would also fold e.g. the
Kelvin sign to `k`, matching names that SQLite itself treats as different. PostgreSQL folds
unquoted identifiers to lower case and keeps quoted ones exactly; `parse_sql` applies that
folding to every identifier of a PostgreSQL tree, so the layers compare names as stored.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sqlglot import exp
from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import SqlglotError
from sqlglot.tokenizer_core import Token

from text2sql.config import Engine

_DIALECTS: Final = {engine: Dialect.get_or_raise(engine.value) for engine in Engine}
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

# https://www.postgresql.org/docs/18/sql-keywords-appendix.html, "reserved" and "reserved (can
# be function or type)" (read 2026-11-22).
_PG_RESERVED_TEXT = """
    ALL ANALYSE ANALYZE AND ANY ARRAY AS ASC ASYMMETRIC AUTHORIZATION BINARY BOTH CASE CAST
    CHECK COLLATE COLLATION COLUMN CONCURRENTLY CONSTRAINT CREATE CROSS CURRENT_CATALOG
    CURRENT_DATE CURRENT_ROLE CURRENT_SCHEMA CURRENT_TIME CURRENT_TIMESTAMP CURRENT_USER DEFAULT
    DEFERRABLE DESC DISTINCT DO ELSE END EXCEPT FALSE FETCH FOR FOREIGN FREEZE FROM FULL GRANT
    GROUP HAVING ILIKE IN INITIALLY INNER INTERSECT INTO IS ISNULL JOIN LATERAL LEADING LEFT LIKE
    LIMIT LOCALTIME LOCALTIMESTAMP NATURAL NOT NOTNULL NULL OFFSET ON ONLY OR ORDER OUTER
    OVERLAPS PLACING PRIMARY REFERENCES RETURNING RIGHT SELECT SESSION_USER SIMILAR SOME
    SYMMETRIC SYSTEM_USER TABLE TABLESAMPLE THEN TO TRAILING TRUE UNION UNIQUE USER USING
    VARIADIC VERBOSE WHEN WHERE WINDOW WITH
"""
PG_RESERVED_WORDS: Final = frozenset(_PG_RESERVED_TEXT.split())
"""PostgreSQL never reads these as unquoted identifiers. An unquoted identifier sqlglot built
from one means sqlglot misread the statement (`FROM (TABLE deals)` parses as a table named
TABLE with the alias `deals`), so both layers reject it."""


class SqlSyntaxError(Exception):
    """sqlglot could not tokenize or parse the text."""


@dataclass(frozen=True, slots=True)
class ParsedSql:
    tokens: tuple[Token, ...]
    statements: tuple[exp.Expr, ...]


def parse_sql(sql: str, dialect: Engine = Engine.SQLITE) -> ParsedSql:
    """Tokenize once and parse every statement; empty statements (`;;`) are dropped."""
    parser_dialect = _DIALECTS[dialect]
    try:
        tokens = parser_dialect.tokenize(sql)
        trees = parser_dialect.parser().parse(tokens, sql)
    except (SqlglotError, RecursionError) as exc:
        raise SqlSyntaxError(str(exc).split("\n", 1)[0]) from exc
    statements = tuple(t for t in trees if t is not None)
    if dialect is Engine.POSTGRES:
        for tree in statements:
            for identifier in tree.find_all(exp.Identifier):
                if not identifier.quoted:
                    identifier.set("this", fold(identifier.this))
    return ParsedSql(tuple(tokens), statements)


def fold(name: str) -> str:
    """SQLite identifier comparison key; also PostgreSQL's folding of unquoted identifiers."""
    return name.translate(_ASCII_LOWER)


def name_key(dialect: Engine) -> Callable[[str], str]:
    """How parsed names compare: ASCII case-insensitively on SQLite, exactly on PostgreSQL (whose
    trees `parse_sql` has already folded)."""
    return fold if dialect is Engine.SQLITE else _exact


def _exact(name: str) -> str:
    return name


def is_reserved_identifier(identifier: exp.Identifier) -> bool:
    """An unquoted identifier spelled like a PostgreSQL reserved word."""
    return not identifier.quoted and identifier.name.upper() in PG_RESERVED_WORDS


def present_args(node: exp.Expr) -> set[str]:
    """Names of the arguments `node` actually has (not None, not an empty list)."""
    return {key for key, value in node.args.items() if value is not None and value != []}
