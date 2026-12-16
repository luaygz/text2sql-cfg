"""Planner statistics that are the same on every load (ADR-023).

`ANALYZE` samples 300 x `default_statistics_target` rows. With the default target (100) the
sample is random for any table over 30,000 rows, so two loads of the same dump get different
statistics, can get different plans, and a `LIMIT` without `ORDER BY` (which some BIRD gold
uses) can then return different rows. A target of 10,000 samples 3,000,000 rows, more than the
largest table holds (1,056,320), so the sample is the whole table and the statistics are exact.
Autovacuum is off on these read-only tables, so a later auto-analyze cannot replace them.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Final

import psycopg
from psycopg import sql

STATISTICS_TARGET: Final = 10_000


def freeze_statistics(conn: psycopg.Connection, schemas: Iterable[str]) -> None:
    """Exact statistics for every table of `schemas`; `conn` is a superuser connection."""
    names = list(schemas)
    tables = conn.execute(
        "SELECT schemaname, tablename FROM pg_tables WHERE schemaname = ANY(%s)", (names,)
    ).fetchall()
    largest = 0
    for schema, table in tables:
        target = sql.Identifier(schema, table)
        conn.execute(
            sql.SQL(
                "ALTER TABLE {} SET (autovacuum_enabled = false, toast.autovacuum_enabled = false)"
            ).format(target)
        )
        row = conn.execute(sql.SQL("SELECT count(*) FROM {}").format(target)).fetchone()
        largest = max(largest, int(row[0]) if row else 0)
    if largest > 300 * STATISTICS_TARGET:
        raise ValueError(f"a table has {largest} rows; raise STATISTICS_TARGET to sample it all")
    conn.execute(
        sql.SQL("SET default_statistics_target = {}").format(sql.Literal(STATISTICS_TARGET))
    )
    for schema, table in tables:
        conn.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(schema, table)))
