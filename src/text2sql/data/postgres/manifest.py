"""Checksums of the loaded PostgreSQL tables, compared with the committed manifest.

Each table's fingerprint is its row count and the MD5 of its rows' text forms, sorted, under fixed
output settings (UTC, ISO dates, shortest round-trip floats), so it does not depend on physical
row order or on the host. `make data-pg` fails if a load does not reproduce
`data/postgres/manifest.json`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Final

import psycopg
from psycopg import sql

from text2sql.config import REPO_ROOT

MANIFEST_PATH: Final = REPO_ROOT / "data" / "postgres" / "manifest.json"
_SESSION: Final = (
    "SET TimeZone = 'UTC'",
    "SET DateStyle = 'ISO, MDY'",
    "SET IntervalStyle = 'postgres'",
    "SET extra_float_digits = 1",
    "SET bytea_output = 'hex'",
)

type Manifest = dict[str, dict[str, dict[str, int | str]]]
"""database -> "schema.table" -> {"rows": n, "md5": hex}."""


def fingerprint(conninfo: str, schemas: list[str]) -> dict[str, dict[str, int | str]]:
    with psycopg.connect(conninfo) as conn:
        for statement in _SESSION:
            conn.execute(sql.SQL(statement))
        tables = conn.execute(
            "SELECT schemaname, tablename FROM pg_tables WHERE schemaname = ANY(%s) "
            "ORDER BY schemaname, tablename",
            (schemas,),
        ).fetchall()
        result: dict[str, dict[str, int | str]] = {}
        for schema, table in tables:
            row = conn.execute(
                sql.SQL(
                    "SELECT count(*), md5(coalesce(string_agg(h, '' ORDER BY h), '')) "
                    "FROM (SELECT md5(t::text) AS h FROM {} AS t) AS s"
                ).format(sql.Identifier(schema, table))
            ).fetchone()
            assert row is not None
            result[f"{schema}.{table}"] = {"rows": int(row[0]), "md5": str(row[1])}
        return result


def load_manifest(path: Path = MANIFEST_PATH) -> Manifest:
    data: Manifest = json.loads(path.read_text(encoding="utf-8"))
    return data


def write_manifest(manifest: Manifest, path: Path = MANIFEST_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def compare(
    expected: dict[str, dict[str, int | str]], actual: dict[str, dict[str, int | str]]
) -> list[str]:
    """Human-readable differences; empty when the database matches the manifest."""
    problems = [f"missing {name}" for name in sorted(expected.keys() - actual.keys())]
    problems += [f"unexpected {name}" for name in sorted(actual.keys() - expected.keys())]
    problems += [
        f"{name}: expected {expected[name]}, got {actual[name]}"
        for name in sorted(expected.keys() & actual.keys())
        if expected[name] != actual[name]
    ]
    return problems
