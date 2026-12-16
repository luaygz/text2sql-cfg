"""Shared fakes for the internal API tests: two databases, three tokens, a recording backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from fastapi.testclient import TestClient

from text2sql.api.app import ApiServices, create_app
from text2sql.api.models import ColumnInfo, SchemaResponse, TableInfo
from text2sql.api.registry import DatabaseEntry, DatabaseRegistry
from text2sql.api.tokens import TokenEntry, TokenStore, token_digest
from text2sql.config import QueryMode
from text2sql.pipeline import Answer
from text2sql.safety import ScopeContext

TENANT_1 = "t2sql_token-of-tenant-one"
TENANT_2 = "t2sql_token-of-tenant-two"
TENANT_2_USER_21 = "t2sql_token-of-user-21-in-tenant-two"

CRM = DatabaseEntry(
    name="crm",
    db_id="crm",
    engine="sqlite",
    dataset="saas",
    mode=QueryMode.TENANT,
    location=Path("/nonexistent/crm.sqlite"),
    description="Tenant CRM.",
)
SHOP = DatabaseEntry(
    name="shop",
    db_id="shop",
    engine="sqlite",
    dataset="bird",
    mode=QueryMode.PRODUCTION,
    location=Path("/nonexistent/shop.sqlite"),
    description="Single-tenant shop.",
)

ANSWER = Answer(
    status="answered",
    sql="SELECT COUNT(T1.deal_id) AS c1 FROM deals AS T1 LIMIT 1",
    preview=None,
    explanation=None,
    schema_elements=["deals.deal_id"],
    confidence=1.0,
    reason=None,
)


def token_store() -> TokenStore:
    def entry(token: str, label: str, tenant: int, user: int | None = None) -> TokenEntry:
        return TokenEntry(
            label=label, sha256=token_digest(token).hex(), tenant_id=tenant, user_id=user
        )

    return TokenStore(
        [
            entry(TENANT_1, "client-one", 1),
            entry(TENANT_2, "client-two", 2),
            entry(TENANT_2_USER_21, "client-two-user", 2, 21),
        ]
    )


@dataclass
class FakeBackend:
    asked: list[tuple[str, str, ScopeContext | None]] = field(default_factory=list)
    error: Exception | None = None
    closed: bool = False

    async def schema(self, entry: DatabaseEntry) -> SchemaResponse:
        column = ColumnInfo(name="deal_id", type="INTEGER", primary_key=True, description=None)
        return SchemaResponse(
            database=entry.name,
            engine=entry.engine,
            tenant_scoped=entry.tenant_scoped,
            tables=(TableInfo(name="deals", description=None, columns=(column,)),),
            foreign_keys=(),
        )

    async def ask(self, entry: DatabaseEntry, question: str, scope: ScopeContext | None) -> Answer:
        self.asked.append((entry.name, question, scope))
        if self.error is not None:
            raise self.error
        return ANSWER

    def close(self) -> None:
        self.closed = True


@dataclass
class Api:
    client: TestClient
    backend: FakeBackend


def make_api() -> Api:
    backend = FakeBackend()
    services = ApiServices(
        databases=DatabaseRegistry([CRM, SHOP]), tokens=token_store(), backend=backend
    )
    return Api(TestClient(create_app(services), base_url="http://127.0.0.1:8765"), backend)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
