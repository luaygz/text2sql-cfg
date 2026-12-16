"""Grammar size estimate and the gold-SQL coverage pipeline."""

from __future__ import annotations

import json
import random
from pathlib import Path

import psycopg
import pytest
from pg_shop import PG_SHOP, pg_options

from text2sql.catalog.schema import Column, DatabaseSchema, Table, introspect_sqlite
from text2sql.config import REPO_ROOT, Engine, QueryMode, Settings
from text2sql.grammar import GrammarOptions, build_grammar
from text2sql.grammar.coverage import (
    CoverageFixture,
    GoldQuery,
    measure_coverage,
    postgres_results,
    render_markdown,
    sqlite_results,
)
from text2sql.grammar.size import measure_grammar, regex_stats

requires_bird = pytest.mark.skipif(
    not (REPO_ROOT / "data" / "bird" / "mini_dev_sqlite.json").is_file(),
    reason="BIRD data absent; run the bird download",
)
requires_pg_gold = pytest.mark.skipif(
    not (REPO_ROOT / "data" / "bird" / "mini_dev_postgresql.json").is_file(),
    reason="BIRD PostgreSQL labels absent; run make data-pg",
)


def _random_schema(columns: int, width: int = 16) -> DatabaseSchema:
    rnd = random.Random(7)
    names = [
        "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(width))
        for _ in range(columns)
    ]
    return DatabaseSchema(
        db_id="random", tables=(Table(name="items", columns=tuple(Column(n) for n in names)),)
    )


def test_regex_stats_counts_atoms_and_branches() -> None:
    assert regex_stats(r"(?:ab|c[0-9]{2}|\.)") == (5, 2)
    assert regex_stats(r"[^'\\;]") == (1, 0)


def test_rule_symbols_are_counted() -> None:
    size = measure_grammar('start: "a" b? c*\nb: "x" | "y"\nc: B\n    | "z"\nB: /q|r/\n')
    assert (size.rules, size.symbol_refs, size.regex_atoms, size.regex_alternatives) == (3, 7, 2, 1)


def test_load_grows_with_the_schema() -> None:
    small = build_grammar(_random_schema(20)).size
    large = build_grammar(_random_schema(200)).size
    assert small.api_load < large.api_load
    assert small.fits_api_budget


def test_estimate_matches_the_measured_api_limit() -> None:
    # ADR-005: the API accepted this template with 215 random 16-letter columns and rejected
    # it with 216; 376/378 at 8 letters, 123/125 at 30 letters.
    for accepted, rejected, width in ((215, 216, 16), (376, 378, 8), (123, 125, 30)):
        assert build_grammar(_random_schema(accepted, width)).size.api_load <= 1.01
        assert build_grammar(_random_schema(rejected, width)).size.api_load >= 0.99


def test_oversized_grammar_is_flagged() -> None:
    grammar = build_grammar(_random_schema(400))
    assert not grammar.size.fits_api_budget


def test_coverage_reports_covered_failed_and_unchanged_results(
    shop_db: Path, shop_schema: DatabaseSchema
) -> None:
    queries = [
        GoldQuery(1, "shop", "bird", "select c.name from customers c where c.city = 'Paris'"),
        GoldQuery(2, "shop", "bird", "SELECT name, RANK() OVER (ORDER BY id) FROM customers"),
        GoldQuery(3, "shop", "arcwise", "SELECT GROUP_CONCAT(name) FROM customers"),
        GoldQuery(4, "shop", "arcwise", "DELETE FROM customers"),
    ]
    cases, grammars = measure_coverage(
        queries, lambda _: shop_schema, same_result=sqlite_results(lambda _: shop_db)
    )
    by_id = {c.question_id: c for c in cases}
    assert by_id[1].covered and by_id[1].same_result is True and by_id[1].guidance_agrees
    assert by_id[2].category == "window function"
    assert by_id[3].category == "function not in allowlist: GROUP_CONCAT"
    assert by_id[4].category == "normalization failed" and by_id[4].normalized is None
    assert set(grammars) == {"shop"}

    from text2sql.grammar.coverage import CoverageReport

    report = CoverageReport(
        dataset="fixture", split="all", created_at="now", options="x", databases=[], cases=cases
    )
    assert report.coverage("bird") == 0.5
    markdown = render_markdown(report)
    assert "| bird | 2 | 1 | 50.0% | 2/2 | 2/2 |" in markdown
    assert "window function: 1" in markdown


@pytest.mark.bird
@requires_bird
def test_every_minidev_database_has_a_grammar_within_budget() -> None:
    from text2sql.data.bird import bird_db_path, minidev_db_ids

    for db_id in minidev_db_ids():
        schema = introspect_sqlite(bird_db_path(db_id), db_id)
        for options in (GrammarOptions(), GrammarOptions(QueryMode.TENANT, allow_abstain=True)):
            assert build_grammar(schema, options).size.fits_api_budget, db_id


@pytest.mark.bird
@requires_bird
def test_minidev_gold_coverage_is_at_least_95_percent() -> None:
    from text2sql.data.bird import bird_db_path, load_minidev

    queries = [GoldQuery(e.question_id, e.db_id, "bird", e.gold_sql) for e in load_minidev()]
    cases, _ = measure_coverage(queries, lambda db: introspect_sqlite(bird_db_path(db), db))
    assert sum(c.covered for c in cases) / len(cases) >= 0.95
    assert all(c.guidance_agrees is not False for c in cases)


@pytest.mark.bird
@requires_bird
def test_coverage_cli_writes_markdown_and_json(tmp_path: Path) -> None:
    import typer
    from typer.testing import CliRunner

    from text2sql.grammar.coverage import CoverageReport, main

    app = typer.Typer()
    app.command()(main)
    result = CliRunner().invoke(app, ["--split", "test", "--out-dir", str(tmp_path)])
    assert result.exit_code == 0, result.output
    report = CoverageReport.model_validate_json(
        (tmp_path / "grammar_coverage_test.json").read_text()
    )
    assert report.coverage("bird") >= 0.95
    assert "## Failures by category" in (tmp_path / "grammar_coverage_test.md").read_text()


FIXTURE = Path(__file__).parent / "fixtures" / "bird_dev_gold.json"
PG_FIXTURE = Path(__file__).parent / "fixtures" / "bird_dev_gold_pg.json"
PG_PROBES = REPO_ROOT / "docs" / "adr" / "data" / "grammar_budget_probes_pg.json"


def test_dev_gold_coverage_on_the_committed_fixture() -> None:
    fixture = CoverageFixture.model_validate_json(FIXTURE.read_text())
    cases, grammars = measure_coverage(fixture.queries, fixture.database_schema)
    for source in ("bird", "arcwise"):
        picked = [c for c in cases if c.source == source]
        assert len(picked) > 300
        assert sum(c.covered for c in picked) / len(picked) >= 0.95, source
    assert all(c.guidance_agrees is not False for c in cases)
    assert all(g.size.fits_api_budget for g in grammars.values())


def test_postgres_dev_gold_coverage_on_the_committed_fixture() -> None:
    # Official PostgreSQL gold of the dev split: the normalized queries are the PG positive
    # corpus, and lark and llguidance must agree on every one.
    fixture = CoverageFixture.model_validate_json(PG_FIXTURE.read_text())
    cases, grammars = measure_coverage(
        fixture.queries, fixture.database_schema, options=pg_options()
    )
    assert len(cases) == 349
    assert sum(c.covered for c in cases) / len(cases) >= 0.95
    assert all(c.guidance_agrees is True for c in cases)
    assert {c.category for c in cases if not c.covered} == {"window function"}
    assert len(grammars) == 11
    assert all(g.size.fits_api_budget for g in grammars.values())


def test_probed_postgres_grammars_are_the_ones_built_today() -> None:
    # ADR-005: any template change must be re-probed. The probe file records the fingerprints
    # the API accepted; the fixture holds the same names, so the grammars must still match.
    fixture = CoverageFixture.model_validate_json(PG_FIXTURE.read_text())
    probes = json.loads(PG_PROBES.read_text())
    for row in probes["grammars"]:
        if row["grammar"] in fixture.databases:
            grammar = build_grammar(fixture.database_schema(row["grammar"]), pg_options())
            assert grammar.fingerprint == row["fingerprint"], row["grammar"]
            assert grammar.size.api_load == row["api_load_estimate"]
    probed = [row for row in probes["grammars"] if "accepted" in row]
    assert len(probed) == 4
    assert all(row["accepted"] and row["response"]["input_tokens"] > 0 for row in probed)


@pytest.mark.bird
@requires_bird
def test_committed_fixture_matches_the_data(tmp_path: Path) -> None:
    import typer
    from typer.testing import CliRunner

    from text2sql.grammar.coverage import main

    app = typer.Typer()
    app.command()(main)
    target = tmp_path / "fixture.json"
    result = CliRunner().invoke(app, ["--split", "dev", "--write-fixture", str(target)])
    assert result.exit_code == 0, result.output
    assert target.read_text() == FIXTURE.read_text(), "regenerate with --write-fixture"


@pytest.mark.postgres
@requires_pg_gold
def test_committed_postgres_fixture_matches_the_data(tmp_path: Path, pg_settings: Settings) -> None:
    import typer
    from typer.testing import CliRunner

    from text2sql.grammar.coverage import main

    app = typer.Typer()
    app.command()(main)
    target = tmp_path / "fixture.json"
    args = ["--split", "dev", "--dialect", "postgres", "--write-fixture", str(target)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert target.read_text() == PG_FIXTURE.read_text(), "regenerate with --write-fixture"


@pytest.mark.postgres
@requires_pg_gold
def test_postgres_coverage_cli_checks_results_as_the_reader(
    tmp_path: Path, pg_bird: Settings
) -> None:
    import typer
    from typer.testing import CliRunner

    from text2sql.grammar.coverage import CoverageReport, main

    app = typer.Typer()
    app.command()(main)
    args = ["--split", "test", "--dialect", "postgres", "--check-results", "--out-dir"]
    result = CliRunner().invoke(app, [*args, str(tmp_path)])
    assert result.exit_code == 0, result.output
    report = CoverageReport.model_validate_json(
        (tmp_path / "grammar_coverage_pg_test.json").read_text()
    )
    assert report.dataset == "bird (PostgreSQL)"
    assert "dialect=postgres" in report.options
    assert report.coverage("bird") >= 0.95
    assert all(c.same_result is not False for c in report.cases)
    assert "## Failures by category" in (tmp_path / "grammar_coverage_pg_test.md").read_text()


@pytest.mark.postgres
def test_postgres_result_check_compares_row_multisets(
    pg_shop: psycopg.Connection[tuple[object, ...]],
) -> None:
    # The shop database keeps its tables in `public`, which plays the db_id's schema here.
    check = postgres_results(pg_shop)
    assert check("public", "SELECT name FROM customers", "SELECT T1.name FROM customers AS T1")
    assert check("public", "SELECT name FROM customers", "SELECT city FROM customers") is False
    assert check("public", "SELECT nope FROM customers", "SELECT name FROM customers") is None
    assert check("public", "SELECT name FROM customers", "SELECT nope FROM customers") is False
    queries = [
        GoldQuery(1, "public", "bird", "SELECT o.Amount::integer FROM Orders o"),
        GoldQuery(2, "public", "bird", "SELECT RANK() OVER (ORDER BY id) FROM customers"),
    ]
    cases, _ = measure_coverage(queries, lambda _: PG_SHOP, options=pg_options(), same_result=check)
    assert cases[0].covered and cases[0].same_result is True
    assert cases[1].category == "window function" and cases[1].same_result is True


def test_postgres_misses_are_named_by_construct() -> None:
    queries = [
        GoldQuery(1, "shop", "bird", "SELECT DISTINCT ON (city) name FROM customers"),
        GoldQuery(2, "shop", "bird", "SELECT STRING_AGG(name, ',') FROM customers"),
        GoldQuery(3, "shop", "bird", "SELECT CAST(id AS BIGINT) FROM customers"),
        GoldQuery(4, "shop", "bird", "SELECT name FROM customers ORDER BY name NULLS LAST"),
    ]
    cases, _ = measure_coverage(queries, lambda _: PG_SHOP, options=pg_options())
    assert [c.category for c in cases] == [
        "DISTINCT ON",
        "function not in allowlist: STRING_AGG",
        "cast type not in grammar: BIGINT",
        None,
    ]
    assert cases[3].covered
    sqlite = GrammarOptions(dialect=Engine.SQLITE)
    (case,) = measure_coverage(queries[3:], lambda _: PG_SHOP, options=sqlite)[0]
    assert case.category == "NULLS FIRST/LAST"


@pytest.mark.postgres
def test_every_postgres_minidev_grammar_fits(pg_bird: Settings) -> None:
    from text2sql.catalog.schema import introspect_postgres
    from text2sql.data.bird import minidev_db_ids
    from text2sql.data.postgres import BIRD_DATABASE, admin_conninfo

    conninfo = admin_conninfo(pg_bird, BIRD_DATABASE)
    for db_id in minidev_db_ids():
        schema = introspect_postgres(conninfo, db_id, db_id)
        for options in (pg_options(), pg_options(QueryMode.PRODUCTION, allow_abstain=True)):
            assert build_grammar(schema, options).size.fits_api_budget, db_id
