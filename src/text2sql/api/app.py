"""The internal JSON API the MCP server calls (ADR-020).

Every route but `/v1/health` needs `Authorization: Bearer <token>`. The token alone decides the
caller's `ScopeContext`; no body or path field can name a tenant. The API is meant for one
local process (the MCP server), never for browsers: it answers only loopback `Host` names,
refuses any request that carries an `Origin`, and caps request bodies.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated

import structlog
from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from text2sql.api.backend import Backend, result_limits
from text2sql.api.models import (
    AskBody,
    AskResponse,
    DatabaseInfo,
    DatabasesResponse,
    SchemaResponse,
    WhoAmIResponse,
)
from text2sql.api.registry import DatabaseEntry, DatabaseRegistry
from text2sql.api.tokens import Principal, TokenStore
from text2sql.web.stream import error_line

log = structlog.get_logger(__name__)

LOOPBACK_HOSTS = ("127.0.0.1", "localhost")
MAX_BODY_BYTES = 16 * 1024
"""A question is at most 2,000 characters; nothing legitimate comes close to this."""

_BEARER = HTTPBearer(auto_error=False)


class ApiError(Exception):
    def __init__(self, status: int, error: str, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.error = error
        self.detail = detail


@dataclass(frozen=True)
class ApiServices:
    databases: DatabaseRegistry
    tokens: TokenStore
    backend: Backend

    def database(self, name: str) -> DatabaseEntry:
        entry = self.databases.get(name)
        if entry is None:
            raise ApiError(404, "unknown_database", f"no database named {name!r}")
        return entry


def _services(request: Request) -> ApiServices:
    services: ApiServices = request.app.state.services
    return services


def _caller(
    services: Annotated[ApiServices, Depends(_services)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_BEARER)],
) -> Principal:
    found = None if credentials is None else services.tokens.resolve(credentials.credentials)
    if found is None:
        raise ApiError(401, "unauthorized", "a valid bearer token is required")
    return found


Caller = Annotated[Principal, Depends(_caller)]


def create_app(services: ApiServices, *, allowed_hosts: Sequence[str] = LOOPBACK_HOSTS) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        services.backend.close()

    app = FastAPI(
        title="text2sql internal API",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.services = services
    _install_guards(app, allowed_hosts)
    _install_error_handlers(app)

    @app.get("/v1/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/whoami")
    async def whoami(caller: Caller) -> WhoAmIResponse:
        return WhoAmIResponse(label=caller.label)

    @app.get("/v1/databases")
    async def databases(_caller: Caller) -> DatabasesResponse:
        return DatabasesResponse(
            databases=tuple(
                DatabaseInfo(
                    name=e.name,
                    engine=e.engine,
                    description=e.description,
                    tenant_scoped=e.tenant_scoped,
                )
                for e in services.databases.all()
            )
        )

    @app.get("/v1/databases/{name}/schema")
    async def schema(name: str, _caller: Caller) -> SchemaResponse:
        return await services.backend.schema(services.database(name))

    @app.post("/v1/ask")
    async def ask(body: AskBody, caller: Caller) -> AskResponse:
        entry = services.database(body.database)
        # Tenant databases run under the token's scope; the others have no tenants to scope.
        scope = caller.scope if entry.tenant_scoped else None
        try:
            answer = await services.backend.ask(entry, body.question, scope)
        except Exception as exc:
            line = error_line(exc)
            error, detail = str(line["error"]), str(line["detail"])
            if error == "internal_error":
                log.exception("api_ask_failed", database=entry.name, caller=caller.label)
            raise ApiError(500 if error == "internal_error" else 503, error, detail) from exc
        log.info("api_ask", database=entry.name, caller=caller.label, status=answer.status)
        return AskResponse(database=entry.name, answer=answer, limits=result_limits(entry.mode))

    return app


def _error(status: int, error: str, detail: str, headers: dict[str, str] | None = None) -> Response:
    return JSONResponse({"error": error, "detail": detail}, status_code=status, headers=headers)


def _install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_request: Request, exc: ApiError) -> Response:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return _error(exc.status, exc.error, exc.detail, headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError) -> Response:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'] if p != 'body')}: {e['msg']}" for e in exc.errors()
        )
        return _error(422, "invalid_request", problems)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException) -> Response:
        return _error(exc.status_code, "http_error", str(exc.detail))


def _install_guards(app: FastAPI, allowed_hosts: Sequence[str]) -> None:
    # Host allow-list against DNS rebinding: a web page whose domain resolves to 127.0.0.1
    # would otherwise reach the API as if it were local.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))

    @app.middleware("http")
    async def guards(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if "origin" in request.headers:
            # Only browsers send Origin, and no browser is a legitimate caller.
            response = _error(403, "origin_refused", "browser requests are refused")
        elif request.method == "POST" and (refusal := _body_refusal(request)) is not None:
            response = refusal
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


def _body_refusal(request: Request) -> Response | None:
    """POST bodies must declare their length (uvicorn then reads no more than that)."""
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        return _error(411, "length_required", "send Content-Length; chunked bodies are refused")
    if int(length) > MAX_BODY_BYTES:
        return _error(413, "body_too_large", f"request bodies are capped at {MAX_BODY_BYTES} bytes")
    return None
