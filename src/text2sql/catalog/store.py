"""Catalog files: `data/catalog/<db_id>.json` (SQLite) and `data/catalog/postgres/<db_id>.json`,
rebuilt by `python -m text2sql.catalog build`."""

from __future__ import annotations

from pathlib import Path

from text2sql.catalog.model import Catalog
from text2sql.config import Engine, get_settings


def default_catalog_dir() -> Path:
    return get_settings().data_dir / "catalog"


def catalog_path(
    db_id: str, catalog_dir: Path | None = None, *, engine: Engine = Engine.SQLITE
) -> Path:
    directory = catalog_dir or default_catalog_dir()
    if engine is not Engine.SQLITE:
        directory = directory / engine.value
    return directory / f"{db_id}.json"


def save_catalog(catalog: Catalog, catalog_dir: Path | None = None) -> Path:
    path = catalog_path(catalog.db_id, catalog_dir, engine=catalog.engine)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(catalog.model_dump_json(indent=1) + "\n", encoding="utf-8")
    return path


def load_catalog(
    db_id: str, catalog_dir: Path | None = None, *, engine: Engine = Engine.SQLITE
) -> Catalog:
    """Load a built catalog; raises FileNotFoundError naming the build command if it is missing."""
    path = catalog_path(db_id, catalog_dir, engine=engine)
    if not path.is_file():
        command = "uv run --frozen python -m text2sql.catalog build"
        if engine is not Engine.SQLITE:
            command += f" --engine {engine.value}"
        raise FileNotFoundError(f"{path} not found; build it with `{command}`")
    catalog = Catalog.model_validate_json(path.read_text(encoding="utf-8"))
    if catalog.engine is not engine:
        raise ValueError(f"{path} describes {catalog.engine.value}, not {engine.value}")
    return catalog
