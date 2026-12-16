"""PostgreSQL copies of the evaluation databases (ADR-021).

Two databases on the server `compose.yaml` starts:

- `bird_minidev`: BIRD Mini-Dev's official PostgreSQL dump (`MINIDEV_postgresql/BIRD_dev.sql`
  in the pinned `minidev.zip`), one schema per BIRD `db_id`.
- `saas_crm`: the seeded SaaS CRM ported from SQLite, schema `crm`, with row-level security.

Model SQL only ever runs as `READER_ROLE` (ADR-022); the superuser in `Settings` loads data.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from psycopg.conninfo import make_conninfo

from text2sql.config import Settings

BIRD_DATABASE: Final = "bird_minidev"
SAAS_DATABASE: Final = "saas_crm"
SAAS_SCHEMA: Final = "crm"
APP_SCHEMA: Final = "app"
"""Holds the SECURITY DEFINER functions the RLS policies read the session's tenant through."""
OWNER_ROLE: Final = "t2sql_owner"
"""Owns every table; NOLOGIN, so nothing connects as the owner."""
READER_ROLE: Final = "t2sql_reader"
"""The only role that runs model SQL: SELECT on allowed relations, read-only, no RLS bypass."""
TENANT_SETTING: Final = "app.tenant_id"
USER_SETTING: Final = "app.user_id"


@dataclass(frozen=True, slots=True)
class PgTarget:
    """One logical database: a PostgreSQL database and the schema `search_path` is pinned to."""

    database: str
    schema: str


def bird_target(db_id: str) -> PgTarget:
    return PgTarget(BIRD_DATABASE, db_id)


SAAS_TARGET: Final = PgTarget(SAAS_DATABASE, SAAS_SCHEMA)


def admin_conninfo(settings: Settings, database: str = "postgres") -> str:
    return make_conninfo(
        host=settings.pg_host,
        port=settings.pg_port,
        user=settings.pg_admin_user,
        password=settings.pg_admin_password.get_secret_value(),
        dbname=database,
        application_name="text2sql-admin",
    )


def reader_conninfo(settings: Settings, database: str) -> str:
    return make_conninfo(
        host=settings.pg_host,
        port=settings.pg_port,
        user=READER_ROLE,
        password=settings.pg_reader_password.get_secret_value(),
        dbname=database,
        application_name="text2sql-reader",
    )
