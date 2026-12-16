"""Roles, privileges and row-level security of the PostgreSQL databases (ADR-022).

Everything here runs as the superuser and is idempotent. The reader role gets only what model
SQL needs: CONNECT, USAGE on its schemas, SELECT on allowed relations (column-level for tables
with hidden columns), and EXECUTE on the functions the grammar can emit. PUBLIC loses the
privileges PostgreSQL grants it by default that this role does not need: database CONNECT and
TEMP, the `public` schema, catalog reads, and functions that sleep, read files, take locks, use
large objects, read or change settings, or signal other backends.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import psycopg
from psycopg import sql

from text2sql.data.postgres import (
    APP_SCHEMA,
    OWNER_ROLE,
    READER_ROLE,
    TENANT_SETTING,
    USER_SETTING,
)

ROLE_SETTINGS: Mapping[str, str] = {
    "default_transaction_read_only": "on",
    "statement_timeout": "2s",
    "idle_in_transaction_session_timeout": "5s",
    "lock_timeout": "500ms",
    "work_mem": "16MB",
    "temp_file_limit": "64MB",
    "TimeZone": "UTC",
    "DateStyle": "ISO, MDY",
    "IntervalStyle": "postgres",
    "extra_float_digits": "1",
    "jit": "off",
    "max_parallel_workers_per_gather": "0",
    "synchronize_seqscans": "off",
    "search_path": "''",
}
"""Defaults for every session of the reader role. The executor also sets the time limit, the
time zone and `search_path` per transaction; these hold if it ever forgets. `search_path` is
empty so that nothing resolves until the executor pins it to the request's schema. No parallel
plans and no synchronized scans: which row a LIMIT without ORDER BY returns must not depend on
timing (ADR-023)."""

DENIED_FUNCTION_PATTERN = (
    r"^(pg_sleep.*|set_config|current_setting|pg_read_.*|pg_ls_.*|pg_stat_file|lo_.*|lo|loread"
    r"|lowrite|pg_terminate_backend|pg_cancel_backend|pg_reload_conf|pg_rotate_logfile"
    r"|pg_signal_backend|pg_advisory_.*|pg_try_advisory_.*|txid_.*|pg_current_xact_id.*"
    r"|pg_notify|pg_listening_channels|dblink.*|pg_file_.*|pg_logdir_ls|pg_promote"
    r"|pg_create_.*|pg_drop_.*|pg_replication_.*|pg_logical_.*|pg_switch_wal|pg_backup_.*"
    r"|pg_log_backend_memory_contexts|pg_import_system_collations|query_to_xml.*"
    r"|table_to_xml.*|cursor_to_xml.*|database_to_xml.*|schema_to_xml.*)$"
)
"""Functions whose EXECUTE is revoked from PUBLIC in every database (ADR-022). The grammar and
validator never emit any of them; this is the executor's own layer. `query_to_xml` and friends
run arbitrary SQL from a string."""


def ensure_roles(conn: psycopg.Connection, reader_password: str) -> None:
    """Create the owner and reader roles if missing; reset their attributes and settings."""
    attrs = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS"
    for role, login in ((OWNER_ROLE, False), (READER_ROLE, True)):
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        verb = "ALTER" if exists else "CREATE"
        conn.execute(
            sql.SQL("{} ROLE {} {} {}").format(
                sql.SQL(verb),
                sql.Identifier(role),
                sql.SQL("LOGIN CONNECTION LIMIT 40" if login else "NOLOGIN"),
                sql.SQL(attrs),
            )
        )
    conn.execute(
        sql.SQL("ALTER ROLE {} PASSWORD {}").format(
            sql.Identifier(READER_ROLE), sql.Literal(reader_password)
        )
    )
    for name, value in ROLE_SETTINGS.items():
        conn.execute(
            sql.SQL("ALTER ROLE {} SET {} = {}").format(
                sql.Identifier(READER_ROLE),
                sql.Identifier(name),
                sql.SQL(value) if value == "''" else sql.Literal(value),
            )
        )


def create_database(conn: psycopg.Connection, name: str) -> None:
    """A UTF-8 database with the builtin C.UTF-8 locale: code-point order like SQLite's BINARY
    collation, and the same on every host because it does not depend on the OS's libc."""
    conn.execute(
        sql.SQL(
            "CREATE DATABASE {} OWNER {} TEMPLATE template0 ENCODING 'UTF8' "
            "LOCALE_PROVIDER builtin BUILTIN_LOCALE 'C.UTF-8'"
        ).format(sql.Identifier(name), sql.Identifier(OWNER_ROLE))
    )


def harden_database(
    conn: psycopg.Connection, database: str, schemas: Iterable[str], *, search_path: str | None
) -> None:
    """Revoke PUBLIC's defaults in `database` and grant the reader USAGE on `schemas`.

    `conn` must be a superuser connection to `database`. Table grants are separate
    (`grant_tables`), because the SaaS tables are granted column by column.
    """
    db = sql.Identifier(database)
    reader = sql.Identifier(READER_ROLE)
    conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(db))
    conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db, reader))
    conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
    conn.execute("REVOKE ALL ON ALL TABLES IN SCHEMA pg_catalog FROM PUBLIC")
    conn.execute("REVOKE ALL ON ALL TABLES IN SCHEMA information_schema FROM PUBLIC")
    conn.execute("REVOKE USAGE ON SCHEMA information_schema FROM PUBLIC")
    conn.execute(
        sql.SQL(
            """
            DO $$
            DECLARE f regprocedure;
            BEGIN
              FOR f IN SELECT p.oid::regprocedure FROM pg_proc p
                       WHERE p.pronamespace = 'pg_catalog'::regnamespace AND p.proname ~ {}
              LOOP
                EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', f);
              END LOOP;
            END $$
            """
        ).format(sql.Literal(DENIED_FUNCTION_PATTERN))
    )
    for schema in schemas:
        conn.execute(
            sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(schema), reader)
        )
    if search_path is not None:
        conn.execute(
            sql.SQL("ALTER ROLE {} IN DATABASE {} SET search_path = {}").format(
                reader, db, sql.Identifier(search_path)
            )
        )


def grant_tables(
    conn: psycopg.Connection, schema: str, columns: Mapping[str, Iterable[str] | None]
) -> None:
    """SELECT on each table of `schema`: every column (None) or only the listed ones."""
    reader = sql.Identifier(READER_ROLE)
    for table, cols in columns.items():
        target = sql.Identifier(schema, table)
        conn.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(target))
        if cols is None:
            conn.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(target, reader))
        else:
            conn.execute(
                sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(
                    sql.SQL(", ").join(map(sql.Identifier, cols)), target, reader
                )
            )


def install_rls(
    conn: psycopg.Connection,
    schema: str,
    *,
    tenant_tables: Iterable[str],
    owner_tables: Iterable[str],
    tenant_column: str,
    owner_column: str,
) -> None:
    """Row-level security as an enforcement independent of the AST rewrite (ADR-022).

    The server sets `app.tenant_id` (and `app.user_id` in user mode) with SET LOCAL from the
    session; the policies read them through SECURITY DEFINER functions, so the reader role needs
    EXECUTE on neither `current_setting` nor `set_config`. An unset or empty setting reads as
    NULL and matches no row. FORCE makes the policies apply to the table owner too; the reader
    is not the owner and has no BYPASSRLS.
    """
    app = sql.Identifier(APP_SCHEMA)
    conn.execute(
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION {}").format(
            app, sql.Identifier(OWNER_ROLE)
        )
    )
    conn.execute(sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(app))
    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(app, sql.Identifier(READER_ROLE)))
    for function, setting in (("tenant_id", TENANT_SETTING), ("user_id", USER_SETTING)):
        name = sql.Identifier(APP_SCHEMA, function)
        conn.execute(
            sql.SQL(
                "CREATE OR REPLACE FUNCTION {}() RETURNS bigint LANGUAGE sql STABLE "
                "SECURITY DEFINER SET search_path = pg_catalog AS "
                "$f$ SELECT NULLIF(pg_catalog.current_setting({}, true), '')::bigint $f$"
            ).format(name, sql.Literal(setting))
        )
        conn.execute(
            sql.SQL("ALTER FUNCTION {}() OWNER TO {}").format(name, sql.Identifier(OWNER_ROLE))
        )
        conn.execute(sql.SQL("REVOKE ALL ON FUNCTION {}() FROM PUBLIC").format(name))
        conn.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION {}() TO {}").format(
                name, sql.Identifier(READER_ROLE)
            )
        )
    # The definer functions run as the owner, which needs the setting reader PUBLIC lost.
    conn.execute(
        sql.SQL("GRANT EXECUTE ON FUNCTION pg_catalog.current_setting(text, boolean) TO {}").format(
            sql.Identifier(OWNER_ROLE)
        )
    )
    # Each function call is wrapped in a scalar subquery, so it runs once per query as an
    # InitPlan instead of once per row; with a plain call the correlated SaaS gold queries ran
    # 6x slower (ADR-022).
    tenant = sql.SQL("(SELECT {}())").format(sql.Identifier(APP_SCHEMA, "tenant_id"))
    user = sql.SQL("(SELECT {}())").format(sql.Identifier(APP_SCHEMA, "user_id"))
    owners = set(owner_tables)
    for table in tenant_tables:
        target = sql.Identifier(schema, table)
        condition = sql.SQL("{} = {}").format(sql.Identifier(tenant_column), tenant)
        if table in owners:
            condition = sql.SQL("{} AND ({} IS NULL OR {} = {})").format(
                condition, user, sql.Identifier(owner_column), user
            )
        conn.execute(sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(target))
        conn.execute(sql.SQL("ALTER TABLE {} FORCE ROW LEVEL SECURITY").format(target))
        conn.execute(sql.SQL("DROP POLICY IF EXISTS tenant_isolation ON {}").format(target))
        conn.execute(
            sql.SQL(
                "CREATE POLICY tenant_isolation ON {} AS PERMISSIVE FOR SELECT TO {} USING ({})"
            ).format(target, sql.Identifier(READER_ROLE), condition)
        )
