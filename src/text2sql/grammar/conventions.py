"""Names and spellings shared by the grammar builder and the gold-SQL normalizer.

The grammar accepts one canonical spelling of every query: upper-case keywords, single spaces,
identifiers quoted only when the dialect needs it, table aliases `T1`..`T9`, CTE names
`cte1`..`cte5` and computed-column aliases `c1`..`c9`. `normalize_sql` rewrites human-written
SQL into the same spelling, so both modules read these constants from here. `vocabulary(dialect)`
gives the function, type and constant words of one dialect.

PostgreSQL allowlist (ADR-022). The PG grammar admits only these calls: the aggregates, the
scalar functions in `PG_SCALAR_FUNCTIONS`, `AGE(x, y)` with exactly two arguments,
`EXTRACT(field FROM x)` over `PG_EXTRACT_FIELDS`, `DATE_TRUNC('unit', x)` over `PG_TRUNC_UNITS`,
`CAST(x AS t)` over `PG_CAST_TYPES` and `CASE`; constants are `PG_CONSTANTS` and
`INTERVAL 'n unit'` literals over `PG_INTERVAL_UNITS`. Everything else is left out, in particular:

- files and the server's filesystem: `pg_read_file`, `pg_read_binary_file`, `pg_ls_*`,
  `pg_stat_file`, `lo_import`/`lo_export`, `COPY`;
- network and other databases: `dblink*`, `inet_*`;
- sleeping and runaway work: `pg_sleep*`, `generate_series`, `repeat`, `lpad`/`rpad`,
  recursive CTEs (`WITH RECURSIVE` is not in the grammar);
- configuration and session state: `set_config`, `current_setting`, `pg_reload_conf`;
- locks: `pg_advisory_*`, `pg_try_advisory_*`, `FOR UPDATE`/`FOR SHARE` (no `FOR` keyword);
- large objects: `lo_*`;
- administration and introspection: `pg_terminate_backend`, `pg_cancel_backend`, `version()`,
  `current_user`, `pg_backend_pid`, `txid_*`, every `pg_catalog` and `information_schema`
  relation (tables are enumerated from the schema);
- SQL run from a string: `query_to_xml`, `table_to_xml`, `cursor_to_xml`, `database_to_xml`;
- the clock and randomness: `now()`, `clock_timestamp()`, `statement_timestamp()`,
  `timeofday()`, `random()`, `gen_random_uuid()`, one-argument `AGE(x)`, `CURRENT_TIME`,
  `LOCALTIME`, `LOCALTIMESTAMP`. `CURRENT_DATE` and `CURRENT_TIMESTAMP` stay, as on SQLite,
  because the executor pins them for benchmark and evaluation runs (ADR-023). String literals
  such as `'now'` and `'today'` also read the clock when PostgreSQL casts them to a date; the
  grammar cannot exclude them, the safety layer pins or rejects them;
- `string_agg`/`array_agg` (as `GROUP_CONCAT` on SQLite), window functions, regular
  expressions (`~`, `SIMILAR TO`, `regexp_*`): not needed by the gold SQL.

PG casts have one spelling in the grammar, `CAST(x AS t)`; `normalize_sql` rewrites `x::t`
(ADR-005: one canonical spelling). The validator accepts both.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from text2sql.config import Engine

TABLE_ALIASES = tuple(f"T{i}" for i in range(1, 10))
CTE_NAMES = tuple(f"cte{i}" for i in range(1, 6))
COLUMN_ALIASES = tuple(f"c{i}" for i in range(1, 10))

AGGREGATES = ("COUNT", "SUM", "AVG", "MIN", "MAX")
SCALAR_FUNCTIONS = (
    "ROUND",
    "ABS",
    "COALESCE",
    "IIF",
    "NULLIF",
    "LENGTH",
    "UPPER",
    "LOWER",
    "TRIM",
    "SUBSTR",
    "INSTR",
    "REPLACE",
    "STRFTIME",
    "DATE",
    "JULIANDAY",
)
"""The function allowlist minus the aggregates and CAST, which have their own productions."""

CAST_TYPES = ("INTEGER", "REAL", "TEXT", "NUMERIC")
"""The four SQLite column affinities; CAST semantics depend only on the target's affinity."""

CONSTANTS = ("NULL", "TRUE", "FALSE", "CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP")

PG_SCALAR_FUNCTIONS = (
    "ROUND",
    "ABS",
    "COALESCE",
    "NULLIF",
    "LENGTH",
    "UPPER",
    "LOWER",
    "TRIM",
    "SUBSTR",
    "STRPOS",
    "REPLACE",
    "LEFT",
    "RIGHT",
    "SPLIT_PART",
    "TO_CHAR",
)
"""PostgreSQL counterparts of SCALAR_FUNCTIONS (STRPOS for INSTR, TO_CHAR for STRFTIME, CASE for
IIF) plus the string slicing the official PG gold uses. AGE, EXTRACT and DATE_TRUNC have their
own shapes."""

PG_TWO_ARGUMENT_FUNCTIONS = ("AGE",)
"""Admitted with exactly two arguments: `AGE(x)` alone reads the clock."""

PG_EXTRACT_FIELDS = (
    "YEAR",
    "QUARTER",
    "MONTH",
    "WEEK",
    "DAY",
    "DOW",
    "DOY",
    "HOUR",
    "MINUTE",
    "SECOND",
    "EPOCH",
)
PG_TRUNC_UNITS = ("year", "quarter", "month", "week", "day", "hour", "minute", "second")
PG_INTERVAL_UNITS = ("year", "month", "week", "day", "hour", "minute", "second")
"""`INTERVAL 'n unit'` with n in 1..9999 and the unit singular or plural."""

PG_CAST_TYPES = (
    "INTEGER",
    "REAL",
    "DOUBLE PRECISION",
    "NUMERIC",
    "TEXT",
    "DATE",
    "TIMESTAMP",
    "INTERVAL",
)
"""Every target the official PG gold casts to. REAL is float4, as the gold writes it; FLOAT is
spelled DOUBLE PRECISION, INT INTEGER, VARCHAR TEXT and DECIMAL NUMERIC."""

PG_CONSTANTS = ("NULL", "TRUE", "FALSE", "CURRENT_DATE", "CURRENT_TIMESTAMP")

TRAP_PUNCTUATION = '"#()*+-./:=?['
"""Characters a string literal may start with only alone or before a digit (ADR-005).

With the API's tokenizer `'+'`, `'-'`, `':'` and the like are a single token together with the
preceding space, and the hosted decoder does not let the model close such a literal once it has
opened it. Other values starting with these characters are written as a concatenation:
`'(' || 'none)'`.
"""

# https://www.sqlite.org/lang_keywords.html (147 keywords, read 2026-10-16).
_SQLITE_KEYWORD_TEXT = """
    ABORT ACTION ADD AFTER ALL ALTER ALWAYS ANALYZE AND AS ASC ATTACH AUTOINCREMENT BEFORE
    BEGIN BETWEEN BY CASCADE CASE CAST CHECK COLLATE COLUMN COMMIT CONFLICT CONSTRAINT CREATE
    CROSS CURRENT CURRENT_DATE CURRENT_TIME CURRENT_TIMESTAMP DATABASE DEFAULT DEFERRABLE
    DEFERRED DELETE DESC DETACH DISTINCT DO DROP EACH ELSE END ESCAPE EXCEPT EXCLUDE EXCLUSIVE
    EXISTS EXPLAIN FAIL FILTER FIRST FOLLOWING FOR FOREIGN FROM FULL GENERATED GLOB GROUP
    GROUPS HAVING IF IGNORE IMMEDIATE IN INDEX INDEXED INITIALLY INNER INSERT INSTEAD INTERSECT
    INTO IS ISNULL JOIN KEY LAST LEFT LIKE LIMIT MATCH MATERIALIZED NATURAL NO NOT NOTHING
    NOTNULL NULL NULLS OF OFFSET ON OR ORDER OTHERS OUTER OVER PARTITION PLAN PRAGMA PRECEDING
    PRIMARY QUERY RAISE RANGE RECURSIVE REFERENCES REGEXP REINDEX RELEASE RENAME REPLACE
    RESTRICT RETURNING RIGHT ROLLBACK ROW ROWS SAVEPOINT SELECT SET TABLE TEMP TEMPORARY THEN
    TIES TO TRANSACTION TRIGGER UNBOUNDED UNION UNIQUE UPDATE USING VACUUM VALUES VIEW VIRTUAL
    WHEN WHERE WINDOW WITH WITHOUT
"""
SQLITE_KEYWORDS = frozenset(_SQLITE_KEYWORD_TEXT.split())

# PostgreSQL 18.7, `SELECT word FROM pg_get_keywords() WHERE catcode IN ('R', 'T')` (reserved,
# and reserved but allowed as a function or type name), run 2026-11-22: 101 words. Unreserved
# and column-name keywords (`year`, `time`, `position`) work as bare column names. Docs:
# https://www.postgresql.org/docs/18/sql-keywords-appendix.html
_PG_RESERVED_TEXT = """
    ALL ANALYSE ANALYZE AND ANY ARRAY AS ASC ASYMMETRIC AUTHORIZATION BINARY BOTH CASE CAST CHECK
    COLLATE COLLATION COLUMN CONCURRENTLY CONSTRAINT CREATE CROSS CURRENT_CATALOG CURRENT_DATE
    CURRENT_ROLE CURRENT_SCHEMA CURRENT_TIME CURRENT_TIMESTAMP CURRENT_USER DEFAULT DEFERRABLE
    DESC DISTINCT DO ELSE END EXCEPT FALSE FETCH FOR FOREIGN FREEZE FROM FULL GRANT GROUP HAVING
    ILIKE IN INITIALLY INNER INTERSECT INTO IS ISNULL JOIN LATERAL LEADING LEFT LIKE LIMIT
    LOCALTIME LOCALTIMESTAMP NATURAL NOT NOTNULL NULL OFFSET ON ONLY OR ORDER OUTER OVERLAPS
    PLACING PRIMARY REFERENCES RETURNING RIGHT SELECT SESSION_USER SIMILAR SOME SYMMETRIC
    SYSTEM_USER TABLE TABLESAMPLE THEN TO TRAILING TRUE UNION UNIQUE USER USING VARIADIC VERBOSE
    WHEN WHERE WINDOW WITH
"""
PG_RESERVED_KEYWORDS = frozenset(_PG_RESERVED_TEXT.split())


@dataclass(frozen=True)
class Vocabulary:
    """The function, type and constant words of one dialect's grammar and prompts."""

    scalar_functions: tuple[str, ...]
    two_argument_functions: tuple[str, ...]
    cast_types: tuple[str, ...]
    constants: tuple[str, ...]

    @property
    def functions(self) -> tuple[str, ...]:
        """Every `NAME(...)` call word, aggregates first."""
        return (*AGGREGATES, *self.scalar_functions, *self.two_argument_functions)


_VOCABULARIES = {
    Engine.SQLITE: Vocabulary(SCALAR_FUNCTIONS, (), CAST_TYPES, CONSTANTS),
    Engine.POSTGRES: Vocabulary(
        PG_SCALAR_FUNCTIONS, PG_TWO_ARGUMENT_FUNCTIONS, PG_CAST_TYPES, PG_CONSTANTS
    ),
}


def vocabulary(dialect: Engine) -> Vocabulary:
    return _VOCABULARIES[dialect]


_BARE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PG_BARE = re.compile(r"[a-z_][a-z0-9_]*")
_GRAMMAR_WORDS = frozenset((*AGGREGATES, *SCALAR_FUNCTIONS, *CAST_TYPES, *CONSTANTS))


def sql_identifier(name: str, dialect: Engine = Engine.SQLITE) -> str:
    """Spell an identifier the way the grammar emits it.

    SQLite: names that are plain ASCII words stay bare; anything else, SQLite keywords included,
    is wrapped in backticks as BIRD gold SQL does. An all-caps name equal to a function or type
    word the grammar uses (say a column called `DATE`) is quoted too, so that a column can
    never be lexed as the start of a function call.

    PostgreSQL: bare when the stored name is a lower-case word (unquoted names fold to lower
    case) and not a reserved keyword (PG_RESERVED_KEYWORDS); otherwise in double quotes with
    `""` as the escape. A bare PG name is lower case and the grammar's words are upper case, so
    they cannot collide.
    """
    if dialect is Engine.POSTGRES:
        if _PG_BARE.fullmatch(name) and name.upper() not in PG_RESERVED_KEYWORDS:
            return name
        return '"' + name.replace('"', '""') + '"'
    if _BARE.fullmatch(name) and name.upper() not in SQLITE_KEYWORDS and name not in _GRAMMAR_WORDS:
        return name
    return "`" + name.replace("`", "``") + "`"
