"""SQLite prompts render byte for byte as before the PostgreSQL dialect existed.

The pins are SHA-256 digests of `renders()` computed on commit 0218347, the commit before
PostgreSQL prompts were added; every recorded SQLite run replays from the cache only if they hold.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace

from generation_fakes import context

from text2sql.config import QueryMode
from text2sql.generation import STRATEGIES, build_messages, repair_feedback
from text2sql.generation.prompting import json_messages, prompt_tags, purpose, repair_turn

PINNED = {
    "bench/tool": "2263eac796c358f51e748d5e4c0733f8dd78be3edcd3dc5b33bc10cb97caaeae",
    "bench/json": "539b841642df5a86b65d59973a9aa8464983dd09872127675a59eaf1a8a649cf",
    "bench_noconv/tool": "554f529ca3df37c29dec5aa508fac70a1eb7aed61e920acf9cb9815b8a01b4f7",
    "bench_noconv/json": "cc9945f51b6b9f24f5d36ff88ce4894fa5787c2f6595588bdbc7ff619d9c3213",
    "prod/tool": "ed703b6d2c5540f540de11ce0f3289a9c4f6593697c9e2c56cfc45bc8f74c5d1",
    "prod/json": "f24317db84be194d4653f1d8324d1dcba5d276446df49d5f9d52a083d30c9607",
    "tenant/tool": "0cf78e3c34e0bd01955506d68c347d73d97943eae65feb53f073d92af6c20794",
    "tenant/json": "dd5b416a01bbb024ccd04af2514415bc61e2d72b7191d28963b9116c135f6aa1",
    "repair": "fa2606856df728f13d56e904daff9b76b40452bfc59ef0959b5baae77156f44b",
    "repair_turn": "499b35a95e047eec9f6ff8c9b108fc31afc7bff6311afe436c963b7fda2b1190",
    "labels": "00aa525993859d2999960d29973b341262ab0ace229bc2a6919b0f58691990e0",
}


def renders() -> dict[str, str]:
    """Everything the generation prompts produce for SQLite, using only pre-PostgreSQL APIs."""
    contexts = {
        "bench": context(),
        "bench_noconv": replace(context(), bird_conventions=False),
        "prod": context(QueryMode.PRODUCTION, max_rows=200, allow_abstain=True),
        "tenant": context(QueryMode.TENANT, max_rows=200, allow_abstain=True),
    }
    out: dict[str, str] = {}
    for name, ctx in contexts.items():
        for kind, build in (("tool", build_messages), ("json", json_messages)):
            messages = [m for spec in STRATEGIES.values() for m in build(spec, ctx)]
            out[f"{name}/{kind}"] = json.dumps(
                [[m.role, m.text, m.cache_breakpoint] for m in messages]
            )
    feedback = [
        repair_feedback(kind="error", detail="no such column: x"),
        repair_feedback(kind="validator", detail="rule: d", value_hints=("h1", "h2")),
        repair_feedback(kind="empty", detail=""),
        repair_feedback(kind="empty", detail="note", value_hints=("h1",)),
        repair_feedback(kind="value", detail="T1.a = 'x'", value_hints=("h1", "h2")),
    ]
    out["repair"] = json.dumps(feedback)
    out["repair_turn"] = json.dumps(repair_turn("call_1", "fb"), default=str)
    out["labels"] = json.dumps(
        [
            [
                list(prompt_tags(spec)),
                purpose("generate", spec),
                purpose("repair", spec, attempt=2),
                purpose("generate_json", spec),
            ]
            for spec in STRATEGIES.values()
        ]
    )
    return out


def test_sqlite_prompts_render_as_before_the_postgres_dialect() -> None:
    digests = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in renders().items()}
    assert digests == PINNED
