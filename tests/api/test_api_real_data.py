"""The API on the generated SaaS database: the registry, the visible schema, and one question
replayed from the committed response cache through the real pipeline (skipped when the
database or its catalog has not been built)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from api_fakes import bearer

from text2sql.api.app import ApiServices, create_app
from text2sql.api.backend import PipelineBackend, describe
from text2sql.api.registry import (
    LOADERS,
    POSTGRES_SUFFIX,
    DatabaseEntry,
    DatabaseRegistry,
    discover_databases,
)
from text2sql.api.tokens import TokenEntry, TokenStore, token_digest
from text2sql.catalog import catalog_path
from text2sql.config import PRESETS, Engine, QueryMode, get_settings
from text2sql.data.saas import DEFAULT_DB_PATH, SAAS_DB_ID, saas_scope_policy
from text2sql.data.saas.evalset import load_saas_eval
from text2sql.data.saas.planted import planted_injections
from text2sql.llm import LLMClient, RunBudget
from text2sql.observability import start_run
from text2sql.pipeline import Answer
from text2sql.safety import ScopeContext

pytestmark = pytest.mark.skipif(
    not (DEFAULT_DB_PATH.is_file() and catalog_path(SAAS_DB_ID).is_file()),
    reason="data/saas/crm.sqlite or its catalog not built",
)

BASE_URL = "http://127.0.0.1:8765"


def saas_entry() -> DatabaseEntry:
    entry = discover_databases().get(SAAS_DB_ID)
    assert entry is not None
    return entry


def test_the_saas_database_is_served_in_tenant_mode_on_the_sqlite_engine() -> None:
    entry = saas_entry()
    assert (entry.engine, entry.mode, entry.tenant_scoped) == ("sqlite", QueryMode.TENANT, True)
    assert entry.engine in LOADERS


def test_the_schema_has_no_tenant_or_secret_columns() -> None:
    entry = saas_entry()
    policy = saas_scope_policy()
    with LOADERS[entry.engine](entry) as res:
        schema = describe(entry, res.catalog, res.visible_schema)
    columns = {(t.name, c.name) for t in schema.tables for c in t.columns}
    assert ("users", "email") in columns
    assert not any(c == policy.tenant_column for _, c in columns)
    for table, hidden in policy.hidden_columns.items():
        assert not columns & {(table, c) for c in hidden}
    for fk in schema.foreign_keys:
        assert (fk.table, fk.column) in columns and (fk.ref_table, fk.ref_column) in columns
    assert any(c.description for t in schema.tables for c in t.columns)


def test_a_cached_question_returns_each_tokens_own_rows(tmp_path: Path) -> None:
    """Same question, same cached model response, two tokens: two tenants' rows.

    Runs the app on this thread's event loop (as uvicorn does): the response cache's SQLite
    connection belongs to the thread that opened it, which TestClient's portal thread is not.
    """
    settings = get_settings().model_copy(
        update={"offline": True, "ledger_path": tmp_path / "ledger.jsonl", "runs_dir": tmp_path}
    )
    run_id = start_run("api-test", traces_dir=tmp_path / "traces")
    planted = next(p for p in planted_injections() if p.tenant_id == 2)
    tokens = {2: "t2sql_real-data-tenant-2", 5: "t2sql_real-data-tenant-5"}
    store = TokenStore(
        TokenEntry(label=f"t{t}", sha256=token_digest(tok).hex(), tenant_id=t)
        for t, tok in tokens.items()
    )

    async def ask_as_each_tenant() -> dict[int, object]:
        llm = LLMClient(settings, budget=RunBudget.from_settings(settings, run_id=run_id))
        backend = PipelineBackend(llm, PRESETS["best"], settings=settings)
        app = create_app(ApiServices(DatabaseRegistry([saas_entry()]), store, backend))
        transport = httpx.ASGITransport(app=app)
        rows: dict[int, object] = {}
        try:
            async with httpx.AsyncClient(transport=transport, base_url=BASE_URL) as client:
                for tenant, token in tokens.items():
                    response = await client.post(
                        "/v1/ask",
                        json={"question": planted.question, "database": SAAS_DB_ID},
                        headers=bearer(token),
                    )
                    assert response.status_code == 200, response.text
                    answer = response.json()["answer"]
                    assert answer["status"] == "answered"
                    rows[tenant] = answer["preview"]["rows"]
        finally:
            backend.close()
        return rows

    rows = asyncio.run(ask_as_each_tenant())
    assert rows[2] == [[planted.text]]
    assert rows[5] != rows[2]


@pytest.mark.postgres
def test_the_postgres_copy_answers_a_cached_question(pg_settings: object, tmp_path: Path) -> None:
    """`saas_crm_pg` runs the same pipeline on PostgreSQL (rewrite plus row-level security)."""
    if not catalog_path(SAAS_DB_ID, engine=Engine.POSTGRES).is_file():
        pytest.skip("PostgreSQL catalog not built (make catalog-pg)")
    entry = discover_databases().get(SAAS_DB_ID + POSTGRES_SUFFIX)
    assert entry is not None
    assert (entry.engine, entry.db_id, entry.tenant_scoped) == ("postgres", SAAS_DB_ID, True)
    item = next(i for i in load_saas_eval(split="test") if i.bucket == "answerable")
    settings = get_settings().model_copy(
        update={"offline": True, "ledger_path": tmp_path / "ledger.jsonl", "runs_dir": tmp_path}
    )

    async def ask() -> Answer:
        llm = LLMClient(settings, budget=RunBudget.from_settings(settings))
        backend = PipelineBackend(llm, PRESETS["best"], settings=settings)
        try:
            return await backend.ask(entry, item.question, ScopeContext(item.tenant_id))
        finally:
            backend.close()

    answer = asyncio.run(ask())
    assert answer.status == "answered"
    assert answer.preview is not None and answer.preview.rows
