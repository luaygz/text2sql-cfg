"""PostgreSQL catalogs (ADR-021): `data/catalog/postgres/<db_id>.json`.

Tables, columns, types and NOT NULL come from the server (`introspect_postgres`), statistics and
samples from one read-only scan per table on the server, with values converted by `to_cell`, the
conversion scoring uses. Everything a person or a model wrote about the data is copied from the
SQLite catalog of the same database, matched case-insensitively: table and column descriptions,
value notes and the LLM one-liners, so no LLM call is made. BIRD's PostgreSQL dump declares
fewer keys than the SQLite files, so keys declared in either place are kept, and each one taken
from SQLite is listed in `warnings`.
Tables keep the SQLite catalog's order, so the two prompts differ only where the engines do:
identifier spelling, type names and samples.

Tables above `ProfileOptions.max_rows` are profiled on `TABLESAMPLE BERNOULLI ... REPEATABLE (0)`,
which returns the same rows on every run while the table is unchanged. As in SQLite catalogs,
tenant-scoped tables get a row count and nothing else.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, Any

import psycopg
from psycopg import sql

from text2sql.catalog.model import Catalog, CatalogColumn, CatalogTable
from text2sql.catalog.profile import (
    DEFAULT_PROFILE_OPTIONS,
    ColumnStats,
    ProfileOptions,
    TableProfile,
    column_stats,
)
from text2sql.catalog.schema import Column, DatabaseSchema, ForeignKey, Table, introspect_postgres
from text2sql.config import Engine

if TYPE_CHECKING:
    from text2sql.data.postgres import PgTarget
    from text2sql.safety.policy import ScopePolicy

_FETCH_ROWS = 2_000
_SAMPLE_SEED = 0


def build_pg_catalog(
    conninfo: str,
    target: PgTarget,
    db_id: str,
    *,
    base: Catalog,
    policy: ScopePolicy | None = None,
    options: ProfileOptions = DEFAULT_PROFILE_OPTIONS,
) -> Catalog:
    """Catalog of `target` (a superuser or owner connection: introspection reads the system
    catalogs and tenant tables are counted across tenants), described from `base`."""
    schema = introspect_postgres(conninfo, target.schema, db_id)
    withheld: frozenset[str] = frozenset()
    if policy is not None:
        schema = policy.visible_schema(schema)
        withheld = frozenset(t.lower() for t in policy.tenant_tables | policy.owner_tables)
    schema, warnings = _with_sqlite_keys(_in_base_order(schema, base), base)
    with psycopg.connect(conninfo) as conn:
        conn.read_only = True
        tables = tuple(
            _catalog_table(conn, target, t, base, options, withhold=t.name.lower() in withheld)
            for t in schema
        )
    return Catalog(
        engine=Engine.POSTGRES,
        db_id=db_id,
        tables=tables,
        foreign_keys=schema.foreign_keys,
        llm_model=base.llm_model,
        warnings=(*base.warnings, *warnings, *_unmatched(schema, base)),
    )


def profile_pg_table(
    conn: psycopg.Connection[Any],
    schema: str,
    table: Table,
    options: ProfileOptions = DEFAULT_PROFILE_OPTIONS,
) -> TableProfile:
    """One scan of `schema.table` (a repeatable Bernoulli sample above `options.max_rows`)."""
    row_count = _count_rows(conn, schema, table.name)
    query = sql.SQL("SELECT {} FROM {}").format(
        sql.SQL(", ").join(sql.Identifier(c.name) for c in table.columns),
        sql.Identifier(schema, table.name),
    )
    if row_count > options.max_rows:
        percent = round(100 * options.max_rows / row_count, 6)
        query += sql.SQL(" TABLESAMPLE BERNOULLI ({}) REPEATABLE ({})").format(
            sql.Literal(percent), sql.Literal(_SAMPLE_SEED)
        )
    from text2sql.execution.postgres import to_cell

    counters: list[Counter[Any]] = [Counter() for _ in table.columns]
    profiled = 0
    with conn.cursor(name="catalog_profile") as cursor:
        cursor.execute(query)
        while chunk := cursor.fetchmany(_FETCH_ROWS):
            profiled += len(chunk)
            for counter, values in zip(counters, zip(*chunk, strict=True), strict=True):
                counter.update(to_cell(v) for v in values)
    return TableProfile(
        row_count=row_count,
        profiled_rows=profiled,
        columns=column_stats(table, counters, profiled, options),
    )


def _count_rows(conn: psycopg.Connection[Any], schema: str, table: str) -> int:
    query = sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(schema, table))
    row = conn.execute(query).fetchone()
    return 0 if row is None else int(row[0])


def _catalog_table(
    conn: psycopg.Connection[Any],
    target: PgTarget,
    table: Table,
    base: Catalog,
    options: ProfileOptions,
    *,
    withhold: bool,
) -> CatalogTable:
    stats: Mapping[str, ColumnStats] = {}
    if withhold:
        row_count = profiled_rows = _count_rows(conn, target.schema, table.name)
    else:
        profile = profile_pg_table(conn, target.schema, table, options)
        row_count, profiled_rows, stats = profile.row_count, profile.profiled_rows, profile.columns
    described = base.table(table.name)
    return CatalogTable(
        name=table.name,
        description=None if described is None else described.description,
        row_count=row_count,
        profiled_rows=profiled_rows,
        samples_withheld=withhold,
        columns=tuple(_catalog_column(c, described, stats.get(c.name)) for c in table.columns),
    )


def _catalog_column(
    column: Column, described: CatalogTable | None, stats: ColumnStats | None
) -> CatalogColumn:
    notes = None if described is None else described.column(column.name)
    return CatalogColumn(
        name=column.name,
        type=column.type,
        primary_key=column.primary_key,
        not_null=column.not_null,
        description=None if notes is None else notes.description,
        value_description=None if notes is None else notes.value_description,
        llm_description=None if notes is None else notes.llm_description,
        distinct_count=None if stats is None else stats.distinct_count,
        null_rate=None if stats is None else stats.null_rate,
        samples=() if stats is None else stats.samples,
    )


def _in_base_order(schema: DatabaseSchema, base: Catalog) -> DatabaseSchema:
    position = {t.name.lower(): i for i, t in enumerate(base.tables)}
    tables = sorted(schema.tables, key=lambda t: position.get(t.name.lower(), len(position)))
    return replace(schema, tables=tuple(tables))


def _with_sqlite_keys(schema: DatabaseSchema, base: Catalog) -> tuple[DatabaseSchema, list[str]]:
    """`schema` plus the primary keys and foreign keys only the SQLite catalog declares, mapped to
    PostgreSQL's spelling, and a note for each."""
    notes: list[str] = []
    tables: list[Table] = []
    for table in schema:
        described = base.table(table.name)
        columns = []
        for column in table.columns:
            sqlite = None if described is None else described.column(column.name)
            keyed = sqlite is not None and sqlite.primary_key and not column.primary_key
            if keyed:
                notes.append(f"primary key from the SQLite catalog: {table.name}.{column.name}")
            columns.append(replace(column, primary_key=True) if keyed else column)
        tables.append(replace(table, columns=tuple(columns)))
    merged = replace(schema, tables=tuple(tables))
    keys = {_fk_key(fk) for fk in schema.foreign_keys}
    extra: list[ForeignKey] = []
    for fk in base.foreign_keys:
        mapped = _mapped_fk(fk, merged)
        if mapped is not None and _fk_key(mapped) not in keys:
            keys.add(_fk_key(mapped))
            extra.append(mapped)
            notes.append(
                f"foreign key from the SQLite catalog: {mapped.table}.{mapped.column} -> "
                f"{mapped.ref_table}.{mapped.ref_column}"
            )
    return replace(merged, foreign_keys=(*schema.foreign_keys, *extra)), notes


def _fk_key(fk: ForeignKey) -> tuple[str, str, str, str]:
    return (fk.table.lower(), fk.column.lower(), fk.ref_table.lower(), fk.ref_column.lower())


def _mapped_fk(fk: ForeignKey, schema: DatabaseSchema) -> ForeignKey | None:
    table, ref = schema.table(fk.table), schema.table(fk.ref_table)
    column = None if table is None else table.column(fk.column)
    ref_column = None if ref is None else ref.column(fk.ref_column)
    if table is None or ref is None or column is None or ref_column is None:
        return None
    return ForeignKey(table.name, column.name, ref.name, ref_column.name)


def _unmatched(schema: DatabaseSchema, base: Catalog) -> list[str]:
    """Names on one side only, after case-insensitive matching."""
    out: list[str] = []
    for table in schema:
        described = base.table(table.name)
        if described is None:
            out.append(f"no SQLite catalog entry for table {table.name}")
            continue
        out += [
            f"no SQLite catalog entry for column {table.name}.{c.name}"
            for c in table.columns
            if described.column(c.name) is None
        ]
    for described in base.tables:
        pg_table = schema.table(described.name)
        if pg_table is None:
            out.append(f"SQLite table {described.name} is not in PostgreSQL")
            continue
        out += [
            f"SQLite column {described.name}.{c.name} is not in PostgreSQL"
            for c in described.columns
            if pg_table.column(c.name) is None
        ]
    return out
