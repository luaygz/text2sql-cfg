"""The PostgreSQL grammar: identifier spelling, its language under lark and llguidance, and that
its canonical spelling is SQL PostgreSQL runs."""

from __future__ import annotations

from collections import Counter

import psycopg
import pytest
from grammar_corpus_pg import PG_INVALID, PG_VALID
from lark import Lark
from pg_shop import PG_SHOP, pg_options

from text2sql.config import Engine, QueryMode
from text2sql.grammar import (
    GrammarOptions,
    GrammarOutput,
    GrammarRejection,
    GuidanceMatcher,
    SqlGrammar,
    build_grammar,
    normalize_sql,
    validate_grammar_offline,
)
from text2sql.grammar.conventions import PG_RESERVED_KEYWORDS, sql_identifier, vocabulary


@pytest.mark.parametrize(
    ("name", "spelled"),
    [
        ("customer_id", "customer_id"),
        ("date", "date"),
        ("year", "year"),
        ("time", "time"),
        ("position", "position"),
        ("order", '"order"'),
        ("cross", '"cross"'),
        ("user", '"user"'),
        ("CDSCode", '"CDSCode"'),
        ("Examination Date", '"Examination Date"'),
        ("T-BIL", '"T-BIL"'),
        ("aCL IgG", '"aCL IgG"'),
        ("2013-14 status", '"2013-14 status"'),
        ('say "hi"', '"say ""hi"""'),
        ("_x1", "_x1"),
    ],
)
def test_postgres_spelling_quotes_only_what_postgres_needs(name: str, spelled: str) -> None:
    assert sql_identifier(name, Engine.POSTGRES) == spelled


def test_sqlite_spelling_is_the_default() -> None:
    assert sql_identifier("order") == "`order`" == sql_identifier("order", Engine.SQLITE)
    assert sql_identifier("CDSCode") == "CDSCode"


def test_reserved_list_is_pg_get_keywords_r_and_t() -> None:
    assert len(PG_RESERVED_KEYWORDS) == 101
    assert {"SELECT", "ILIKE", "CROSS", "CURRENT_DATE"} <= PG_RESERVED_KEYWORDS
    assert not {"YEAR", "TIME", "POSITION", "DATE", "NAME"} & PG_RESERVED_KEYWORDS


@pytest.mark.parametrize("sql", PG_VALID)
def test_valid_queries_parse(pg_benchmark_grammar: SqlGrammar, sql: str) -> None:
    assert pg_benchmark_grammar.parse(sql) == GrammarOutput(kind="sql", text=sql)


@pytest.mark.parametrize("sql", PG_INVALID)
def test_unsafe_off_schema_or_non_canonical_queries_are_rejected(
    pg_benchmark_grammar: SqlGrammar, sql: str
) -> None:
    with pytest.raises(GrammarRejection):
        pg_benchmark_grammar.parse(sql)


def test_lark_and_llguidance_agree_on_both_corpora(
    pg_benchmark_grammar: SqlGrammar,
    pg_production_grammar: SqlGrammar,
    pg_tenant_grammar: SqlGrammar,
) -> None:
    extra = [f"{sql} LIMIT 5" for sql in PG_VALID if " LIMIT " not in sql]
    corpus = [*PG_VALID, *PG_INVALID, *extra, "ABSTAIN: no such data", "SELECT 1\n"]
    for grammar in (pg_benchmark_grammar, pg_production_grammar, pg_tenant_grammar):
        matcher = GuidanceMatcher(grammar.definition)
        disagreements = [s for s in corpus if grammar.accepts(s) != matcher.accepts(s)]
        assert disagreements == [], grammar.options


def test_generated_grammars_validate_offline(
    pg_benchmark_grammar: SqlGrammar,
    pg_production_grammar: SqlGrammar,
    pg_tenant_grammar: SqlGrammar,
) -> None:
    for grammar in (pg_benchmark_grammar, pg_production_grammar, pg_tenant_grammar):
        validate_grammar_offline(grammar.definition)
        assert grammar.definition.startswith("// PostgreSQL SELECT grammar for database shop")


def test_valid_corpus_is_unambiguous_under_earley(pg_benchmark_grammar: SqlGrammar) -> None:
    earley = Lark(pg_benchmark_grammar.definition, parser="earley", ambiguity="explicit")
    for sql in PG_VALID:
        assert not any(t.data == "_ambig" for t in earley.parse(sql).iter_subtrees()), sql


def test_modes_keep_their_rules(
    pg_production_grammar: SqlGrammar, pg_tenant_grammar: SqlGrammar
) -> None:
    assert not pg_production_grammar.accepts("SELECT name FROM customers")
    assert pg_production_grammar.accepts("SELECT name FROM customers LIMIT 100")
    assert not pg_tenant_grammar.accepts("SELECT * FROM customers LIMIT 5")
    assert pg_tenant_grammar.accepts("SELECT COUNT(*) FROM customers LIMIT 5")
    assert pg_tenant_grammar.parse("ABSTAIN: not in this database").kind == "abstain"


def test_age_takes_exactly_two_arguments(pg_benchmark_grammar: SqlGrammar) -> None:
    assert pg_benchmark_grammar.accepts("SELECT AGE(CURRENT_DATE, date) FROM orders")
    assert not pg_benchmark_grammar.accepts("SELECT AGE(date) FROM orders")
    assert not pg_benchmark_grammar.accepts("SELECT AGE(CURRENT_DATE, date, date) FROM orders")


def test_dialects_differ_only_in_their_vocabulary_and_spelling() -> None:
    sqlite = build_grammar(PG_SHOP)
    pg = build_grammar(PG_SHOP, pg_options())
    assert sqlite.accepts("SELECT `order` FROM customers")
    assert pg.accepts('SELECT "order" FROM customers')
    assert not sqlite.accepts('SELECT "order" FROM customers')
    assert not pg.accepts("SELECT `order` FROM customers")
    assert sqlite.accepts("SELECT STRFTIME('%Y', T1.date) FROM orders AS T1")
    assert not pg.accepts("SELECT STRFTIME('%Y', T1.date) FROM orders AS T1")
    for word in vocabulary(Engine.POSTGRES).cast_types:
        assert pg.accepts(f"SELECT CAST(id AS {word}) FROM orders")
    assert pg.size.symbol_refs == sqlite.size.symbol_refs + 6  # NULLS? and AGE(x, y)


def test_tool_description_states_the_postgres_rules(pg_tenant_grammar: SqlGrammar) -> None:
    text = pg_tenant_grammar.description
    assert text.startswith("Exactly one PostgreSQL SELECT statement")
    for phrase in (
        "double quotes",
        "AGE(x, y)",
        "EXTRACT(field FROM x)",
        "DATE_TRUNC('unit', x)",
        "(never ::)",
        "INTERVAL 'n unit'",
        "ILIKE",
        "NULLS LAST",
        "NULLIF(y, 0)",
        "LIMIT n (n <= 100)",
        "No SELECT *",
        "ABSTAIN: ",
    ):
        assert phrase in text, phrase
    assert "SQLite" not in text and "backticks" not in text and "STRFTIME" not in text


def test_options_default_to_sqlite() -> None:
    assert GrammarOptions().dialect is Engine.SQLITE
    assert build_grammar(PG_SHOP).definition.startswith("// SQLite SELECT grammar")


@pytest.mark.parametrize(
    ("gold", "expected"),
    [
        (
            "SELECT T2.DOC::integer, x::numeric, CAST(a AS float), CAST(a AS float4),"
            " CAST(b AS int), CAST(b AS varchar), CAST(b AS decimal), d::date, t::INTERVAL"
            " FROM orders AS T2",
            "SELECT CAST(T2.doc AS INTEGER), CAST(x AS NUMERIC), CAST(a AS DOUBLE PRECISION),"
            " CAST(a AS REAL), CAST(b AS INTEGER), CAST(b AS TEXT), CAST(b AS NUMERIC),"
            " CAST(d AS DATE), CAST(t AS INTERVAL) FROM orders AS T2",
        ),
        (
            "SELECT DATE(SUBSTR(x, 1, 10)), substring(x, 1, 4), SUBSTRING(x FROM 2 FOR 3),"
            " POSITION('a' IN x), NOW() FROM t",
            "SELECT CAST(SUBSTR(x, 1, 10) AS DATE), SUBSTR(x, 1, 4), SUBSTR(x, 2, 3),"
            " STRPOS(x, 'a'), CURRENT_TIMESTAMP FROM t AS T1",
        ),
        (
            "SELECT d + INTERVAL '1 DAY', d - INTERVAL '2' YEAR, DATE_TRUNC('MONTH', d),"
            " DATE_PART('year', d) FROM t",
            "SELECT d + INTERVAL '1 day', d - INTERVAL '2 year', DATE_TRUNC('month', d),"
            " EXTRACT(YEAR FROM d) FROM t AS T1",
        ),
        (
            "SELECT a FROM t ORDER BY a DESC NULLS LAST, b NULLS FIRST, c ASC NULLS LAST,"
            " e DESC NULLS FIRST",
            "SELECT a FROM t AS T1 ORDER BY a DESC NULLS LAST, b NULLS FIRST, c ASC, e DESC",
        ),
        (
            'SELECT CustomerID, "Signup Date", T."x" FROM Customers T WHERE Name ILIKE \'a%\'',
            "SELECT customerid, \"Signup Date\", T1.x FROM customers AS T1 WHERE name ILIKE 'a%'",
        ),
    ],
)
def test_postgres_normalization_without_schema(gold: str, expected: str) -> None:
    assert normalize_sql(gold, dialect=Engine.POSTGRES) == expected


def test_postgres_normalization_with_schema_follows_stored_names() -> None:
    gold = (
        'SELECT t3."date", T2."qty (units)", C."order", C.NAME AS CustomerName FROM orders t3'
        ' JOIN "order items" T2 ON t3.ID = T2.Order_ID JOIN Customers C ON C.id = t3.customer_id'
        ' WHERE "Unknown" IS NULL'
    )
    assert normalize_sql(gold, PG_SHOP, dialect=Engine.POSTGRES) == (
        'SELECT T3.date, T2."qty (units)", T1."order", T1.name AS c1 FROM orders AS T3'
        ' JOIN "order items" AS T2 ON T3.id = T2.order_id JOIN customers AS T1'
        ' ON T1.id = T3.customer_id WHERE "Unknown" IS NULL'
    )


@pytest.mark.parametrize(
    "gold",
    [
        "SELECT DATE(a, b) FROM t",
        "SELECT DATE_TRUNC('day', d, 'UTC') FROM t",
    ],
)
def test_postgres_shapes_the_grammar_cannot_express_fail_normalization(gold: str) -> None:
    with pytest.raises(Exception, match="DATE"):
        normalize_sql(gold, dialect=Engine.POSTGRES)


# --- against a real server ---------------------------------------------------------------

_PG_SAME_RESULT = [
    "SELECT o.ID, o.Amount::integer FROM Orders o WHERE o.Status = 'paid' ORDER BY o.Amount DESC",
    'SELECT c.Name, i."qty (units)" FROM Customers c JOIN "order items" i ON i.order_id = c.id',
    "SELECT COUNT(*) FROM orders WHERE date::text LIKE '2020-%' OR DATE(created_at) > '2021-01-01'",
    "SELECT POSITION('a' IN status), SUBSTRING(status FROM 1 FOR 2), NOW() > created_at"
    " FROM orders",
    "SELECT name FROM customers ORDER BY city NULLS FIRST, id DESC NULLS LAST",
    "SELECT EXTRACT(year FROM created_at), DATE_TRUNC('MONTH', created_at) FROM orders",
    "WITH big AS (SELECT customer_id, SUM(amount) AS total FROM orders GROUP BY customer_id)"
    " SELECT b.total FROM big b WHERE b.total > 50",
    "SELECT CAST(COUNT(CASE WHEN status = 'paid' THEN 1 END) AS REAL) * 100 / NULLIF(COUNT(*), 0)"
    " FROM orders",
]


def _rows(conn: psycopg.Connection[tuple[object, ...]], sql: str) -> Counter[tuple[object, ...]]:
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        return Counter(conn.execute(sql).fetchall())


@pytest.mark.postgres
def test_valid_corpus_runs_on_postgres(pg_shop: psycopg.Connection[tuple[object, ...]]) -> None:
    for sql in PG_VALID:
        _rows(pg_shop, sql)


@pytest.mark.postgres
@pytest.mark.parametrize("gold", _PG_SAME_RESULT)
def test_normalized_sql_returns_the_same_rows_and_parses(
    pg_shop: psycopg.Connection[tuple[object, ...]], pg_benchmark_grammar: SqlGrammar, gold: str
) -> None:
    normalized = normalize_sql(gold, PG_SHOP, dialect=Engine.POSTGRES)
    assert _rows(pg_shop, normalized) == _rows(pg_shop, gold)
    assert pg_benchmark_grammar.accepts(normalized), normalized


@pytest.mark.postgres
def test_tenant_grammar_builds_from_the_postgres_saas_schema(pg_settings: object) -> None:
    from text2sql.catalog.schema import introspect_postgres
    from text2sql.config import Settings
    from text2sql.data.postgres import SAAS_TARGET, admin_conninfo
    from text2sql.data.saas import saas_scope_policy

    assert isinstance(pg_settings, Settings)
    conninfo = admin_conninfo(pg_settings, SAAS_TARGET.database)
    full = introspect_postgres(conninfo, SAAS_TARGET.schema, "saas_crm")
    options = pg_options(QueryMode.TENANT, max_rows=200, allow_abstain=True)
    grammar = build_grammar(saas_scope_policy().visible_schema(full), options)
    validate_grammar_offline(grammar.definition)
    assert grammar.size.fits_api_budget
    assert "tenant_id" not in grammar.definition
