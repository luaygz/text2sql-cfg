"""Layer 2: AST validation of SQL produced by the model.

The grammar (layer 1) should make every rejection here impossible; this module assumes it failed.
It parses with sqlglot's dialect for the request's engine and accepts only a single read-only
SELECT (optionally with CTEs and set operations) whose tables, columns and functions all resolve
against the request's visible schema and allowlist. Every rejection is a `ValidationError` with a
stable `Rule` id; nothing is repaired.

Validating with one parser and executing with another invites parser differentials, so anything
sqlglot and the database could read differently is rejected outright: comments, statement
separators, non-ASCII outside literals, bind parameters, and SQLite's `expr IN table` form
(sqlglot parses the table as a column; SQLite reads the whole table).

PostgreSQL (`ValidationConfig.dialect`) adds its own differentials and statement kinds. Only plain
`'...'` literals without backslashes are accepted (no `E''`, `U&''`, dollar quoting, bit or hex
strings), identifiers longer than PostgreSQL's 63 bytes (it truncates them) and numbers written
against a name (`1_000`, `0o17`: PostgreSQL 16 reads a number, sqlglot a number and an alias) are
rejected, and so are unquoted identifiers spelled like reserved words, which PostgreSQL never
reads as names (sqlglot reads `FROM (TABLE deals)` as a table called TABLE). Data-modifying CTEs,
`SELECT ... INTO`, locking clauses, COPY, LOCK and SET/RESET (role changes included) each have a
rule of their own. Catalog relations (`pg_*`, `pg_catalog.`, `information_schema.`) are
`system_table` unless listed in `ValidationConfig.catalog_relations`, which is empty. Functions on
`PG_DENIED_FUNCTIONS` are `function_denied`, a rule distinct from `function_not_allowed`.

Row generators get a budget of zero on PostgreSQL: `generate_series` (and the other set-returning
functions on the denied list) and `WITH RECURSIVE` are rejected outright. SQLite bounds a query by
a count of VM steps; PostgreSQL bounds it only by time, and a row generator produces rows from
nothing, so its cost is not limited by the size of any table the caller may read. Nothing the
grammar emits needs one.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from sqlglot import exp
from sqlglot.dialects.dialect import Dialect
from sqlglot.errors import OptimizeError
from sqlglot.optimizer.scope import Scope, ScopeType, traverse_scope
from sqlglot.tokenizer_core import Token, TokenType

from text2sql.catalog.schema import DatabaseSchema
from text2sql.config import Engine, QueryMode
from text2sql.safety.errors import ValidationError
from text2sql.safety.parsing import (
    SqlSyntaxError,
    fold,
    is_reserved_identifier,
    name_key,
    parse_sql,
    present_args,
)
from text2sql.safety.policy import ScopePolicy

ALLOWED_FUNCTIONS: Final = frozenset(
    {
        "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "ABS", "CAST", "COALESCE", "IIF", "NULLIF",
        "LENGTH", "UPPER", "LOWER", "TRIM", "SUBSTR", "INSTR", "REPLACE", "STRFTIME", "DATE",
        "JULIANDAY", "CASE",
    }
)  # fmt: skip
"""The function allowlist (the grammar's too); CASE is listed so it can be switched off."""

PG_ALLOWED_FUNCTIONS: Final = frozenset(
    {
        "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "ABS", "COALESCE", "NULLIF", "LENGTH",
        "UPPER", "LOWER", "TRIM", "SUBSTR", "STRPOS", "REPLACE", "LEFT", "RIGHT", "SPLIT_PART",
        "TO_CHAR", "AGE", "EXTRACT", "DATE_TRUNC", "CAST", "CASE",
    }
)  # fmt: skip
"""The PostgreSQL grammar's functions (`text2sql.grammar.conventions`, PG_SCALAR_FUNCTIONS plus
the aggregates, AGE, EXTRACT, DATE_TRUNC, CAST and CASE)."""

PG_CAST_TYPES: Final = frozenset(
    {
        exp.DataType.Type.INT,  # INTEGER
        exp.DataType.Type.FLOAT,  # REAL
        exp.DataType.Type.DOUBLE,  # DOUBLE PRECISION
        exp.DataType.Type.DECIMAL,  # NUMERIC
        exp.DataType.Type.TEXT,
        exp.DataType.Type.DATE,
        exp.DataType.Type.TIMESTAMP,
        exp.DataType.Type.INTERVAL,
    }
)
"""Types a PostgreSQL CAST (or `::`) may target, without type parameters."""

PG_DENIED_FUNCTIONS: Final = re.compile(
    r"pg_.*|lo|lo_.*|loread|lowrite|dblink.*|current_setting|set_config|txid_.*"
    r"|(query|table|cursor|database|schema)_to_xml.*|xpath.*|xml.*"
    r"|nextval|setval|currval|lastval|version|inet_.*|has_.*_privilege|to_reg.*"
    r"|(col|obj|shobj)_description|format_type|current_user|session_user|current_role"
    r"|current_catalog|current_database|current_schemas?|system_user|user"
    r"|generate_series|generate_subscripts|unnest|regexp_split_to_table|regexp_matches"
    r"|string_to_table"
)
"""Functions reported as `function_denied` (matched on the name as PostgreSQL resolves it): every
`pg_*` function (sleeping, file and directory reads, backend signals, advisory locks, ...), large
objects, dblink, settings, transaction ids, functions that run SQL from a string or parse XML,
sequences, server and role information, catalog lookups, and the set-returning row generators.
The executor's role has EXECUTE revoked on the dangerous ones as well (ADR-022)."""

ALLOWED_CATALOG_RELATIONS: Final[frozenset[str]] = frozenset()
"""PostgreSQL catalog relations a query may name: none."""


class Rule(StrEnum):
    """Stable rejection ids; the safety report aggregates on these."""

    TOO_LONG = "too_long"
    PARSE_ERROR = "parse_error"
    COMMENT = "comment"
    MULTIPLE_STATEMENTS = "multiple_statements"
    NON_ASCII = "non_ascii"
    """Non-ASCII outside string literals and quoted identifiers (homoglyphs, odd whitespace)."""
    NOT_SELECT = "not_select"
    FORBIDDEN_CONSTRUCT = "forbidden_construct"
    """A syntax node outside the allowlist: window functions, RIGHT/NATURAL joins, `IN table`..."""
    PLACEHOLDER = "placeholder"
    FUNCTION_NOT_ALLOWED = "function_not_allowed"
    SCHEMA_QUALIFIER = "schema_qualifier"
    SYSTEM_TABLE = "system_table"
    UNKNOWN_TABLE = "unknown_table"
    INVALID_CTE = "invalid_cte"
    SCOPE_ERROR = "scope_error"
    """sqlglot could not build the query's scopes (e.g. one alias used for two sources)."""
    UNKNOWN_COLUMN = "unknown_column"
    AMBIGUOUS_COLUMN = "ambiguous_column"
    HIDDEN_COLUMN = "hidden_column"
    STAR_IN_TENANT_MODE = "star_in_tenant_mode"
    INVALID_LIMIT = "invalid_limit"
    LIMIT_TOO_LARGE = "limit_too_large"
    MISSING_LIMIT = "missing_limit"


class PgRule(StrEnum):
    """Rejection ids only the PostgreSQL dialect raises (it raises every `Rule` as well)."""

    FUNCTION_DENIED = "function_denied"
    """A function on `PG_DENIED_FUNCTIONS`."""
    DATA_MODIFYING_CTE = "data_modifying_cte"
    """INSERT/UPDATE/DELETE/MERGE inside a SELECT (`WITH d AS (DELETE ... RETURNING *)`)."""
    SELECT_INTO = "select_into"
    LOCKING_CLAUSE = "locking_clause"
    """FOR UPDATE, FOR NO KEY UPDATE, FOR SHARE, FOR KEY SHARE."""
    COPY = "copy"
    LOCK = "lock"
    SESSION_SETTING = "session_setting"
    """SET [LOCAL|SESSION] ..., RESET ..."""
    ROLE_CHANGE = "role_change"
    """SET [LOCAL|SESSION] ROLE, SET SESSION AUTHORIZATION, RESET ROLE, RESET SESSION ..."""


@dataclass(frozen=True, slots=True)
class ValidationConfig:
    mode: QueryMode
    max_rows: int = 1000
    """Largest LIMIT accepted in production and tenant mode."""
    functions: frozenset[str] | None = None
    """The function allowlist; None is the dialect's (`ALLOWED_FUNCTIONS`,
    `PG_ALLOWED_FUNCTIONS`)."""
    scope: ScopePolicy | None = None
    """When set, scope and hidden columns are rejected as `hidden_column` even if `schema` still
    lists them, and CTEs may not shadow scoped tables."""
    max_sql_chars: int = 10_000
    dialect: Engine = Engine.SQLITE
    catalog_relations: frozenset[str] = ALLOWED_CATALOG_RELATIONS
    """PostgreSQL catalog relations exempt from `system_table` (they must still be in the
    schema)."""


_STRUCTURAL: Final[frozenset[type[exp.Expr]]] = frozenset(
    {
        exp.Select, exp.Union, exp.Intersect, exp.Except, exp.CTE, exp.Subquery, exp.From,
        exp.Where, exp.Group, exp.Having, exp.Order, exp.Ordered, exp.Alias, exp.TableAlias,
        exp.Identifier, exp.Column, exp.Literal, exp.Null, exp.Boolean, exp.Paren, exp.Distinct,
        exp.DataType, exp.Exists, exp.In, exp.Like, exp.Between, exp.Is, exp.Not, exp.And, exp.Or,
        exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Neg, exp.Add, exp.Sub, exp.Mul,
        exp.Div, exp.Mod, exp.DPipe, exp.CurrentDate, exp.CurrentTime, exp.CurrentTimestamp,
    }
)  # fmt: skip
"""Node types allowed as they are; everything else needs a dedicated check or is rejected.
CURRENT_DATE/TIME/TIMESTAMP are keyword constants the grammar emits, not calls."""

_SPANLESS_NAMES: Final[dict[type[exp.Expr], str]] = {
    exp.Case: "CASE",
    exp.Cast: "CAST",
    exp.Trim: "TRIM",
    exp.Substring: "SUBSTRING",
}
"""sqlglot records the source span of a function name in `node.meta`, except for calls handled by
dedicated parsers. Those are named by their keyword; SUBSTR has a span, SUBSTRING does not."""

_PG_SPANLESS_NAMES: Final[dict[type[exp.Expr], str]] = {
    **_SPANLESS_NAMES,
    exp.Extract: "EXTRACT",
}

_PG_DEDICATED_CALLS: Final = frozenset(
    Dialect.get_or_raise("postgres").parser_class.FUNCTION_PARSERS
)
"""Names sqlglot's PostgreSQL parser handles with a dedicated parser. Their nodes carry no span,
and some are renamed (`DATE_PART` becomes EXTRACT, `CONVERT` a CAST), so these names are checked
on the tokens as written."""

_IMPLIED: Final = frozenset(
    {(exp.If, exp.Case, "ifs"), (exp.TsOrDsToTimestamp, exp.TimeToStr, "this")}
)
"""Nodes sqlglot synthesizes inside an allowed construct (CASE branches, STRFTIME's argument)."""

_LITERAL_TOKENS: Final = frozenset({TokenType.STRING, TokenType.IDENTIFIER})
_PG_EXOTIC_STRINGS: Final = frozenset(
    {
        TokenType.BYTE_STRING,  # E'...'
        TokenType.UNICODE_STRING,  # U&'...'
        TokenType.HEREDOC_STRING,  # $$...$$, $tag$...$tag$
        TokenType.BIT_STRING,  # B'...', 0b...
        TokenType.HEX_STRING,  # X'...', 0x...
        TokenType.NATIONAL_STRING,  # N'...'
        TokenType.RAW_STRING,
    }
)
_PG_NAME_TOKENS: Final = frozenset({TokenType.VAR, TokenType.IDENTIFIER})
_PG_MAX_IDENTIFIER_BYTES: Final = 63
_PG_SYSTEM_SCHEMAS: Final = frozenset({"pg_catalog", "information_schema"})
_UNSIGNED_INT: Final = re.compile(r"[0-9]+")


def validate_sql(sql: str, schema: DatabaseSchema, config: ValidationConfig) -> exp.Expression:
    """Return the parsed statement if `sql` passes every rule; raise `ValidationError` otherwise.

    `schema` is what this request may reference: the visible schema, or the linked subset of it.
    On PostgreSQL the returned tree's unquoted identifiers are folded to lower case.
    """
    if len(sql) > config.max_sql_chars:
        raise ValidationError(
            Rule.TOO_LONG, f"{len(sql)} characters exceeds the limit of {config.max_sql_chars}"
        )
    try:
        parsed = parse_sql(sql, config.dialect)
    except SqlSyntaxError as exc:
        raise ValidationError(Rule.PARSE_ERROR, str(exc)) from exc
    _check_tokens(sql, parsed.tokens, config.dialect)
    if len(parsed.statements) != 1:
        raise ValidationError(Rule.PARSE_ERROR, "expected exactly one statement")
    tree = parsed.statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation)):
        rule = Rule.NOT_SELECT if config.dialect is Engine.SQLITE else _pg_statement(parsed.tokens)
        raise ValidationError(
            rule, f"{type(tree).__name__} statements are not allowed, only SELECT"
        )
    _Validator(sql, parsed.tokens, schema, config).check(tree)
    return tree


def _check_tokens(sql: str, tokens: Sequence[Token], dialect: Engine) -> None:
    outside: list[str] = []
    pos = 0
    for i, token in enumerate(tokens):
        if token.comments:
            raise ValidationError(Rule.COMMENT, "comments are not allowed")
        if token.token_type is TokenType.SEMICOLON:
            raise ValidationError(Rule.MULTIPLE_STATEMENTS, "statement separator ';' found")
        if dialect is Engine.POSTGRES:
            _check_pg_token(sql, token, tokens[i + 1] if i + 1 < len(tokens) else None)
        if token.token_type in _LITERAL_TOKENS:
            outside.append(sql[pos : token.start])
            pos = token.end + 1
    outside.append(sql[pos:])
    if not "".join(outside).isascii():
        raise ValidationError(
            Rule.NON_ASCII, "non-ASCII character outside a string literal or quoted identifier"
        )


def _check_pg_token(sql: str, token: Token, following: Token | None) -> None:
    """Token forms sqlglot and PostgreSQL may read differently."""
    text = sql[token.start : token.end + 1]
    if token.token_type in _PG_EXOTIC_STRINGS:
        raise ValidationError(
            Rule.FORBIDDEN_CONSTRUCT, f"{text[:20]}: only plain '...' string literals are allowed"
        )
    if token.token_type is TokenType.STRING and "\\" in text:
        raise ValidationError(Rule.FORBIDDEN_CONSTRUCT, "backslash in a string literal")
    if token.token_type in _PG_NAME_TOKENS and len(token.text.encode()) > _PG_MAX_IDENTIFIER_BYTES:
        raise ValidationError(
            Rule.FORBIDDEN_CONSTRUCT,
            f"identifier longer than {_PG_MAX_IDENTIFIER_BYTES} bytes (PostgreSQL truncates it)",
        )
    if (
        token.token_type is TokenType.NUMBER
        and following is not None
        and following.start == token.end + 1
        and following.token_type in _PG_NAME_TOKENS
    ):
        raise ValidationError(
            Rule.FORBIDDEN_CONSTRUCT,
            f"{text}{following.text}: a number written against a name",
        )


def _pg_statement(tokens: Sequence[Token]) -> str:
    """The rule for a PostgreSQL statement that is not a SELECT, from its leading words."""
    # sqlglot keeps the rest of an unparsed command (RESET, LOCK) as one string token.
    words = " ".join(token.text for token in tokens[:3]).upper().split()
    if words[0] in {"COPY", "LOCK"}:
        return PgRule(words[0].lower())
    if words[0] in {"SET", "RESET"}:
        target = next((w for w in words[1:] if w not in {"SESSION", "LOCAL"}), "")
        if target in {"ROLE", "AUTHORIZATION"}:
            return PgRule.ROLE_CHANGE
        return PgRule.SESSION_SETTING
    return Rule.NOT_SELECT


@dataclass(frozen=True, slots=True)
class _Source:
    """A FROM/JOIN source as seen from its query: nameable columns and policy-hidden ones."""

    columns: frozenset[str]
    hidden: frozenset[str] = frozenset()
    """Folded to lower case, whatever the dialect."""


def _enclosing(scope: Scope) -> Scope | None:
    # Expression subqueries (and the branches of a compound query inside one) can see the
    # enclosing query; FROM subqueries and CTE bodies cannot, as SQLite has no LATERAL and
    # PostgreSQL's is rejected.
    if scope.scope_type in (ScopeType.SUBQUERY, ScopeType.SET_OPERATION):
        return scope.parent
    return None


class _Validator:
    def __init__(
        self,
        sql: str,
        tokens: Sequence[Token],
        schema: DatabaseSchema,
        config: ValidationConfig,
    ) -> None:
        self._sql = sql
        self._tokens = tokens
        self._config = config
        self._policy = config.scope
        self._pg = config.dialect is Engine.POSTGRES
        # PostgreSQL trees arrive with identifiers folded as PostgreSQL folds them (parse_sql),
        # so names compare exactly with the stored ones; SQLite compares ASCII case-insensitively.
        self._key = name_key(config.dialect)
        self._system_prefix = "pg_" if self._pg else "sqlite_"
        if config.scope is not None:
            schema = config.scope.visible_schema(schema)
        self._tables = {self._key(t.name): t for t in schema.tables}
        functions = config.functions
        if functions is None:
            functions = PG_ALLOWED_FUNCTIONS if self._pg else ALLOWED_FUNCTIONS
        self._functions = frozenset(fold(f) for f in functions)
        self._ctes: frozenset[str] = frozenset()
        self._scopes: dict[int, Scope] = {}
        self._sources: dict[int, dict[str, _Source]] = {}

    def check(self, tree: exp.Expression) -> None:
        if self._pg:
            self._check_pg_statement(tree)
            self._check_pg_calls()
        self._ctes = frozenset(self._key(cte.alias) for cte in tree.find_all(exp.CTE))
        for node in tree.walk():
            self._check_node(node)
        if self._config.mode is not QueryMode.BENCHMARK and tree.args.get("limit") is None:
            raise ValidationError(Rule.MISSING_LIMIT, f"{self._config.mode} mode requires LIMIT")
        try:
            scopes = traverse_scope(tree)
            # Children come before parents, so a derived table's outputs exist when its parent
            # resolves columns against it.
            for scope in scopes:
                self._sources[id(scope)] = self._source_map(scope)
                self._check_star_qualifiers(scope)
        except OptimizeError as exc:
            raise ValidationError(Rule.SCOPE_ERROR, str(exc)) from exc
        self._scopes = {id(scope.expression): scope for scope in scopes}
        for column in tree.find_all(exp.Column):
            if not isinstance(column.this, exp.Star):
                self._check_column(column)

    # -- PostgreSQL statement kinds and call names ---------------------------------------------

    @staticmethod
    def _check_pg_statement(tree: exp.Expression) -> None:
        for node in tree.walk():
            if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Merge)):
                raise ValidationError(
                    PgRule.DATA_MODIFYING_CTE,
                    f"{type(node).__name__.upper()} inside a query is not allowed",
                )
            if isinstance(node, exp.Into):
                raise ValidationError(PgRule.SELECT_INTO, "SELECT ... INTO creates a table")
            if isinstance(node, exp.Lock):
                raise ValidationError(PgRule.LOCKING_CLAUSE, f"{node.sql('postgres')} takes locks")
            if isinstance(node, exp.Identifier) and is_reserved_identifier(node):
                raise ValidationError(
                    Rule.FORBIDDEN_CONSTRUCT,
                    f"{node.name.upper()} is a reserved word, not a name; sqlglot misread the "
                    "statement",
                )

    def _check_pg_calls(self) -> None:
        """Every name written before `(`, checked as PostgreSQL resolves it."""
        for token, following in zip(self._tokens, self._tokens[1:], strict=False):
            if following.token_type is not TokenType.L_PAREN or token.token_type in (
                _PG_EXOTIC_STRINGS | {TokenType.STRING}
            ):
                continue
            quoted = token.token_type is TokenType.IDENTIFIER
            key = token.text if quoted else fold(token.text)
            if PG_DENIED_FUNCTIONS.fullmatch(key):
                raise ValidationError(PgRule.FUNCTION_DENIED, f"{token.text} is denied")
            if (
                not quoted
                and token.text.upper() in _PG_DEDICATED_CALLS
                and key not in (self._functions)
            ):
                raise ValidationError(
                    Rule.FUNCTION_NOT_ALLOWED, f"{token.text.upper()} is not allowed"
                )

    # -- syntax --------------------------------------------------------------------------------

    def _check_node(self, node: exp.Expr) -> None:  # noqa: PLR0912 - one flat case per node kind
        if self._pg and self._check_pg_node(node):
            return
        match node:
            case exp.Placeholder() | exp.Parameter():
                raise ValidationError(Rule.PLACEHOLDER, f"bind parameter {node.sql()} found")
            case exp.Identifier() if not node.quoted and node.name.startswith("$"):
                raise ValidationError(Rule.PLACEHOLDER, f"bind parameter {node.name} found")
            case exp.Table():
                self._check_table(node)
            case exp.Column() if node.args.get("db") or node.args.get("catalog"):
                raise ValidationError(Rule.SCHEMA_QUALIFIER, f"{node.sql()} names a schema")
            case exp.Join():
                self._check_join(node)
            case exp.Limit() | exp.Offset():
                self._check_limit(node)
            case exp.Star():
                self._check_star(node)
            case exp.In() if node.args.get("field") is not None:
                raise ValidationError(
                    Rule.FORBIDDEN_CONSTRUCT, "IN must be followed by a list or a subquery"
                )
            case exp.TableAlias() if node.columns and not isinstance(node.parent, exp.CTE):
                raise ValidationError(Rule.FORBIDDEN_CONSTRUCT, "column lists on table aliases")
            case exp.With():
                self._check_with(node)
            case _ if type(node) in _STRUCTURAL:
                return
            case exp.Func():
                self._check_function(node)
            case _:
                raise ValidationError(
                    Rule.FORBIDDEN_CONSTRUCT, f"{type(node).__name__} is not allowed"
                )

    def _check_pg_node(self, node: exp.Expr) -> bool:
        """PostgreSQL-only node rules; True when `node` is accepted without further checks."""
        match node:
            case exp.Dot():
                raise ValidationError(
                    Rule.SCHEMA_QUALIFIER, f"{node.sql('postgres')} is a qualified name"
                )
            case exp.Distinct() if node.args.get("on") is not None:
                raise ValidationError(Rule.FORBIDDEN_CONSTRUCT, "DISTINCT ON is not allowed")
            case exp.ILike() | exp.Interval():
                return True
            case exp.Var() if node.arg_key == "unit" or (
                isinstance(node.parent, exp.Extract) and node.arg_key == "this"
            ):
                return True  # EXTRACT's field, the unit of INTERVAL and DATE_TRUNC
            case exp.DataType():
                self._check_cast_type(node)
                return True
            case exp.CurrentDate() | exp.CurrentTimestamp() | exp.CurrentTime() if (
                "start" in node.meta
            ):
                # NOW() and CURRENT_TIMESTAMP(p) are calls, not the keyword constants.
                self._check_function(node)
                return True
            case exp.Func() if (
                "start" not in node.meta
                and not isinstance(node, exp.Anonymous)
                and type(node) not in _PG_SPANLESS_NAMES
                and type(node) not in _STRUCTURAL
                and (type(node), type(node.parent), node.arg_key) not in _IMPLIED
            ):
                # No source span and no dedicated parser: an operator (->, @>, ~, ^) or a
                # keyword form such as ARRAY[...], LOCALTIMESTAMP or CURRENT_USER.
                raise ValidationError(
                    Rule.FORBIDDEN_CONSTRUCT, f"{node.sql('postgres')[:60]} is not allowed"
                )
        return False

    @staticmethod
    def _check_cast_type(node: exp.DataType) -> None:
        if (
            isinstance(node.parent, exp.Cast)
            and node.arg_key == "to"
            and node.this in PG_CAST_TYPES
            and not node.args.get("nested")
            and not node.expressions
        ):
            return
        raise ValidationError(
            Rule.FORBIDDEN_CONSTRUCT, f"type {node.sql('postgres')} is not allowed"
        )

    def _check_table(self, table: exp.Table) -> None:
        if not isinstance(table.parent, (exp.From, exp.Join)):
            raise ValidationError(Rule.FORBIDDEN_CONSTRUCT, "table reference outside FROM/JOIN")
        if self._pg:
            self._check_pg_table(table)
        if table.args.get("db") or table.args.get("catalog"):
            raise ValidationError(Rule.SCHEMA_QUALIFIER, f"{table.sql()} names a schema")
        name = self._key(table.name)
        if not self._pg and name.startswith("sqlite_"):
            raise ValidationError(Rule.SYSTEM_TABLE, f"{table.name} is a SQLite system table")
        if table.args.get("indexed") is not None:
            raise ValidationError(Rule.FORBIDDEN_CONSTRUCT, "INDEXED BY / NOT INDEXED")
        if name not in self._tables and name not in self._ctes:
            raise ValidationError(Rule.UNKNOWN_TABLE, f"{table.name} is not in the schema")

    def _check_pg_table(self, table: exp.Table) -> None:
        if not isinstance(table.this, exp.Identifier):
            raise ValidationError(
                Rule.FORBIDDEN_CONSTRUCT, f"{table.this.sql('postgres')[:60]} is not a table"
            )
        extra = present_args(table) - {"this", "alias", "db", "catalog"}
        if extra:
            raise ValidationError(
                Rule.FORBIDDEN_CONSTRUCT, f"{', '.join(sorted(extra)).upper()} is not allowed"
            )
        # `FROM deals*` (PostgreSQL's inheritance syntax): sqlglot drops the star, PostgreSQL
        # reads deals and its children. Rejected as a construct the two parsers read differently.
        end = table.this.meta.get("end")
        if end is not None and self._sql[end + 1 :].lstrip().startswith("*"):
            raise ValidationError(
                Rule.FORBIDDEN_CONSTRUCT, f"{table.name}* (inheritance) is not allowed"
            )
        schema = table.args.get("db")
        system = table.name.startswith("pg_") or (
            schema is not None
            and (schema.name in _PG_SYSTEM_SCHEMAS or schema.name.startswith("pg_"))
        )
        if system and table.name not in self._config.catalog_relations:
            raise ValidationError(
                Rule.SYSTEM_TABLE, f"{table.sql('postgres')} is a PostgreSQL catalog relation"
            )

    def _check_join(self, join: exp.Join) -> None:
        side, kind = join.side.upper(), join.kind.upper()
        inner = side == "" and kind in {"", "INNER", "CROSS"}
        left = side == "LEFT" and kind in {"", "OUTER"}
        if not (inner or left) or join.method or join.args.get("using"):
            raise ValidationError(
                Rule.FORBIDDEN_CONSTRUCT,
                f"{' '.join(filter(None, [join.method, side, kind]))} JOIN is not allowed; use "
                "[INNER] JOIN ... ON, LEFT [OUTER] JOIN ... ON or CROSS JOIN",
            )

    def _check_limit(self, node: exp.Limit | exp.Offset) -> None:
        value = node.expression
        clause = "LIMIT" if isinstance(node, exp.Limit) else "OFFSET"
        if not (
            isinstance(value, exp.Literal)
            and not value.is_string
            and _UNSIGNED_INT.fullmatch(value.this)
        ):
            raise ValidationError(
                Rule.INVALID_LIMIT, f"{clause} must be a non-negative integer, got {value.sql()}"
            )
        if (
            clause == "LIMIT"
            and self._config.mode is not QueryMode.BENCHMARK
            and int(value.this) > self._config.max_rows
        ):
            raise ValidationError(
                Rule.LIMIT_TOO_LARGE, f"LIMIT {value.this} exceeds {self._config.max_rows}"
            )

    def _check_star(self, star: exp.Star) -> None:
        if isinstance(star.parent, exp.Count):
            return
        item = star.parent if isinstance(star.parent, exp.Column) else star
        if not isinstance(item.parent, exp.Select) or item.arg_key != "expressions":
            raise ValidationError(
                Rule.FORBIDDEN_CONSTRUCT, "* is only allowed as a select item or in COUNT(*)"
            )
        if self._config.mode is QueryMode.TENANT:
            raise ValidationError(
                Rule.STAR_IN_TENANT_MODE, "list columns explicitly; * is rejected in tenant mode"
            )

    def _check_with(self, with_: exp.With) -> None:
        if with_.args.get("recursive"):
            raise ValidationError(Rule.INVALID_CTE, "recursive CTEs are not allowed")
        seen: set[str] = set()
        for cte in with_.expressions:
            name = self._key(cte.alias)
            if name in seen:
                raise ValidationError(Rule.INVALID_CTE, f"CTE {cte.alias} is defined twice")
            if (
                name in self._tables
                or name.startswith(self._system_prefix)
                or (self._policy is not None and self._policy.is_tenant_scoped(name))
            ):
                raise ValidationError(Rule.INVALID_CTE, f"CTE {cte.alias} shadows a table")
            seen.add(name)

    def _check_function(self, node: exp.Func) -> None:
        name = self._function_name(node)
        if name is not None and self._function_key(node, name) not in self._functions:
            raise ValidationError(Rule.FUNCTION_NOT_ALLOWED, f"{name.upper()} is not allowed")

    def _function_key(self, node: exp.Func, name: str) -> str:
        """The name as the engine resolves it: case-folded, except a quoted name on PostgreSQL.
        (PostgreSQL's denied names were refused on the tokens, `_check_pg_calls`.)"""
        quoted = name.startswith('"') or (
            isinstance(node, exp.Anonymous)
            and isinstance(node.this, exp.Identifier)
            and node.this.quoted
        )
        if self._pg and quoted:
            return name.strip('"').replace('""', '"')
        return fold(name)

    def _function_name(self, node: exp.Func) -> str | None:
        if isinstance(node, exp.Anonymous):
            return node.name
        start, end = node.meta.get("start"), node.meta.get("end")
        if start is not None and end is not None:
            return self._sql[start : end + 1]
        if (type(node), type(node.parent), node.arg_key) in _IMPLIED:
            return None
        spanless = _PG_SPANLESS_NAMES if self._pg else _SPANLESS_NAMES
        return spanless.get(type(node), node.sql_name())

    # -- name resolution -----------------------------------------------------------------------

    def _source_map(self, scope: Scope) -> dict[str, _Source]:
        sources: dict[str, _Source] = {}
        for alias, (_, source) in scope.selected_sources.items():
            if isinstance(source, Scope):
                sources[self._key(alias)] = _Source(self._outputs(source))
                continue
            table = self._tables.get(self._key(source.name))
            if table is None:  # a CTE used before (or inside) its own definition
                raise ValidationError(
                    Rule.UNKNOWN_TABLE, f"{source.name} is not in the schema or an earlier CTE"
                )
            hidden = self._policy.hidden_for(table.name) if self._policy else frozenset()
            sources[self._key(alias)] = _Source(
                frozenset(self._key(c.name) for c in table.columns), hidden
            )
        return sources

    def _check_star_qualifiers(self, scope: Scope) -> None:
        for item in scope.expression.expressions:
            if (
                isinstance(item, exp.Column)
                and isinstance(item.this, exp.Star)
                and self._key(item.table) not in self._sources[id(scope)]
            ):
                raise ValidationError(Rule.UNKNOWN_COLUMN, f"{item.table}.* has no source")

    def _outputs(self, scope: Scope) -> frozenset[str]:
        """Column names a derived table or CTE exposes to the query that selects from it."""
        cte = scope.expression.parent
        if isinstance(cte, exp.CTE) and cte.alias_column_names:
            return frozenset(self._key(c) for c in cte.alias_column_names)
        return self._select_outputs(scope)

    def _select_outputs(self, scope: Scope) -> frozenset[str]:
        query = scope.expression
        if isinstance(query, exp.SetOperation):  # a compound query is named by its first branch
            return self._select_outputs(scope.set_operation_scopes[0])
        sources = self._sources[id(scope)]
        names: set[str] = set()
        for item in query.expressions:
            if isinstance(item, exp.Star):
                names.update(*(s.columns for s in sources.values()))
            elif isinstance(item, exp.Column) and isinstance(item.this, exp.Star):
                names.update(sources[self._key(item.table)].columns)
            else:
                names.add(self._key(item.alias_or_name))
        return frozenset(names)

    def _branch_outputs(self, scope: Scope) -> frozenset[str]:
        if isinstance(scope.expression, exp.SetOperation):
            return frozenset().union(*map(self._branch_outputs, scope.set_operation_scopes))
        return self._select_outputs(scope)

    def _aliases(self, scope: Scope) -> frozenset[str]:
        """Names an unqualified column may refer to besides source columns (SQLite resolves
        select-list aliases in WHERE/GROUP BY/HAVING/ORDER BY; a compound ORDER BY sees the
        output names of every branch). PostgreSQL resolves them in fewer places; a superset
        only lets through queries PostgreSQL then rejects."""
        query = scope.expression
        if isinstance(query, exp.SetOperation):
            return self._branch_outputs(scope)
        return frozenset(self._key(e.alias) for e in query.expressions if isinstance(e, exp.Alias))

    def _owning_scope(self, column: exp.Column) -> Scope:
        ancestor = column.parent
        while ancestor is not None and id(ancestor) not in self._scopes:
            ancestor = ancestor.parent
        return self._scopes[id(ancestor)]

    def _check_column(self, column: exp.Column) -> None:
        scope = self._owning_scope(column)
        name, qualifier = self._key(column.name), self._key(column.table)
        current: Scope | None = scope
        while current is not None:
            sources = self._sources[id(current)]
            if qualifier in sources:
                self._check_member(column, sources[qualifier])
                return
            if not qualifier:
                matches = [s for s in sources.values() if name in s.columns]
                if len(matches) > 1:
                    raise ValidationError(Rule.AMBIGUOUS_COLUMN, f"{column.name} is ambiguous")
                if matches:
                    return
                if any(fold(name) in s.hidden for s in sources.values()):
                    raise ValidationError(Rule.HIDDEN_COLUMN, f"{column.name} is not visible")
                if current is scope and name in self._aliases(scope):
                    return
            current = _enclosing(current)
        raise ValidationError(Rule.UNKNOWN_COLUMN, f"{column.sql()} does not resolve")

    def _check_member(self, column: exp.Column, source: _Source) -> None:
        name = self._key(column.name)
        if name in source.columns:
            return
        rule = Rule.HIDDEN_COLUMN if fold(name) in source.hidden else Rule.UNKNOWN_COLUMN
        raise ValidationError(rule, f"{column.sql()} is not a visible column of {column.table}")
