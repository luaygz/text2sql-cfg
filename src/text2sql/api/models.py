"""Request and response bodies of the internal API (`/v1`). Unknown fields are refused."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from text2sql.api.registry import Engine
from text2sql.pipeline import Answer

DATABASE_PATTERN = r"^[A-Za-z0-9_]{1,64}$"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AskBody(_Body):
    """No identity field: the tenant comes from the bearer token, and `tenant_id` here is a 422."""

    question: str = Field(min_length=1, max_length=2000)
    database: str = Field(pattern=DATABASE_PATTERN)


class DatabaseInfo(_Body):
    name: str
    engine: Engine
    description: str
    tenant_scoped: bool


class DatabasesResponse(_Body):
    databases: tuple[DatabaseInfo, ...]


class ColumnInfo(_Body):
    name: str
    type: str
    primary_key: bool
    description: str | None


class TableInfo(_Body):
    name: str
    description: str | None
    columns: tuple[ColumnInfo, ...]


class ForeignKeyInfo(_Body):
    table: str
    column: str
    ref_table: str
    ref_column: str


class SchemaResponse(_Body):
    """The visible schema, the one the model sees: no tenant column, no hidden columns."""

    database: str
    engine: Engine
    tenant_scoped: bool
    tables: tuple[TableInfo, ...]
    foreign_keys: tuple[ForeignKeyInfo, ...]


class ResultLimits(_Body):
    """Caps behind `answer.preview`; clients truncate to the same ones."""

    preview_rows: int
    max_rows: int
    """Executor row cap (`MODE_LIMITS[mode].max_rows`); `preview.row_count` never exceeds it."""
    max_result_bytes: int
    cell_overhead_bytes: int
    """`max_result_bytes` counts this per cell and column name, plus each string's length."""


class AskResponse(_Body):
    database: str
    answer: Answer
    limits: ResultLimits


class WhoAmIResponse(_Body):
    label: str


class ErrorResponse(_Body):
    error: str
    detail: str
