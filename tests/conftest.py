"""Fixtures shared across test packages."""

from __future__ import annotations

import psycopg
import pytest

from text2sql.config import Settings, get_settings
from text2sql.data.postgres import BIRD_DATABASE, admin_conninfo


@pytest.fixture(scope="session")
def pg_settings() -> Settings:
    """Settings for the PostgreSQL server of compose.yaml; skips when it is unreachable."""
    settings = get_settings()
    try:
        psycopg.connect(admin_conninfo(settings), connect_timeout=3).close()
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL unreachable: {str(exc).splitlines()[0]}")
    return settings


@pytest.fixture(scope="session")
def pg_bird(pg_settings: Settings) -> Settings:
    """`pg_settings` once `bird_minidev` is loaded (`make data-pg`); skips otherwise, as in the
    tests workflow, which loads only the SaaS port."""
    try:
        psycopg.connect(admin_conninfo(pg_settings, BIRD_DATABASE), connect_timeout=3).close()
    except psycopg.OperationalError:
        pytest.skip(f"{BIRD_DATABASE} is not loaded (make data-pg)")
    return pg_settings
