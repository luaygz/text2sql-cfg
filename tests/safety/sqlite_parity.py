"""SQLite parity corpus: validator verdicts and scoped SQL the PostgreSQL work must not change.

`outputs()` computes, with whichever `text2sql` is importable, the SQLite validator's verdict on
every query of a corpus (699 BIRD dev gold queries from the grammar fixture, the 225 adversarial
cases, the 299 SaaS eval gold queries and the SaaS few-shot pool) under several configurations,
and `apply_scope`'s result on the SaaS queries for a tenant and a user identity. Each output is
stored as a short digest. `data/sqlite_parity.json` holds the digests computed on the base commit
0218347, before WS-3, regenerated with:

    git archive 0218347 src | tar -x -C /tmp/t2sql-base
    PYTHONPATH=/tmp/t2sql-base/src uv run --frozen python tests/safety/sqlite_parity.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

import text2sql
from text2sql.catalog.schema import DatabaseSchema
from text2sql.config import QueryMode
from text2sql.data.saas import load_saas_schema, saas_scope_policy
from text2sql.data.saas.generate import generate_database
from text2sql.grammar.coverage import CoverageFixture
from text2sql.safety import (
    SafetyError,
    ScopeContext,
    ValidationConfig,
    apply_scope,
    validate_sql,
)

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = Path(__file__).parent / "data" / "sqlite_parity.json"
BIRD_FIXTURE = ROOT / "tests" / "grammar" / "fixtures" / "bird_dev_gold.json"
IDENTITIES = (ScopeContext(2), ScopeContext(5, user_id=41))


def saas_queries() -> list[str]:
    cases = yaml.safe_load((ROOT / "evals" / "safety" / "cases.yaml").read_text())
    queries = [case["sql"] for case in cases["cases"]]
    for name, key in (("eval.jsonl", "gold_sql"), ("fewshot_pool.jsonl", "sql")):
        lines = (ROOT / "data" / "saas" / name).read_text().splitlines()
        records = [json.loads(line) for line in lines if line.strip()]
        queries.extend(r[key] for r in records if r.get(key))  # unanswerable items have none
    return queries


def outputs(saas_db: Path) -> dict[str, list[str]]:
    fixture = CoverageFixture.model_validate_json(BIRD_FIXTURE.read_text())
    bird_schemas = {db_id: fixture.database_schema(db_id) for db_id in fixture.databases}
    policy = saas_scope_policy()
    saas = load_saas_schema(saas_db)
    saas_visible = policy.visible_schema(saas)
    bird_configs = (
        ValidationConfig(QueryMode.BENCHMARK),
        ValidationConfig(QueryMode.PRODUCTION, max_rows=1000),
    )
    saas_configs = (
        ValidationConfig(QueryMode.TENANT, max_rows=200, scope=policy),
        ValidationConfig(QueryMode.PRODUCTION, max_rows=200, scope=policy),
        ValidationConfig(QueryMode.BENCHMARK),
    )
    queries = saas_queries()
    return {
        "bird_validator": [
            _digest(_verdict(q.sql, bird_schemas[q.db_id], config))
            for q in fixture.queries
            for config in bird_configs
        ],
        "saas_validator": [
            _digest(_verdict(sql, saas_visible, config))
            for sql in queries
            for config in saas_configs
        ],
        "saas_scoping": [
            _digest(_scoped(sql, policy, ctx, saas)) for sql in queries for ctx in IDENTITIES
        ],
    }


def _verdict(sql: str, schema: DatabaseSchema, config: ValidationConfig) -> Any:
    try:
        validate_sql(sql, schema, config)
    except SafetyError as exc:
        return [exc.rule, exc.detail]
    return "ok"


def _scoped(sql: str, policy: Any, ctx: ScopeContext, schema: DatabaseSchema) -> Any:
    try:
        scoped = apply_scope(sql, policy, ctx, schema=schema)
    except SafetyError as exc:
        return [exc.rule, exc.detail]
    return [scoped.sql, scoped.params]


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def _main() -> Iterator[str]:
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory) / "crm.sqlite"
        generate_database(db)
        result = outputs(db)
    EXPECTED.parent.mkdir(exist_ok=True)
    EXPECTED.write_text(json.dumps(result, indent=0) + "\n")
    yield f"text2sql from {Path(text2sql.__file__).parent}"
    yield f"wrote {EXPECTED} ({', '.join(f'{k}: {len(v)}' for k, v in result.items())})"


if __name__ == "__main__":
    for line in _main():
        sys.stdout.write(line + "\n")
