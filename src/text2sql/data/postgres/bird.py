"""Load BIRD Mini-Dev's official PostgreSQL release into `bird_minidev`, one schema per db_id.

The BIRD team ships the 11 Mini-Dev databases for PostgreSQL as one plain-SQL dump with every
table in `public` (`minidev/MINIDEV_postgresql/BIRD_dev.sql`, 1.0 GB) and the 500 questions with
PostgreSQL gold SQL (`minidev/MINIDEV/mini_dev_postgresql.json`), inside the `minidev.zip`
whose SHA-256 `text2sql.data.download` already pins. Table names are unique across the 11
databases, so each table moves into the schema named after the SQLite database that holds it.
The dump is restored unchanged except for its `OWNER TO` lines (the dump's owner role does not
exist here; every table belongs to `t2sql_owner`).
"""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import psycopg
from psycopg import sql

from text2sql.config import Settings
from text2sql.data.bird import bird_db_path, minidev_db_ids
from text2sql.data.download import BIRD_TREES, Log
from text2sql.data.postgres import BIRD_DATABASE, OWNER_ROLE, admin_conninfo
from text2sql.data.postgres.roles import create_database, grant_tables, harden_database
from text2sql.data.postgres.stats import freeze_statistics

DUMP_MEMBER: Final = "minidev/MINIDEV_postgresql/BIRD_dev.sql"
LABELS_MEMBER: Final = "minidev/MINIDEV/mini_dev_postgresql.json"
LABELS_DEST: Final = "bird/mini_dev_postgresql.json"
_OWNER_LINE = re.compile(rb"^ALTER [A-Z ]+ \S+ OWNER TO \S+;\n?$")


def minidev_zip(settings: Settings) -> Path:
    archive = next(t.archive for t in BIRD_TREES if t.archive.dest.endswith("minidev.zip"))
    path = settings.data_dir / archive.dest
    if not path.is_file():
        raise FileNotFoundError(f"{path} is missing; run `make data` first")
    return path


def extract_labels(settings: Settings) -> Path:
    """Copy the official PostgreSQL questions and gold SQL out of the pinned archive."""
    dest = settings.data_dir / LABELS_DEST
    with zipfile.ZipFile(minidev_zip(settings)) as zf:
        dest.write_bytes(zf.read(LABELS_MEMBER))
    return dest


def table_owners() -> dict[str, str]:
    """Lower-cased table name -> the BIRD db_id whose SQLite file holds it."""
    owners: dict[str, str] = {}
    for db_id in minidev_db_ids():
        uri = f"file:{bird_db_path(db_id)}?mode=ro"
        with sqlite3.connect(uri, uri=True) as con:
            for (name,) in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ):
                if name.lower() in owners:
                    raise ValueError(f"table {name} is in {owners[name.lower()]} and {db_id}")
                owners[name.lower()] = db_id
    return owners


def dump_lines(settings: Settings) -> Iterator[bytes]:
    """The dump's lines without `ALTER ... OWNER TO` statements (never inside COPY data)."""
    with zipfile.ZipFile(minidev_zip(settings)) as zf, zf.open(DUMP_MEMBER) as raw:
        in_copy = False
        for line in raw:
            if in_copy:
                in_copy = line not in (b"\\.\n", b"\\.")
            elif line.startswith(b"COPY ") and line.rstrip().endswith(b"FROM stdin;"):
                in_copy = True
            elif _OWNER_LINE.match(line):
                continue
            yield line


def psql_command(settings: Settings, database: str) -> tuple[list[str], dict[str, str]]:
    """A `psql` that reads SQL from stdin: the local client if installed, else the container's."""
    args = ["-X", "-q", "-o", "/dev/null", "-v", "ON_ERROR_STOP=1"]
    args += ["-U", settings.pg_admin_user, "-d", database]
    password = settings.pg_admin_password.get_secret_value()
    if shutil.which("psql"):
        host = ["-h", settings.pg_host, "-p", str(settings.pg_port)]
        return ["psql", *host, *args], {"PGPASSWORD": password}
    return ["docker", "compose", "exec", "-T", "postgres", "psql", *args], {}


def load_bird(settings: Settings, log: Log) -> None:
    """Create `bird_minidev` from the official dump. Replaces an existing copy."""
    with psycopg.connect(admin_conninfo(settings), autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(BIRD_DATABASE))
        )
        create_database(conn, BIRD_DATABASE)
    command, env = psql_command(settings, BIRD_DATABASE)
    log(f"restore   {DUMP_MEMBER} -> {BIRD_DATABASE}")
    with subprocess.Popen(command, stdin=subprocess.PIPE, env={**os.environ, **env}) as proc:
        assert proc.stdin is not None
        try:
            for line in dump_lines(settings):
                proc.stdin.write(line)
        finally:
            proc.stdin.close()
    if proc.returncode != 0:
        raise RuntimeError(f"psql exited with {proc.returncode} while restoring the BIRD dump")
    owners = table_owners()
    with psycopg.connect(admin_conninfo(settings, BIRD_DATABASE), autocommit=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
            )
        ]
        missing = sorted(set(owners) - {t.lower() for t in tables})
        if missing or len(tables) != len(owners):
            raise RuntimeError(f"dump tables differ from the SQLite databases: missing {missing}")
        for db_id in sorted(set(owners.values())):
            conn.execute(
                sql.SQL("CREATE SCHEMA {} AUTHORIZATION {}").format(
                    sql.Identifier(db_id), sql.Identifier(OWNER_ROLE)
                )
            )
        for table in tables:
            target = sql.Identifier("public", table)
            conn.execute(
                sql.SQL("ALTER TABLE {} SET SCHEMA {}").format(
                    target, sql.Identifier(owners[table.lower()])
                )
            )
            conn.execute(
                sql.SQL("ALTER TABLE {} OWNER TO {}").format(
                    sql.Identifier(owners[table.lower()], table), sql.Identifier(OWNER_ROLE)
                )
            )
        schemas = sorted(set(owners.values()))
        harden_database(conn, BIRD_DATABASE, schemas, search_path=None)
        for db_id in schemas:
            grant_tables(conn, db_id, {t: None for t in tables if owners[t.lower()] == db_id})
        freeze_statistics(conn, schemas)
    log(f"loaded    {len(tables)} tables into {len(schemas)} schemas of {BIRD_DATABASE}")
