"""What the API runs: the real pipeline over the registry's databases, and the schema view.

The API adds no safety logic of its own. Questions go to `Pipeline.run` with the caller's
`ScopeContext`, so grammar, validator, scoping and the sandboxed executor apply exactly as they
do for the CLI and the evaluation runs.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Protocol

from text2sql.api.models import (
    ColumnInfo,
    ForeignKeyInfo,
    ResultLimits,
    SchemaResponse,
    TableInfo,
)
from text2sql.api.registry import LOADERS, DatabaseEntry, Engine, ResourceLoader
from text2sql.catalog import Catalog
from text2sql.catalog.schema import DatabaseSchema
from text2sql.config import PipelineConfig, QueryMode, Settings
from text2sql.execution.sandbox import CELL_OVERHEAD
from text2sql.llm import LLMClient
from text2sql.pipeline import MODE_LIMITS, Answer, DatabaseResources, Pipeline, Request
from text2sql.pipeline.answer import PREVIEW_ROWS
from text2sql.pipeline.resources import execution_limits
from text2sql.safety import ScopeContext


class Backend(Protocol):
    async def schema(self, entry: DatabaseEntry) -> SchemaResponse: ...
    async def ask(
        self, entry: DatabaseEntry, question: str, scope: ScopeContext | None
    ) -> Answer: ...
    def close(self) -> None: ...


def result_limits(mode: QueryMode) -> ResultLimits:
    """The caps behind an answer's preview in `mode`, as the pipeline and executor apply them."""
    return ResultLimits(
        preview_rows=PREVIEW_ROWS,
        max_rows=MODE_LIMITS[mode].max_rows,
        max_result_bytes=execution_limits(mode).max_result_bytes,
        cell_overhead_bytes=CELL_OVERHEAD,
    )


def describe(entry: DatabaseEntry, catalog: Catalog, visible: DatabaseSchema) -> SchemaResponse:
    """`visible` (tenant and hidden columns already removed) with the catalog's descriptions.

    Sample values are left out: they are database values, and a schema description needs none.
    """
    tables: list[TableInfo] = []
    for table in visible.tables:
        described = catalog.table(table.name)
        columns: list[ColumnInfo] = []
        for column in table.columns:
            known = described.column(column.name) if described is not None else None
            columns.append(
                ColumnInfo(
                    name=column.name,
                    type=column.type,
                    primary_key=column.primary_key,
                    description=known.best_description if known is not None else None,
                )
            )
        tables.append(
            TableInfo(
                name=table.name,
                description=described.description if described is not None else None,
                columns=tuple(columns),
            )
        )
    return SchemaResponse(
        database=entry.name,
        engine=entry.engine,
        tenant_scoped=entry.tenant_scoped,
        tables=tuple(tables),
        foreign_keys=tuple(
            ForeignKeyInfo(
                table=fk.table, column=fk.column, ref_table=fk.ref_table, ref_column=fk.ref_column
            )
            for fk in visible.foreign_keys
        ),
    )


class PipelineBackend:
    """One pipeline configuration. Each database loads on first use (catalog, grammar, guard;
    executor workers start on the first query) and stays loaded until `close`."""

    def __init__(
        self,
        llm: LLMClient,
        config: PipelineConfig,
        *,
        settings: Settings,
        loaders: Mapping[Engine, ResourceLoader] = LOADERS,
    ) -> None:
        self._llm = llm
        self._config = config
        self._settings = settings
        self._loaders = loaders
        self._loaded: dict[str, tuple[DatabaseResources, Pipeline]] = {}
        self._lock = asyncio.Lock()

    async def _load(self, entry: DatabaseEntry) -> tuple[DatabaseResources, Pipeline]:
        async with self._lock:
            if entry.name not in self._loaded:
                res = await asyncio.to_thread(self._loaders[entry.engine], entry)
                pipeline = Pipeline(
                    self._llm, self._config, settings=self._settings, resources=[res]
                )
                self._loaded[entry.name] = (res, pipeline)
            return self._loaded[entry.name]

    async def schema(self, entry: DatabaseEntry) -> SchemaResponse:
        res, _ = await self._load(entry)
        return describe(entry, res.catalog, res.visible_schema)

    async def ask(self, entry: DatabaseEntry, question: str, scope: ScopeContext | None) -> Answer:
        _, pipeline = await self._load(entry)
        request = Request(
            question=question,
            evidence=None,
            db_id=entry.db_id,
            mode=entry.mode,
            scope=scope,
            engine=entry.engine_kind,
        )
        answer, _trace = await pipeline.run(request)
        return answer

    def close(self) -> None:
        for res, pipeline in self._loaded.values():
            pipeline.close()
            res.close()
        self._loaded.clear()
