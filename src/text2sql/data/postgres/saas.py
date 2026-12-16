"""Port the seeded SaaS CRM from SQLite to PostgreSQL, tenants and messy values intact.

The port is mechanical: same tables, columns, keys, foreign keys and indexes; INTEGER becomes
bigint, REAL double precision, TEXT text. Values are copied unchanged, including the dates kept
as text in two formats on purpose (data/saas/README.md), so every eval question keeps its
meaning. `verify_port` then compares every row of every table between the two databases.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

import psycopg
from psycopg import sql

from text2sql.catalog.schema import DatabaseSchema, introspect_sqlite
from text2sql.data.postgres import OWNER_ROLE
from text2sql.data.postgres.roles import create_database, grant_tables, harden_database, install_rls
from text2sql.data.postgres.stats import freeze_statistics
from text2sql.data.saas import saas_scope_policy
from text2sql.safety.policy import ScopePolicy

PG_TYPES: Final = {"INTEGER": "bigint", "REAL": "double precision", "TEXT": "text"}
_INDEX = re.compile(r"CREATE INDEX (\w+) ON (\w+) \(([\w, ]+)\)")


def pg_schema_ddl(schema: DatabaseSchema, target_schema: str) -> list[sql.Composed]:
    """CREATE TABLE statements in dependency order (the SQLite file's creation order)."""
    statements: list[sql.Composed] = []
    for table in schema.tables:
        parts: list[sql.Composable] = []
        for column in table.columns:
            pieces = [sql.Identifier(column.name), sql.SQL(PG_TYPES[column.type.upper()])]
            if column.primary_key:
                pieces.append(sql.SQL("PRIMARY KEY"))
            elif column.not_null:
                pieces.append(sql.SQL("NOT NULL"))
            fk = next(
                (
                    f
                    for f in schema.foreign_keys
                    if f.table == table.name and f.column == column.name
                ),
                None,
            )
            if fk is not None:
                pieces.append(
                    sql.SQL("REFERENCES {} ({})").format(
                        sql.Identifier(target_schema, fk.ref_table), sql.Identifier(fk.ref_column)
                    )
                )
            parts.append(sql.SQL(" ").join(pieces))
        statements.append(
            sql.SQL("CREATE TABLE {} ({})").format(
                sql.Identifier(target_schema, table.name), sql.SQL(", ").join(parts)
            )
        )
    return statements


def port_saas(
    admin_conninfo_for: Callable[[str], str],
    sqlite_path: Path,
    *,
    database: str,
    schema: str,
    rls: bool,
) -> None:
    """Create `database` with the SaaS tables in `schema`, copy every row, grant and harden.

    `rls=False` builds the copy the safety suite's rewrite-only mode runs against: identical
    data and grants, no row-level security.
    """
    policy = saas_scope_policy()
    source = introspect_sqlite(sqlite_path)
    with psycopg.connect(admin_conninfo_for("postgres"), autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
        )
        create_database(conn, database)
    with psycopg.connect(admin_conninfo_for(database), autocommit=True) as conn:
        conn.execute(
            sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(
                sql.Identifier(schema), sql.Identifier(OWNER_ROLE)
            )
        )
        for statement in pg_schema_ddl(source, schema):
            conn.execute(statement)
        _copy_rows(conn, sqlite_path, source, schema)
        for name, indexed, columns in _indexes(sqlite_path):
            conn.execute(
                sql.SQL("CREATE INDEX {} ON {} ({})").format(
                    sql.Identifier(name),
                    sql.Identifier(schema, indexed),
                    sql.SQL(", ").join(sql.Identifier(c.strip()) for c in columns.split(",")),
                )
            )
        # SQLite builds a transient index for a join on an unindexed column; PostgreSQL does
        # not, so every foreign-key column gets one. Without them, a correlated subquery SQLite
        # answers in 0.4 s ran past 40 s under row-level security (ADR-021).
        for fk in source.foreign_keys:
            conn.execute(
                sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({})").format(
                    sql.Identifier(f"fk_{fk.table}_{fk.column}"),
                    sql.Identifier(schema, fk.table),
                    sql.Identifier(fk.column),
                )
            )
        for table in source.tables:
            conn.execute(
                sql.SQL("ALTER TABLE {} OWNER TO {}").format(
                    sql.Identifier(schema, table.name), sql.Identifier(OWNER_ROLE)
                )
            )
        harden_database(conn, database, [schema], search_path=schema)
        grant_tables(conn, schema, readable_columns(source, policy))
        if rls:
            install_rls(
                conn,
                schema,
                tenant_tables=sorted(
                    t.name for t in source.tables if policy.is_tenant_scoped(t.name)
                ),
                owner_tables=sorted(
                    t.name for t in source.tables if policy.is_owner_scoped(t.name)
                ),
                tenant_column=policy.tenant_column,
                owner_column=policy.owner_column,
            )
        freeze_statistics(conn, [schema])


def readable_columns(schema: DatabaseSchema, policy: ScopePolicy) -> dict[str, list[str]]:
    """Column-level SELECT grants: everything except hidden columns. The tenant column stays
    readable because guards and policies filter on it; the grammar and validator still never
    let the model name it (ADR-002)."""
    tenant = policy.tenant_column.lower()
    return {
        t.name: [
            c.name
            for c in t.columns
            if c.name.lower() not in policy.hidden_for(t.name) or c.name.lower() == tenant
        ]
        for t in schema.tables
    }


def verify_port(admin_conninfo: str, sqlite_path: Path, schema: str) -> dict[str, int]:
    """Compare every table row by row (as multisets); return the row counts. Raises on any
    difference."""
    source = introspect_sqlite(sqlite_path)
    counts: dict[str, int] = {}
    uri = f"file:{sqlite_path.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as lite, psycopg.connect(admin_conninfo) as pg:
        for table in source.tables:
            names = [c.name for c in table.columns]
            select = "SELECT " + ", ".join(f'"{n}"' for n in names) + f' FROM "{table.name}"'
            expected = Counter(_canonical(r) for r in lite.execute(select))
            pg_select = sql.SQL("SELECT {} FROM {}").format(
                sql.SQL(", ").join(map(sql.Identifier, names)),
                sql.Identifier(schema, table.name),
            )
            actual = Counter(_canonical(r) for r in pg.execute(pg_select))
            if expected != actual:
                raise RuntimeError(f"{table.name}: PostgreSQL rows differ from SQLite")
            counts[table.name] = sum(actual.values())
    return counts


def _copy_rows(
    conn: psycopg.Connection, sqlite_path: Path, source: DatabaseSchema, schema: str
) -> None:
    uri = f"file:{sqlite_path.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as lite:
        for table in source.tables:
            names = [c.name for c in table.columns]
            rows = lite.execute(
                "SELECT " + ", ".join(f'"{n}"' for n in names) + f' FROM "{table.name}"'
            )
            copy = sql.SQL("COPY {} ({}) FROM STDIN").format(
                sql.Identifier(schema, table.name), sql.SQL(", ").join(map(sql.Identifier, names))
            )
            with conn.cursor() as cur, cur.copy(copy) as out:
                for row in rows:
                    out.write_row(row)


def _indexes(sqlite_path: Path) -> list[tuple[str, str, str]]:
    uri = f"file:{sqlite_path.resolve()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as lite:
        found = []
        for (text,) in lite.execute("SELECT sql FROM sqlite_master WHERE type = 'index'"):
            if text is None:
                continue  # automatic index of a PRIMARY KEY / UNIQUE constraint
            match = _INDEX.fullmatch(text.strip())
            if match is None:
                raise ValueError(f"unsupported index definition: {text}")
            found.append((match.group(1), match.group(2), match.group(3)))
        return found


def _canonical(row: Sequence[object]) -> tuple[object, ...]:
    return tuple(_cell(v) for v in row)


def _cell(value: object) -> object:
    if isinstance(value, float):
        return ("f", value) if math.isfinite(value) else ("f", repr(value))
    if isinstance(value, int) and not isinstance(value, bool):
        return ("i", value)
    return value
