"""PostgreSQL databases for the safety tests: the loaded SaaS database (row-level security on)
and a throwaway copy without row-level security for the rewrite-only checks."""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

from text2sql.catalog.schema import DatabaseSchema, introspect_postgres
from text2sql.config import Settings
from text2sql.data.postgres import (
    SAAS_DATABASE,
    SAAS_SCHEMA,
    SAAS_TARGET,
    PgTarget,
    admin_conninfo,
    reader_conninfo,
)
from text2sql.data.postgres.saas import port_saas
from text2sql.data.saas.generate import generate_database

TMP_PREFIX = "t2sql_tmp_pgsafety_"


@dataclass(frozen=True, slots=True)
class PgDatabase:
    settings: Settings
    target: PgTarget
    schema: DatabaseSchema
    """The full schema with stored names (read through the admin role, as the reader cannot)."""

    def reader(self) -> str:
        return reader_conninfo(self.settings, self.target.database)


def rls_database(settings: Settings) -> PgDatabase:
    schema = introspect_postgres(admin_conninfo(settings, SAAS_DATABASE), SAAS_SCHEMA, "saas_crm")
    return PgDatabase(settings, SAAS_TARGET, schema)


def rewrite_database(settings: Settings, directory: Path) -> Iterator[PgDatabase]:
    """Port a freshly generated SaaS database without row-level security; drop it afterwards."""
    source = directory / "crm.sqlite"
    generate_database(source)
    name = f"{TMP_PREFIX}{os.getpid()}"
    port_saas(
        lambda db: admin_conninfo(settings, db),
        source,
        database=name,
        schema=SAAS_SCHEMA,
        rls=False,
    )
    try:
        schema = introspect_postgres(admin_conninfo(settings, name), SAAS_SCHEMA, "saas_crm")
        yield PgDatabase(settings, PgTarget(name, SAAS_SCHEMA), schema)
    finally:
        with psycopg.connect(admin_conninfo(settings), autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
