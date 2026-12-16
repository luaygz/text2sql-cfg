"""Turn a database schema and a query mode into the Lark grammar sent with every SQL tool call.

One builder serves SQLite and PostgreSQL (`GrammarOptions.dialect`): the template is shared and
the dialect fills in identifier quoting, the function, type and constant terminals, `ILIKE`,
`NULLS FIRST/LAST` and `AGE(x, y)` (PostgreSQL only; see `conventions` for the PG allowlist).

Design notes (ADR-005 has the measurements behind them):

- The API compiles a grammar under a fixed work budget. Measured cost is about 18 regex
  characters per symbol written in a rule body, and one per character of regex terminals. So
  the rules are kept short: the expression grammar is flat (`term (OPERATOR term)*`, with all
  binary operators in one terminal) instead of a precedence tower, and one `items` list serves
  select lists, GROUP BY, ORDER BY, IN lists and call arguments. The grammar accepts a few
  strings SQLite rejects (`ORDER BY x AS c1`); those fail at execution and go to repair. It
  accepts nothing that adds a statement, a comment, a non-allowlisted function or an
  identifier outside the schema.
- One canonical spelling. Keywords are upper case, tokens are separated by exactly one space,
  `, ` separates list items, there is no space inside parentheses. Spaces belong to the
  keyword lexemes (`" FROM "`), so keywords never overlap identifiers.
- Identifiers are enumerated, as prefix-factored regex terminals: `SOURCE` holds the tables
  and CTE names, `COLUMN` the column names plus the computed-column aliases `c1`..`c9`.
  Qualified references use table aliases `T1`..`T9` or CTE names (`T1.col`), never table names.
- No lexeme is a proper prefix of another lexeme that may follow in the same position with the
  longer one's next byte: llguidance lexes greedily and does not backtrack.
- The input may end with one newline. The model ends its tool inputs with one when it can, and
  forbidding it garbled queries that end in a punctuation literal (`'#'`, `'1:54%'`) and made
  some queries run on past their end (ADR-005). `SqlGrammar.parse` drops it.
"""

from __future__ import annotations

from collections.abc import Iterable

import structlog

from text2sql.catalog.schema import DatabaseSchema
from text2sql.config import Engine, QueryMode
from text2sql.grammar.conventions import (
    AGGREGATES,
    COLUMN_ALIASES,
    CTE_NAMES,
    PG_EXTRACT_FIELDS,
    PG_INTERVAL_UNITS,
    PG_TRUNC_UNITS,
    TABLE_ALIASES,
    TRAP_PUNCTUATION,
    sql_identifier,
    vocabulary,
)
from text2sql.grammar.model import GrammarOptions, SqlGrammar

log = structlog.get_logger(__name__)

STRING_MAX_CHARS = 255
OFFSET_MAX_DIGITS = 6
ABSTAIN_MAX_CHARS = 300

# A string literal: single quotes, `''` as the only escape, at most STRING_MAX_CHARS characters,
# no backslash, `;` or control characters. `--` and `/*` may appear inside the literal, where
# they are data: a regex that excludes them costs as much of the API budget as about 33
# columns (ADR-005).
#
# A literal that starts with one of TRAP_PUNCTUATION is that character alone or the character
# followed by a digit ('-1 day'), so that after `'+` the closing quote is the decoder's only
# non-digit choice (see conventions.TRAP_PUNCTUATION and ADR-005).
_UNIT = r"[^'\\;\x00-\x1f\x7f]|''"
_TRAP_CLASS = "".join("\\" + ch if ch in "-/[" else ch for ch in TRAP_PUNCTUATION)
STRING_REGEX = (
    rf"'(?:[{_TRAP_CLASS}](?:[0-9](?:{_UNIT}){{0,{STRING_MAX_CHARS - 2}}})?"
    rf"|(?:[^'\\;\x00-\x1f\x7f{_TRAP_CLASS}]|'')(?:{_UNIT}){{0,{STRING_MAX_CHARS - 1}}})?'"
)
NUMBER_REGEX = r"[0-9]{1,18}(?:\.[0-9]{0,18})?(?:[eE][+-]?[0-9]{1,3})?"
OPERATOR_REGEX = r" (?:AND|OR|\|\||[-+*\/%]|[<>!]?=|<>|[<>]|(?:NOT )?(?:LIKE|BETWEEN)) "
PG_OPERATOR_REGEX = r" (?:AND|OR|\|\||[-+*\/%]|[<>!]?=|<>|[<>]|(?:NOT )?(?:I?LIKE|BETWEEN)) "
INTERVAL_MAX_DIGITS = 4

# The separate NULLS terminal matters: with one `/ (?:ASC|DESC)(?: NULLS ...)?/` regex,
# llguidance extends ` DESC` with the space of ` LIMIT` and rejects `DESC LIMIT 1`.
_PG_NULLS = "\nNULLS: / NULLS (?:FIRST|LAST)/"

_TEMPLATE = """\
// {dialect_name} SELECT grammar for database {db_id} (mode={mode}, max_rows={max_rows}).
start: ({start}) "\\n"?
query: body {top_limit}
body: ("WITH " cte (", " cte)* " ")? select (SET_OP select)* (" ORDER BY " items)?
cte: CTE_NAME " AS " paren
select: "SELECT " DISTINCT? items (" FROM " source (JOIN source (" ON " expr)?)*)? \
(" WHERE " expr)? (" GROUP BY " items)? (" HAVING " expr)?
source: (SOURCE | paren) (" AS " TABLE_ALIAS)?
items: item (", " item)*
item: expr (" AS " COLUMN | DIRECTION)?{nulls}{star_item}
paren: "(" (body limit? | items) ")"
limit: " LIMIT " LIMIT_N (" OFFSET " OFFSET_N)?
expr: term (OPERATOR term)*
term: PREFIX* primary (IS_NULL | IN paren)?
?primary: QUALIFIER? COLUMN | NUMBER | STRING | CONSTANT | EXISTS? paren
    | FUNCTION {call_args} ")"
    | "CAST(" expr " AS " CAST_TYPE ")"{two_argument_calls}
    | "CASE " expr? (WHEN expr " THEN " expr)+ (" ELSE " expr)? " END"
{abstain}
DISTINCT: "DISTINCT "
EXISTS: "EXISTS"
SET_OP: / (?:UNION(?: ALL)?|INTERSECT|EXCEPT) /
JOIN: / (?:(?:INNER|CROSS|LEFT(?: OUTER)?) )?JOIN /
DIRECTION: / (?:ASC|DESC)/{nulls_terminal}
OPERATOR: /{operator}/
PREFIX: /NOT |-/
IS_NULL: / IS (?:NOT )?NULL/
IN: / (?:NOT )?IN /
WHEN: / ?WHEN /
CAST_TYPE: /{cast_types}/
CONSTANT: /{constants}/
FUNCTION: /{functions}/
TABLE_ALIAS: /T[1-{n_aliases}]/
CTE_NAME: /cte[1-{n_ctes}]/
QUALIFIER: /(?:T[1-{n_aliases}]|cte[1-{n_ctes}])\\./
SOURCE: /{sources}/
COLUMN: /{columns}/
NUMBER: /{number}/
STRING: /{string}/
LIMIT_N: /{limit_n}/
OFFSET_N: /[0-9]{{1,{offset_digits}}}/
"""

_ABSTAIN = f"""\
abstain: "ABSTAIN: " REASON
REASON: /[^\\x00-\\x1f\\x7f]{{1,{ABSTAIN_MAX_CHARS}}}/
"""

_REGEX_META = frozenset("\\.+*?()|[]{}^$/")
_DEFAULT_OPTIONS = GrammarOptions()

type _Trie = dict[str, _Trie]


def build_grammar(schema: DatabaseSchema, options: GrammarOptions = _DEFAULT_OPTIONS) -> SqlGrammar:
    """Build the grammar for one database (full or linked schema), query mode and dialect."""
    _check_reserved_names(schema)
    dialect = options.dialect
    pg = dialect is Engine.POSTGRES
    words = vocabulary(dialect)
    tables = {sql_identifier(t.name, dialect) for t in schema.tables}
    columns = {sql_identifier(c.name, dialect) for t in schema.tables for c in t.columns}
    tenant = options.mode is QueryMode.TENANT
    functions = trie_regex((*AGGREGATES, *words.scalar_functions)) + "\\("
    constants = trie_regex(words.constants)
    if pg:
        functions, constants = _pg_functions(functions), _pg_constants(constants)
    definition = _TEMPLATE.format(
        dialect_name="PostgreSQL" if pg else "SQLite",
        db_id=schema.db_id,
        mode=options.mode.value,
        max_rows=options.max_rows,
        start="query | abstain" if options.allow_abstain else "query",
        top_limit="limit?" if options.mode is QueryMode.BENCHMARK else "limit",
        nulls=" NULLS?" if pg else "",
        # Star projections can expand into columns the tenant schema hides, so TENANT has no
        # `*` item; COUNT(*) then needs its own `*` argument.
        star_item="" if tenant else ' | QUALIFIER? "*"',
        call_args='("*" | DISTINCT? items)' if tenant else "DISTINCT? items",
        two_argument_calls="".join(
            f'\n    | "{name}(" expr ", " expr ")"' for name in words.two_argument_functions
        ),
        abstain=_ABSTAIN if options.allow_abstain else "",
        nulls_terminal=_PG_NULLS if pg else "",
        operator=PG_OPERATOR_REGEX if pg else OPERATOR_REGEX,
        cast_types=trie_regex(words.cast_types),
        constants=constants,
        functions=functions,
        n_aliases=len(TABLE_ALIASES),
        n_ctes=len(CTE_NAMES),
        sources=trie_regex((*tables, *CTE_NAMES)),
        columns=trie_regex((*columns, *COLUMN_ALIASES)),
        number=NUMBER_REGEX,
        string=STRING_REGEX,
        limit_n=int_range_regex(options.max_rows),
        offset_digits=OFFSET_MAX_DIGITS,
    )
    grammar = SqlGrammar(
        definition=definition, schema=schema, options=options, description=describe(options)
    )
    size = grammar.size
    if not size.fits_api_budget:
        log.warning(
            "grammar_exceeds_api_budget",
            db_id=schema.db_id,
            tables=len(tables),
            columns=len(columns),
            api_load=size.api_load,
            hint="use a linked-schema grammar",
        )
    return grammar


def describe(options: GrammarOptions) -> str:
    """Conventions the model must follow; sent as the custom tool's description."""
    pg = options.dialect is Engine.POSTGRES
    words = vocabulary(options.dialect)
    limit = (
        f"LIMIT is optional (n <= {options.max_rows})."
        if options.mode is QueryMode.BENCHMARK
        else f"End the query with LIMIT n (n <= {options.max_rows})."
    )
    quoting = (
        " (names with capitals, spaces or reserved words in double quotes)."
        if pg
        else " (names with spaces or keywords in backticks)."
    )
    functions = ", ".join((*AGGREGATES, *words.scalar_functions))
    if pg:
        functions += "".join(f", {name}(x, y)" for name in words.two_argument_functions)
        functions += (
            f", EXTRACT(field FROM x) with field {'|'.join(PG_EXTRACT_FIELDS)}"
            f", DATE_TRUNC('unit', x) with unit {'|'.join(PG_TRUNC_UNITS)}"
        )
    cast = ", CAST(x AS " + "|".join(words.cast_types) + ")" + (" (never ::)" if pg else "")
    parts = [
        f"Exactly one {'PostgreSQL' if pg else 'SQLite'} SELECT statement, no semicolon,"
        " no comments.",
        "Upper-case keywords; single spaces between tokens; ', ' between list items;"
        " no space after '(' or before ')'.",
        "Use only the listed tables and columns, spelled exactly as listed" + quoting,
        "Alias tables as T1..T9 and qualify columns as T1.column."
        " CTEs are named cte1..cte5; computed columns are aliased c1..c9.",
        "Functions: " + functions + cast + ", CASE.",
    ]
    if pg:
        parts.append(
            "Constants: "
            + ", ".join(words.constants)
            + ", INTERVAL 'n unit' with unit "
            + "|".join(PG_INTERVAL_UNITS)
            + " (singular or plural)."
        )
    parts += [
        "Write x NOT IN (...), x IS NOT NULL, "
        + ("x ILIKE '...', ORDER BY x DESC NULLS LAST, " if pg else "")
        + "EXISTS(SELECT ...); "
        + ("divide by NULLIF(y, 0); " if pg else "")
        + "strings in single quotes"
        " with '' for a quote. A string starting with one of " + TRAP_PUNCTUATION + " is that"
        " one character alone ('+', '-') or the character followed by a digit ('-1 day');"
        " write other such values as a concatenation: '(' || 'none)'.",
        limit,
    ]
    if options.mode is QueryMode.TENANT:
        parts.append("No SELECT *; list the columns.")
    if options.allow_abstain:
        parts.append(
            "If the question cannot be answered from this database, output"
            " 'ABSTAIN: ' followed by a one-sentence reason instead of SQL."
        )
    return " ".join(parts)


def _pg_functions(plain_calls: str) -> str:
    """FUNCTION for PostgreSQL: the plain calls plus EXTRACT and DATE_TRUNC lexemes that carry
    their enumerated field or unit (`EXTRACT(YEAR FROM `, `DATE_TRUNC('month', `).

    Folding them into FUNCTION costs regex characters instead of rule symbols, which cost far
    more of the API budget. Like the rest of the flat grammar it is a superset
    (`EXTRACT(YEAR FROM a, b)` parses and fails when PostgreSQL prepares it); it adds no
    function.
    """
    extract = rf"EXTRACT\({trie_regex(PG_EXTRACT_FIELDS)} FROM "
    trunc = rf"DATE_TRUNC\('{trie_regex(PG_TRUNC_UNITS)}', "
    return f"(?:{plain_calls}|{extract}|{trunc})"


def _pg_constants(constants: str) -> str:
    """CONSTANT for PostgreSQL: the constants plus `INTERVAL 'n unit'` literals."""
    units = trie_regex(PG_INTERVAL_UNITS)
    interval = f"INTERVAL '[1-9][0-9]{{0,{INTERVAL_MAX_DIGITS - 1}}} {units}s?'"
    return f"(?:{constants}|{interval})"


def trie_regex(words: Iterable[str]) -> str:
    """Prefix-factored regex matching exactly `words`.

    The API's grammar budget charges per regex character, so shared prefixes are written once:
    {`abc`, `abd`, `x`} becomes `(?:ab(?:c|d)|x)`. Optional tails are greedy, so Python's `re`
    (used by lark) still prefers the longest word, as llguidance's greedy lexer does.
    """
    trie: _Trie = {}
    for word in words:
        node = trie
        for ch in word:
            node = node.setdefault(ch, {})
        node[""] = {}
    return _trie_body(trie)


def _trie_body(node: _Trie) -> str:
    branches = []
    for first in sorted(k for k in node if k):
        label, child = first, node[first]
        while len(child) == 1 and "" not in child:
            ((ch, child),) = child.items()
            label += ch
        branches.append(_regex_escape(label) + _trie_body(child))
    if not branches:
        return ""
    body = branches[0] if len(branches) == 1 else "(?:" + "|".join(branches) + ")"
    if "" not in node:
        return body
    return body + "?" if len(branches) > 1 else f"(?:{body})?"


def int_range_regex(upper: int) -> str:
    """Regex matching the decimal integers 1..upper without leading zeros.

    Branches run from the widest to the narrowest because Python's `re`, which lark uses,
    stops at the first alternative that matches.
    """
    digits = str(upper)
    width = len(digits)
    branches = [digits]
    for i, ch in enumerate(digits):
        low, high = (1 if i == 0 else 0), int(ch) - 1
        if high >= low:
            branches.append(digits[:i] + _digit_class(low, high) + _any_digits(width - i - 1))
    branches += [_digit_class(1, 9) + _any_digits(k) for k in range(width - 2, -1, -1)]
    return "(?:" + "|".join(branches) + ")"


def _any_digits(count: int) -> str:
    return f"[0-9]{{{count}}}" if count else ""


def _digit_class(low: int, high: int) -> str:
    return str(low) if low == high else f"[{low}-{high}]"


def _regex_escape(text: str) -> str:
    """Escape for both Python `re` and Rust `regex`, inside a Lark `/.../` literal."""
    return "".join("\\" + ch if ch in _REGEX_META else ch for ch in text)


def _check_reserved_names(schema: DatabaseSchema) -> None:
    """Tables may not be named like an alias; columns may not equal `T1` or `cte1` exactly,
    or the column would be lexed as the start of a qualified reference."""
    reserved = {n.lower() for n in (*TABLE_ALIASES, *CTE_NAMES)}
    clashes = sorted(t.name for t in schema.tables if t.name.lower() in reserved)
    clashes += sorted(
        c.name for t in schema.tables for c in t.columns if c.name in TABLE_ALIASES + CTE_NAMES
    )
    if clashes:
        raise ValueError(f"schema uses names reserved for aliases: {', '.join(clashes)}")
