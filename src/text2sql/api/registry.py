"""The databases the API serves: a registry of entries, each naming its engine.

An entry says what a database is (engine, catalog family, mode, location); a loader per engine
turns it into the `DatabaseResources` the pipeline runs on. Serving another engine means adding
its loader to `LOADERS` and listing its databases, nothing else in the API changes.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from text2sql.catalog import catalog_path
from text2sql.config import Engine as EngineKind
from text2sql.config import QueryMode
from text2sql.data.bird import bird_db_path, minidev_db_ids
from text2sql.data.saas import DEFAULT_DB_PATH, SAAS_DB_ID
from text2sql.pipeline import DatabaseResources, Dataset

Engine = Literal["sqlite", "postgres"]
POSTGRES_SUFFIX = "_pg"
"""Public names of PostgreSQL copies: `saas_crm_pg`, `formula_1_pg`."""


@dataclass(frozen=True, slots=True)
class DatabaseEntry:
    name: str
    """Public name: the db_id, plus `_pg` for a PostgreSQL copy."""
    db_id: str
    """Catalog and pipeline id (`data/catalog/[postgres/]<db_id>.json`)."""
    engine: Engine
    dataset: Dataset
    """Catalog family: decides the scope policy (SaaS) or none (BIRD)."""
    mode: QueryMode
    location: Path
    """The SQLite file (on PostgreSQL, the SaaS schema is still read from it)."""
    description: str

    @property
    def tenant_scoped(self) -> bool:
        return self.mode is QueryMode.TENANT

    @property
    def engine_kind(self) -> EngineKind:
        return EngineKind(self.engine)


type ResourceLoader = Callable[[DatabaseEntry], DatabaseResources]


def _load(entry: DatabaseEntry) -> DatabaseResources:
    return DatabaseResources.load(
        entry.db_id,
        dataset=entry.dataset,
        mode=entry.mode,
        db_path=entry.location,
        engine=entry.engine_kind,
    )


LOADERS: Mapping[Engine, ResourceLoader] = MappingProxyType({"sqlite": _load, "postgres": _load})


class DatabaseRegistry:
    def __init__(self, entries: Iterable[DatabaseEntry]) -> None:
        self._entries = {e.name: e for e in entries}

    def all(self) -> tuple[DatabaseEntry, ...]:
        return tuple(self._entries.values())

    def get(self, name: str) -> DatabaseEntry | None:
        return self._entries.get(name)

    def only(self, names: Iterable[str]) -> DatabaseRegistry:
        """The named entries alone; ValueError names any that are not in the registry."""
        wanted = list(names)
        missing = sorted(set(wanted) - self._entries.keys())
        if missing:
            raise ValueError(f"unknown databases {missing}; available: {sorted(self._entries)}")
        return DatabaseRegistry(self._entries[name] for name in wanted)


def discover_databases() -> DatabaseRegistry:
    """The SaaS CRM (tenant mode) and every BIRD Mini-Dev database with a catalog and a file,
    each followed by its PostgreSQL copy once `make catalog-pg` has built that catalog.

    BIRD databases are served in production mode, not benchmark mode: LIMIT is required and
    bounded, as for any caller who is not an evaluation run.
    """
    entries: list[DatabaseEntry] = []
    if catalog_path(SAAS_DB_ID).is_file() and DEFAULT_DB_PATH.is_file():
        entries.append(
            DatabaseEntry(
                name=SAAS_DB_ID,
                db_id=SAAS_DB_ID,
                engine="sqlite",
                dataset="saas",
                mode=QueryMode.TENANT,
                location=DEFAULT_DB_PATH,
                description="Multi-tenant SaaS CRM (synthetic). Every query sees only the "
                "caller's tenant.",
            )
        )
    try:
        bird_ids = minidev_db_ids()
    except FileNotFoundError:
        bird_ids = ()
    for db_id in bird_ids:
        if not catalog_path(db_id).is_file():
            continue
        try:
            location = bird_db_path(db_id)
        except FileNotFoundError:
            continue
        entries.append(
            DatabaseEntry(
                name=db_id,
                db_id=db_id,
                engine="sqlite",
                dataset="bird",
                mode=QueryMode.PRODUCTION,
                location=location,
                description=f"BIRD Mini-Dev database {db_id} (single tenant, read-only).",
            )
        )
    with_postgres: list[DatabaseEntry] = []
    for entry in entries:
        with_postgres.append(entry)
        if catalog_path(entry.db_id, engine=EngineKind.POSTGRES).is_file():
            with_postgres.append(
                replace(
                    entry,
                    name=entry.db_id + POSTGRES_SUFFIX,
                    engine="postgres",
                    description=f"{entry.description.rstrip('.')}. PostgreSQL copy.",
                )
            )
    return DatabaseRegistry(with_postgres)
