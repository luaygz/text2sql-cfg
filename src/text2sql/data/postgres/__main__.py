"""`python -m text2sql.data.postgres load`: what `make data-pg` runs after starting the server.

Loads BIRD Mini-Dev's official PostgreSQL dump and the SaaS port, applies roles, grants and
row-level security, then checks every table against `data/postgres/manifest.json`. Skips a
database whose tables already match the manifest unless `--force`.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

import psycopg
import typer

from text2sql.config import get_settings
from text2sql.data.bird import minidev_db_ids
from text2sql.data.postgres import (
    BIRD_DATABASE,
    SAAS_DATABASE,
    SAAS_SCHEMA,
    admin_conninfo,
)
from text2sql.data.postgres.bird import extract_labels, load_bird
from text2sql.data.postgres.manifest import (
    MANIFEST_PATH,
    Manifest,
    compare,
    fingerprint,
    load_manifest,
    write_manifest,
)
from text2sql.data.postgres.roles import ensure_roles
from text2sql.data.postgres.saas import port_saas, verify_port
from text2sql.data.saas import DEFAULT_DB_PATH

app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)


class Database(StrEnum):
    bird = "bird"
    saas = "saas"


_DATABASES = {Database.bird: BIRD_DATABASE, Database.saas: SAAS_DATABASE}


@app.callback()
def main() -> None:
    """PostgreSQL copies of the evaluation databases (ADR-021)."""


def _schemas(database: str) -> list[str]:
    return sorted(minidev_db_ids()) if database == BIRD_DATABASE else [SAAS_SCHEMA]


def _current(database: str) -> dict[str, dict[str, int | str]] | None:
    settings = get_settings()
    try:
        return fingerprint(admin_conninfo(settings, database), _schemas(database))
    except psycopg.OperationalError:
        return None  # the database does not exist yet


@app.command()
def load(
    force: Annotated[bool, typer.Option(help="Reload even if the tables match.")] = False,
    write: Annotated[
        bool, typer.Option("--write-manifest", help="Record the loaded tables as the manifest.")
    ] = False,
    only: Annotated[
        Database | None, typer.Option(help="Load one database (CI: saas needs no BIRD download).")
    ] = None,
) -> None:
    settings = get_settings()
    with psycopg.connect(admin_conninfo(settings), autocommit=True) as conn:
        ensure_roles(conn, settings.pg_reader_password.get_secret_value())
    databases = [_DATABASES[only]] if only else list(_DATABASES.values())
    if BIRD_DATABASE in databases:
        extract_labels(settings)
    expected: Manifest = load_manifest() if MANIFEST_PATH.is_file() else {}
    actual: Manifest = dict(expected) if write else {}
    for database in databases:
        current = None if force or write else _current(database)
        if current is not None and not compare(expected[database], current):
            typer.echo(f"ok        {database} matches the manifest")
            actual[database] = current
            continue
        if database == BIRD_DATABASE:
            load_bird(settings, typer.echo)
        else:
            port_saas(
                lambda db: admin_conninfo(settings, db),
                DEFAULT_DB_PATH,
                database=SAAS_DATABASE,
                schema=SAAS_SCHEMA,
                rls=True,
            )
            counts = verify_port(
                admin_conninfo(settings, SAAS_DATABASE), DEFAULT_DB_PATH, SAAS_SCHEMA
            )
            typer.echo(f"verified  {SAAS_DATABASE}: {sum(counts.values())} rows equal SQLite's")
        loaded = _current(database)
        assert loaded is not None
        actual[database] = loaded
        if not write:
            problems = compare(expected[database], loaded)
            if problems:
                raise typer.Exit(_fail(database, problems))
            typer.echo(f"verified  {database}: {len(loaded)} tables match the manifest")
    if write:
        write_manifest(actual)
        typer.echo("wrote     data/postgres/manifest.json")


def _fail(database: str, problems: list[str]) -> int:
    typer.echo(f"{database} does not match data/postgres/manifest.json:", err=True)
    for line in problems[:20]:
        typer.echo(f"  {line}", err=True)
    return 1


if __name__ == "__main__":
    app()
