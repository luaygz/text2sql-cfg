"""API tokens: digests on disk, constant-time lookup over every entry, strict file format."""

from __future__ import annotations

import hmac
import json
import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from text2sql.api import tokens as tokens_module
from text2sql.api.tokens import TOKEN_PREFIX, TokenEntry, TokenStore, issue_token, token_digest
from text2sql.cli import app
from text2sql.config import get_settings
from text2sql.safety import ScopeContext


def test_issued_tokens_are_stored_as_digests_in_an_owner_only_file(tmp_path: Path) -> None:
    path = tmp_path / "config" / "api_tokens.json"
    first = issue_token(path, label="desktop", tenant_id=3)
    second = issue_token(path, label="cursor", tenant_id=4, user_id=41)
    assert first.startswith(TOKEN_PREFIX) and first != second
    text = path.read_text()
    assert first not in text and second not in text
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    store = TokenStore.load(path)
    assert len(store) == 2
    found_first, found_second = store.resolve(first), store.resolve(second)
    assert found_first is not None and found_second is not None
    assert (found_first.label, found_first.scope) == ("desktop", ScopeContext(3))
    assert (found_second.label, found_second.scope) == ("cursor", ScopeContext(4, 41))
    assert store.resolve(first[:-1]) is None
    assert store.resolve("") is None


def test_lookup_compares_with_every_entry_in_constant_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "tokens.json"
    issued = [issue_token(path, label=f"c{i}", tenant_id=i) for i in range(1, 6)]
    store = TokenStore.load(path)
    compared: list[int] = []
    compare = hmac.compare_digest

    def counting(a: bytes, b: bytes) -> bool:
        compared.append(1)
        return compare(a, b)

    monkeypatch.setattr(tokens_module.hmac, "compare_digest", counting)
    for token in [issued[0], issued[-1], "t2sql_unknown"]:
        compared.clear()
        store.resolve(token)
        assert len(compared) == 5  # no early exit, whichever entry matches


def test_the_token_file_format_is_strict(tmp_path: Path) -> None:
    digest = token_digest("t").hex()
    path = tmp_path / "tokens.json"
    for bad in [
        {"tokens": [{"label": "x", "sha256": digest, "tenant_id": "2"}]},
        {"tokens": [{"label": "x", "sha256": "not-hex", "tenant_id": 2}]},
        {"tokens": [{"label": "x", "sha256": digest, "tenant_id": 2, "admin": True}]},
        {"tokens": [], "default_tenant": 1},
    ]:
        path.write_text(json.dumps(bad))
        with pytest.raises(ValidationError):
            TokenStore.load(path)
    with pytest.raises(FileNotFoundError):
        TokenStore.load(tmp_path / "missing.json")


def test_the_same_token_cannot_map_to_two_identities() -> None:
    digest = token_digest("t2sql_dup").hex()
    with pytest.raises(ValueError, match="same token twice"):
        TokenStore(
            [
                TokenEntry(label="a", sha256=digest, tenant_id=1),
                TokenEntry(label="b", sha256=digest, tenant_id=2),
            ]
        )


@pytest.fixture
def tokens_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "api_tokens.json"
    monkeypatch.setenv("T2SQL_API_TOKENS", str(path))
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


def test_cli_mints_a_token_and_api_refuses_to_start_without_a_token_file(tokens_path: Path) -> None:
    runner = CliRunner()
    missing = runner.invoke(app, ["api"])
    assert missing.exit_code == 1
    assert "api-token" in missing.output

    minted = runner.invoke(app, ["api-token", "--tenant", "5", "--label", "claude-code"])
    assert minted.exit_code == 0, minted.output
    token = minted.stdout.strip().splitlines()[0]
    principal = TokenStore.load(tokens_path).resolve(token)
    assert principal is not None
    assert principal.scope == ScopeContext(5)
