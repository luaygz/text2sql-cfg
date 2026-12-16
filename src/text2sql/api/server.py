"""Wiring the internal API to the real pipeline, and `serve`, which `text2sql api` calls."""

from __future__ import annotations

import os
import socket
from pathlib import Path

from text2sql.api.app import ApiServices, create_app
from text2sql.api.backend import PipelineBackend
from text2sql.api.registry import DatabaseRegistry
from text2sql.api.tokens import TokenStore
from text2sql.config import PRESETS, Settings, get_settings
from text2sql.llm import LLMClient, RunBudget
from text2sql.observability import new_run_id, start_run


def build_services(
    settings: Settings, *, preset: str, tokens: TokenStore, databases: DatabaseRegistry
) -> ApiServices:
    """One `LLMClient` and `RunBudget` for the process, so `MAX_SPEND_USD` caps what the whole
    server may spend; `OFFLINE=true` replays from the response cache and never calls the API."""
    if preset not in PRESETS:
        raise ValueError(f"unknown preset {preset!r}; choose one of {sorted(PRESETS)}")
    run_id = start_run(f"api-{new_run_id()}", traces_dir=settings.runs_dir / "traces")
    llm = LLMClient(settings, budget=RunBudget.from_settings(settings, run_id=run_id))
    return ApiServices(
        databases=databases,
        tokens=tokens,
        backend=PipelineBackend(llm, PRESETS[preset], settings=settings),
    )


def bind_unix_socket(path: Path) -> socket.socket:
    """A listening Unix socket readable and writable by its owner only, from the start."""
    if path.is_socket():
        path.unlink()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    previous = os.umask(0o177)
    try:
        sock.bind(str(path))
    finally:
        os.umask(previous)
    sock.listen()
    return sock


def serve(
    tokens: TokenStore,
    databases: DatabaseRegistry,
    *,
    port: int = 8765,
    uds: Path | None = None,
    preset: str = "best",
) -> None:
    """Run the API with uvicorn until interrupted, on 127.0.0.1:`port` or the Unix socket `uds`."""
    import uvicorn

    services = build_services(get_settings(), preset=preset, tokens=tokens, databases=databases)
    app = create_app(services)
    if uds is None:
        uvicorn.run(app, host="127.0.0.1", port=port)
        return
    sock = bind_unix_socket(uds)
    try:
        uvicorn.run(app, fd=sock.fileno())
    finally:
        sock.close()
        uds.unlink(missing_ok=True)
