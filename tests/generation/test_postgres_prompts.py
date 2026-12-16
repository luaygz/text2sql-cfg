"""PostgreSQL requests: the grammar's dialect picks the PostgreSQL prompt templates."""

from __future__ import annotations

import asyncio
from dataclasses import replace

import pytest
from generation_fakes import FakeLLM, context, grammars

from text2sql.config import Engine, QueryMode
from text2sql.generation import (
    STRATEGIES,
    build_messages,
    generate_candidate,
    repair_candidate,
    repair_feedback,
)
from text2sql.generation.prompting import (
    json_messages,
    prompt_tags,
    purpose,
    repair_turn,
    shared_prefix,
)
from text2sql.prompts import load_prompt

PG = Engine.POSTGRES
SQLITE_ONLY = ("SQLite", "backtick", "STRFTIME", "JULIANDAY", "IIF", "INSTR", "GROUP_CONCAT")


def test_context_reports_the_dialect_of_its_grammars() -> None:
    assert context().dialect is Engine.SQLITE
    assert context(dialect=PG).dialect is PG


def test_context_rejects_grammars_of_two_dialects() -> None:
    ctx = context()
    pg_linked = grammars(QueryMode.BENCHMARK, dialect=PG)["linked"]
    mixed = {"full": ctx.grammars["full"], "linked": pg_linked}
    with pytest.raises(ValueError, match="share a dialect"):
        replace(ctx, grammars=mixed)


@pytest.mark.parametrize("mode", [QueryMode.BENCHMARK, QueryMode.PRODUCTION, QueryMode.TENANT])
def test_postgres_prefix_teaches_the_postgres_grammar(mode: QueryMode) -> None:
    abstain = mode is not QueryMode.BENCHMARK
    ctx = context(mode, allow_abstain=abstain, max_rows=200, dialect=PG)
    prefix = shared_prefix(ctx, "full")
    assert prefix.startswith("You write one PostgreSQL query")
    for phrase in (
        "shown there in double quotes",
        "x ILIKE '...'",
        "NULLS FIRST or NULLS LAST",
        "COUNT, SUM, AVG, MIN, MAX, ROUND, ABS, COALESCE, NULLIF, LENGTH, UPPER, LOWER, TRIM,"
        " SUBSTR, STRPOS, REPLACE, LEFT, RIGHT, SPLIT_PART, TO_CHAR, AGE(x, y)",
        "EXTRACT(field FROM x) with field one of YEAR, QUARTER, MONTH",
        "DATE_TRUNC('unit', x) with unit one of year, quarter, month",
        "CAST(x AS INTEGER|REAL|DOUBLE PRECISION|NUMERIC|TEXT|DATE|TIMESTAMP|INTERVAL)",
        "INTERVAL '30 days' (unit one of year, month, week, day, hour, minute, second)",
        "no x::type casts, no NOW()",
        "CAST(x AS REAL) / NULLIF(y, 0)",
        "ROUND(CAST(x AS NUMERIC), 2)",
    ):
        assert phrase in prefix, phrase
    assert not [word for word in SQLITE_ONLY if word in prefix]
    assert ("TO_CHAR(CAST(T1.date AS TIMESTAMP), 'YYYY')" in prefix) == (not abstain)
    assert ("ORDER BY x DESC NULLS LAST" in prefix) == (not abstain)
    assert ("organisation" in prefix) == (mode is QueryMode.TENANT)
    assert ("ABSTAIN: " in prefix) == abstain


def test_postgres_messages_keep_the_layout() -> None:
    ctx = context(dialect=PG)
    for spec in STRATEGIES.values():
        tool = build_messages(spec, ctx)
        ablation = json_messages(spec, ctx)
        assert [m.role for m in tool] == ["developer", "developer", "user"]
        assert tool[0].text == shared_prefix(ctx, spec.schema_view)
        assert "`sql_query`" in tool[1].text
        assert ctx.grammar(spec.schema_view).description in ablation[1].text
        assert tool[2] == ablation[2]


def test_postgres_templates_change_only_the_sqlite_specific_sections() -> None:
    for sqlite_name, pg_name, changed in (
        ("generate_common", "generate_common_postgres", {"task", "spelling", "bird_conventions"}),
        ("repair", "repair_postgres", {"error"}),
    ):
        sqlite, pg = load_prompt(sqlite_name), load_prompt(pg_name)
        assert set(pg.sections) == set(sqlite.sections)
        differ = {k for k in sqlite.sections if sqlite.sections[k] != pg.sections[k]}
        assert differ == changed, pg_name


def test_postgres_repair_names_postgres() -> None:
    text = repair_feedback(kind="error", detail="column t1.totl does not exist", dialect=PG)
    assert text.startswith("Running the query failed. PostgreSQL reported: column t1.totl")
    assert text.endswith(load_prompt("repair_postgres").render("fix"))
    assert repair_turn("call_1", "fb", dialect=PG)[1] == repair_turn("call_1", "fb")[1]


def test_postgres_labels_carry_the_postgres_template_versions() -> None:
    spec = STRATEGIES["query_plan"]
    common = load_prompt("generate_common_postgres").tag
    repair = load_prompt("repair_postgres").tag
    assert prompt_tags(spec, dialect=PG) == ("generate_query_plan@1.0", common)
    assert purpose("repair", spec, attempt=1, dialect=PG) == (
        f"repair.query_plan#1[{repair},generate_query_plan@1.0,{common}]"
    )


def test_candidate_calls_use_the_context_dialect() -> None:
    first = "SELECT MAX(T1.total) FROM orders AS T1"
    second = "SELECT T1.total FROM orders AS T1 ORDER BY T1.total DESC NULLS LAST LIMIT 1"
    llm = FakeLLM(tool_inputs=[first, second])
    ctx = context(dialect=PG)
    spec = STRATEGIES["direct_full"]
    call = asyncio.run(generate_candidate(llm, spec, ctx, model="gen", sample=0))
    note = repair_feedback(kind="empty", detail="", dialect=PG)
    asyncio.run(repair_candidate(llm, spec, ctx, call, note, model="gen", attempt=1))
    generate, repair = llm.requests
    assert generate["purpose"] == (
        f"generate.direct_full[generate_direct@1.0,{load_prompt('generate_common_postgres').tag}]"
    )
    assert repair["purpose"].startswith("repair.direct_full#1[repair_postgres@1.0,")
    continue_text = load_prompt("repair_postgres").render("continue")
    assert repair["history"][-1]["content"][0]["text"] == continue_text


@pytest.mark.parametrize(
    "sql",
    [
        # the shapes the PostgreSQL prompt recommends, over the fake schema
        "SELECT CAST(SUM(CASE WHEN T1.total > 10 THEN 1 ELSE 0 END) AS REAL) * 100"
        " / NULLIF(COUNT(T1.id), 0) FROM orders AS T1",
        "SELECT CAST(COUNT(T1.id) AS REAL) / NULLIF(COUNT(T2.id), 0) FROM orders AS T1"
        " CROSS JOIN customers AS T2",
        "SELECT ROUND(CAST(AVG(T1.total) AS NUMERIC), 2) FROM orders AS T1",
        "SELECT T1.total FROM orders AS T1 ORDER BY T1.total DESC NULLS LAST LIMIT 1",
        "SELECT T1.id FROM customers AS T1 ORDER BY T1.city ASC NULLS FIRST",
        "SELECT TO_CHAR(CAST(T1.city AS TIMESTAMP), 'YYYY') FROM customers AS T1",
        "SELECT T1.id FROM customers AS T1 WHERE EXTRACT(YEAR FROM CAST(T1.city AS DATE)) = 1997",
        "SELECT T1.id FROM customers AS T1 WHERE T1.city ILIKE 'par%'",
    ],
)
def test_recommended_shapes_parse_under_the_postgres_grammar(sql: str) -> None:
    assert context(dialect=PG).grammars["full"].accepts(sql)
