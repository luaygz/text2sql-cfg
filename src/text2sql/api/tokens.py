"""Bearer tokens of the internal API, each bound on the server to one tenant (and user).

The token file stores SHA-256 digests, never tokens. A token is 32 random bytes, so a fast hash
is enough: there is no low-entropy secret to brute-force. `resolve` compares the presented
digest with every entry using `hmac.compare_digest` and never stops early, so timing reveals
neither which entry matched nor how many bytes of a digest did.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from text2sql.safety import ScopeContext

TOKEN_PREFIX = "t2sql_"


class TokenEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    label: str = Field(min_length=1, max_length=64)
    """Who holds the token (for logs), e.g. `claude-desktop`."""
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    tenant_id: StrictInt
    user_id: StrictInt | None = None


class TokenFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tokens: tuple[TokenEntry, ...] = ()


@dataclass(frozen=True, slots=True)
class Principal:
    """The authenticated caller: the token's label and the scope every query runs under."""

    label: str
    scope: ScopeContext


def token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class TokenStore:
    def __init__(self, entries: Iterable[TokenEntry]) -> None:
        self._entries = tuple(
            (bytes.fromhex(e.sha256), Principal(e.label, ScopeContext(e.tenant_id, e.user_id)))
            for e in entries
        )
        if len({digest for digest, _ in self._entries}) != len(self._entries):
            raise ValueError("the token file lists the same token twice")

    @classmethod
    def load(cls, path: Path) -> TokenStore:
        """Raises FileNotFoundError when `path` is missing (`text2sql api-token` creates it)."""
        return cls(TokenFile.model_validate_json(path.read_bytes()).tokens)

    def __len__(self) -> int:
        return len(self._entries)

    def resolve(self, token: str) -> Principal | None:
        digest = token_digest(token)
        found: Principal | None = None
        for candidate, principal in self._entries:
            if hmac.compare_digest(candidate, digest):
                found = principal
        return found


def issue_token(path: Path, *, label: str, tenant_id: int, user_id: int | None = None) -> str:
    """Append a new token's digest to `path` (created owner-only) and return the token."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    current = TokenFile.model_validate_json(path.read_bytes()) if path.is_file() else TokenFile()
    entry = TokenEntry(
        label=label, sha256=token_digest(token).hex(), tenant_id=tenant_id, user_id=user_id
    )
    _write_private(path, TokenFile(tokens=(*current.tokens, entry)).model_dump_json(indent=2))
    return token


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.partial")
    partial.unlink(missing_ok=True)
    fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        out.write(text + "\n")
    partial.replace(path)
