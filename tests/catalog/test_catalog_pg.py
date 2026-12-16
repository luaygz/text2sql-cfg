"""PostgreSQL catalogs: storage, rendering in the catalog's dialect, SQLite parity, and the
builder on a throwaway database."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from text2sql.catalog import Catalog, CatalogColumn, CatalogTable, load_catalog, save_catalog
from text2sql.catalog import render as render_module
from text2sql.catalog.pg import build_pg_catalog
from text2sql.catalog.profile import ProfileOptions
from text2sql.catalog.render import render_matched_values, render_schema
from text2sql.catalog.schema import ForeignKey
from text2sql.catalog.store import catalog_path, default_catalog_dir
from text2sql.config import Engine, Settings
from text2sql.data.postgres import PgTarget, admin_conninfo
from text2sql.safety.policy import ScopePolicy

TMP_DATABASE = "t2sql_tmp_pgeval_catalog"


def small_catalog(engine: Engine = Engine.SQLITE) -> Catalog:
    return Catalog(
        engine=engine,
        db_id="shop",
        tables=(
            CatalogTable(
                name="Customers",
                row_count=1,
                profiled_rows=1,
                columns=(CatalogColumn(name="Full Name", type="TEXT", samples=("Ann",)),),
            ),
        ),
    )


class TestStore:
    def test_sqlite_catalogs_keep_their_file_format(self, tmp_path: Path) -> None:
        path = save_catalog(small_catalog(), tmp_path)
        assert path == tmp_path / "shop.json"
        assert "engine" not in json.loads(path.read_text(encoding="utf-8"))
        assert load_catalog("shop", tmp_path).engine is Engine.SQLITE

    def test_postgres_catalogs_live_in_their_own_directory(self, tmp_path: Path) -> None:
        path = save_catalog(small_catalog(Engine.POSTGRES), tmp_path)
        assert path == tmp_path / "postgres" / "shop.json"
        assert path == catalog_path("shop", tmp_path, engine=Engine.POSTGRES)
        assert json.loads(path.read_text(encoding="utf-8"))["engine"] == "postgres"
        assert load_catalog("shop", tmp_path, engine=Engine.POSTGRES) == small_catalog(
            Engine.POSTGRES
        )

    def test_missing_postgres_catalog_names_its_build_command(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match=r"catalog build --engine postgres"):
            load_catalog("shop", tmp_path, engine=Engine.POSTGRES)

    def test_a_catalog_of_the_wrong_engine_is_refused(self, tmp_path: Path) -> None:
        path = save_catalog(small_catalog(Engine.POSTGRES), tmp_path)
        path.rename(tmp_path / "shop.json")
        with pytest.raises(ValueError, match="describes postgres"):
            load_catalog("shop", tmp_path)


def test_rendering_spells_identifiers_in_the_catalogs_dialect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[str, Engine]] = []

    def spell(name: str, dialect: Engine = Engine.SQLITE) -> str:
        seen.append((name, dialect))
        return f"<{name}>"

    monkeypatch.setattr(render_module, "quote_identifier", spell)
    catalog = small_catalog(Engine.POSTGRES).model_copy(
        update={"foreign_keys": (ForeignKey("Customers", "Full Name", "Customers", "Full Name"),)}
    )
    text = render_schema(catalog, matched_values={("customers", "full name"): ["Ann"]})
    assert "# Table: <Customers>" in text
    assert "<Customers>.<Full Name>=<Customers>.<Full Name>" in text
    assert render_matched_values(catalog, {("customers", "full name"): ["Ann"]}) == (
        "【Matched values】\n<Customers>.<Full Name>: 'Ann'"
    )
    assert {dialect for _, dialect in seen} == {Engine.POSTGRES}


def test_postgres_date_types_get_one_example() -> None:
    column = CatalogColumn(
        name="d", type="timestamp with time zone", samples=("2026-10-16 12:00:00+00:00", "x")
    )
    assert render_module._examples(column) == ["'2026-10-16 12:00:00+00:00'"]


# Digests of five renderings per SQLite catalog (full; no samples; no descriptions; a subset with
# matched values; the matched-values block), computed at the base commit 0218347.
BASE_RENDER_DIGESTS = {
    "california_schools": "387f33be1915f9a26b7163bf89bb06e68944def936e93e35c697937c874d9cb0",
    "card_games": "5244d19272e91b6fabc0336f81e052ef0fb73783fae12f3cfd3231abe492c0d4",
    "codebase_community": "f40638a4c0d3739bc12881b4589c5b986be5007ab1a47c31d7e0b6eaadfc5e9c",
    "debit_card_specializing": "e18c51efcd4fb24ad46cedc07c30eda3f9d12ed6939f9c1bcf69fd451988d9df",
    "european_football_2": "4426638ef101c5a152cd2d5408d5152a7c662c7fcf526402bcb4bc73d4ca83f2",
    "financial": "c8ea2633bd31950234612e6cf38f0546bf82702057b1071e185ab39d39d6d116",
    "formula_1": "3680acbb7abb8bef5aba241f236cb4a345fac53c52c9e217c87cf6d843f7a48b",
    "student_club": "230b892c19919b223b112702f14089f255c7f833cc1695d499023ec70dd9e83b",
    "superhero": "37d6fa43dc98bbea01a21e1089428875e79c866a9050e5febb4c9a0b385d65f6",
    "thrombosis_prediction": "cbbde1a1269d891fbe0bd7401229426b34a24cc951d0fdbcd5bb115d358178f1",
    "toxicology": "7375084d145c03d392be7975b70ce8fec20fdfce7812705432fe927110f4da83",
    "saas_crm": "4319e7a84f99e01a0b86d8489df983900ae97f3d08c735e152cf8ce319202346",
}


@pytest.mark.parametrize("db_id", sorted(BASE_RENDER_DIGESTS))
def test_sqlite_catalogs_render_and_save_exactly_as_before(db_id: str, tmp_path: Path) -> None:
    source = catalog_path(db_id)
    if not source.is_file():
        pytest.skip(f"{source} not built (make catalog)")
    catalog = load_catalog(db_id)
    first = catalog.tables[0]
    subset = catalog.schema().subset({first.name: [first.columns[0].name]})
    matched = {(first.name, first.columns[-1].name): ["x'y", "Z"]}
    text = "\n#\n".join(
        [
            render_schema(catalog),
            render_schema(catalog, samples=False),
            render_schema(catalog, descriptions=False),
            render_schema(catalog, subset=subset, matched_values=matched),
            render_matched_values(catalog, matched),
        ]
    )
    assert hashlib.sha256(text.encode()).hexdigest() == BASE_RENDER_DIGESTS[db_id]
    assert save_catalog(catalog, tmp_path).read_bytes() == source.read_bytes()
    assert source.parent == default_catalog_dir()


@pytest.fixture(scope="module")
def tmp_database(pg_settings: Settings) -> Iterator[str]:
    """A throwaway database: mixed-case quoted names, a missing key, a table to sample."""
    admin = admin_conninfo(pg_settings)
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(TMP_DATABASE)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TMP_DATABASE)))
    conninfo = admin_conninfo(pg_settings, TMP_DATABASE)
    with psycopg.connect(conninfo, autocommit=True) as conn:
        conn.execute(
            """
            CREATE SCHEMA shop;
            CREATE TABLE shop.customers (id bigint PRIMARY KEY, "Full Name" text, joined date,
                                         paid boolean, tenant_id bigint);
            CREATE TABLE shop.orders (order_id bigint, customer_id bigint, amount real,
                                      extra text);
            INSERT INTO shop.customers VALUES (1, 'Ann', DATE '2026-10-16', true, 1),
                                              (2, 'Bob', DATE '2026-10-16', false, 2);
            INSERT INTO shop.orders SELECT g, 1 + g % 2, 0.5, NULL FROM generate_series(1, 500) g;
            """
        )
    yield conninfo
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TMP_DATABASE))
        )


def base_catalog() -> Catalog:
    """The SQLite catalog of the same database: descriptions, keys, a column PG lacks."""
    return Catalog(
        db_id="shop",
        llm_model="gpt-6-luna",
        warnings=("from the SQLite build",),
        foreign_keys=(ForeignKey("Orders", "Customer_ID", "Customers", "ID"),),
        tables=(
            CatalogTable(
                name="Orders",
                description="One row per order.",
                row_count=0,
                profiled_rows=0,
                columns=(
                    CatalogColumn(name="Order_ID", type="INTEGER", primary_key=True),
                    CatalogColumn(name="Customer_ID", type="INTEGER", llm_description="Buyer."),
                    CatalogColumn(name="Amount", type="REAL", value_description="In EUR."),
                    CatalogColumn(name="Gone", type="TEXT"),
                ),
            ),
            CatalogTable(
                name="Customers",
                row_count=0,
                profiled_rows=0,
                columns=(
                    CatalogColumn(name="ID", type="INTEGER", primary_key=True),
                    CatalogColumn(name="full name", type="TEXT", description="Legal name."),
                ),
            ),
        ),
    )


@pytest.mark.postgres
class TestBuildPgCatalog:
    def test_structure_comes_from_postgres_and_words_from_sqlite(self, tmp_database: str) -> None:
        catalog = build_pg_catalog(tmp_database, PgTarget(TMP_DATABASE, "shop"), "shop",
                                   base=base_catalog())  # fmt: skip
        assert catalog.engine is Engine.POSTGRES
        assert catalog.llm_model == "gpt-6-luna"
        assert [t.name for t in catalog.tables] == ["orders", "customers"]  # SQLite order
        orders, customers = catalog.tables
        assert orders.description == "One row per order."
        assert [c.type for c in orders.columns] == ["bigint", "bigint", "real", "text"]
        assert orders.column("customer_id").llm_description == "Buyer."  # type: ignore[union-attr]
        assert orders.column("amount").value_description == "In EUR."  # type: ignore[union-attr]
        assert customers.column("Full Name").description == "Legal name."  # type: ignore[union-attr]
        assert orders.column("order_id").primary_key  # type: ignore[union-attr]
        assert catalog.foreign_keys == (ForeignKey("orders", "customer_id", "customers", "id"),)
        assert catalog.warnings == (
            "from the SQLite build",
            "primary key from the SQLite catalog: orders.order_id",
            "foreign key from the SQLite catalog: orders.customer_id -> customers.id",
            "no SQLite catalog entry for column orders.extra",
            "no SQLite catalog entry for column customers.joined",
            "no SQLite catalog entry for column customers.paid",
            "no SQLite catalog entry for column customers.tenant_id",
            "SQLite column Orders.Gone is not in PostgreSQL",
        )

    def test_samples_are_canonical_cells(self, tmp_database: str) -> None:
        catalog = build_pg_catalog(tmp_database, PgTarget(TMP_DATABASE, "shop"), "shop",
                                   base=base_catalog())  # fmt: skip
        customers = catalog.table("customers")
        assert customers is not None
        assert customers.column("joined").samples == ("2026-10-16",)  # type: ignore[union-attr]
        assert customers.column("paid").samples == (0, 1)  # type: ignore[union-attr]
        extra = catalog.column("orders", "extra")
        assert extra is not None
        assert (extra.null_rate, extra.samples) == (1.0, ())

    def test_large_tables_are_sampled_repeatably(self, tmp_database: str) -> None:
        options = ProfileOptions(max_rows=100)
        target = PgTarget(TMP_DATABASE, "shop")
        first = build_pg_catalog(tmp_database, target, "shop", base=base_catalog(), options=options)
        again = build_pg_catalog(tmp_database, target, "shop", base=base_catalog(), options=options)
        orders = first.table("orders")
        assert orders is not None
        assert orders.row_count == 500
        assert 0 < orders.profiled_rows < 500
        assert first == again

    def test_tenant_tables_are_counted_only(self, tmp_database: str) -> None:
        policy = ScopePolicy(tenant_tables=frozenset({"customers"}))
        catalog = build_pg_catalog(tmp_database, PgTarget(TMP_DATABASE, "shop"), "shop",
                                   base=base_catalog(), policy=policy)  # fmt: skip
        customers = catalog.table("customers")
        assert customers is not None
        assert customers.samples_withheld
        assert customers.row_count == 2
        assert all(c.samples == () and c.null_rate is None for c in customers.columns)
        assert customers.column("tenant_id") is None
