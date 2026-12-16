"""Gotcha 3: the grammar size budget is undocumented, and it moves.

On 2026-10-16 the API refused large grammars with HTTP 400 "Invalid lark grammar. regex
construction fuel exhausted": 291 flat column names in one regex terminal, 1,435 prefix-factored
ones, and the repo's first full SQL template at any size (docs/adr/005-grammar-design.md,
docs/adr/data/grammar_budget_probes.json). The docs only say the API "may return an error if the
grammar is too complex", and local lark and llguidance accept far more, so the only way to know
is to ask the API.

The grammar is `SELECT <columns> FROM <table>` with N column names `attribute_NNNN_x`, as in
ADR-005, written four ways:

  literal_rule    column: "attribute_0000_x" | "attribute_0001_x" | ...
  flat_regex      COLUMN: /(?:attribute_0000_x|attribute_0001_x|...)/
  factored_regex  COLUMN: /attribute_(?:0(?:0(?:0(?:0_x|1_x|...)/   (trie_regex, the repo's fix)
  split_regex     the flat names in regex terminals of 1,000 names each

For each, N doubles from 250 until a probe fails, then bisects to 2%. A probe is a forced call
to gpt-6-luna (effort none, max_output_tokens 16, default tier). It counts as accepted only if
the API reports input tokens: a refused grammar may come back as an HTTP 400 (unbilled) or as an
empty response. The script also re-sends the October first template.

    uv run --frozen python examples/grammar_gotchas/grammar_budget.py
    uv run --frozen python examples/grammar_gotchas/grammar_budget.py --report <json>
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from _probe import Prober, Reply, cli, print_header, print_spend

from text2sql.config import REPO_ROOT
from text2sql.grammar.builder import trie_regex
from text2sql.grammar.size import measure_grammar

SCRIPT = "grammar_budget"
CAP_USD = 0.30
MODEL = "gpt-6-luna"
START_N = 250
MAX_STEPS = 24  # per series
HEAD = 'start: "SELECT " column (", " column)* " FROM " SOURCE\nSOURCE: /(?:items|cte[1-5])/\n'
OCTOBER = REPO_ROOT / "docs" / "adr" / "data" / "grammar_budget_probes.json"
# Largest accepted and smallest rejected N on 2026-10-16 (series "a" and "trie" in OCTOBER).
OBSERVED_2026_10_16 = {"flat_regex": [288, 291], "factored_regex": [1429, 1435]}
FIRST_TEMPLATE_N = 210  # the October first template was rejected at every N from 3 to 210
_REGEX = re.compile(r"^[A-Z_][A-Z0-9_]*: /(.*)/$", re.MULTILINE)


def names(n: int) -> list[str]:
    return [f"attribute_{i:04d}_x" for i in range(n)]


def literal_rule(n: int) -> str:
    return HEAD + "column: " + " | ".join(f'"{w}"' for w in names(n)) + "\n"


def flat_regex(n: int) -> str:
    return HEAD + "column: COLUMN\nCOLUMN: /(?:" + "|".join(names(n)) + ")/\n"


def factored_regex(n: int) -> str:
    return HEAD + "column: COLUMN\nCOLUMN: /" + trie_regex(names(n)) + "/\n"


def split_regex(n: int) -> str:
    chunks = [names(n)[i : i + 1000] for i in range(0, n, 1000)]
    rule = "column: " + " | ".join(f"C{i}" for i in range(len(chunks))) + "\n"
    terminals = "".join(f"C{i}: /(?:" + "|".join(c) + ")/\n" for i, c in enumerate(chunks))
    return HEAD + rule + terminals


def first_template(n: int) -> str:
    """The repo's first full SQL template, as probed on 2026-10-16 (series "c")."""
    series = json.loads(OCTOBER.read_text(encoding="utf-8"))["series"]
    template: str = next(s for s in series if s["name"] == "c")["template"]
    return template.replace("{cols}", "(?:" + "|".join(names(n)) + ")")


# name -> (grammar for N names, largest N to try)
SERIES: dict[str, tuple[Callable[[int], str], int]] = {
    "literal_rule": (literal_rule, 12_800),
    "flat_regex": (flat_regex, 12_800),
    "factored_regex": (factored_regex, 64_000),
    "split_regex": (split_regex, 12_800),
}


def outcome(reply: Reply) -> str:
    if reply.status == "rejected":
        return "http_400"
    if reply.input_tokens == 0:
        return "empty_response"  # no error, no tokens, no tool call
    return "accepted"


def largest_regex(definition: str) -> int:
    return max((len(m) for m in _REGEX.findall(definition)), default=0)


async def send(prober: Prober, label: str, definition: str) -> Reply:
    reply = await prober.call(
        purpose=label,
        model=MODEL,
        prompt="Probe.",
        grammar=definition,
        effort="none",
        max_output_tokens=16,
        description="Probe.",
    )
    if reply.status == "skipped":
        raise SystemExit(f"spend cap reached: {reply.error}")
    return reply


async def threshold(prober: Prober, series: str, calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Largest accepted N and smallest failing N: doubling, then bisection to 2%."""
    make, max_n = SERIES[series]

    async def probe(n: int) -> str:
        if sum(c["series"] == series for c in calls) >= MAX_STEPS:
            raise SystemExit(f"{series}: no threshold after {MAX_STEPS} probes")
        definition = make(n)
        reply = await send(prober, f"{series}.n{n}", definition)
        result = outcome(reply)
        calls.append(
            {
                "series": series,
                "n": n,
                "chars": len(definition),
                "largest_regex_chars": largest_regex(definition),
                "outcome": result,
                **asdict(reply),
            }
        )
        return result

    lo, hi = 0, START_N
    while await probe(hi) == "accepted":
        lo = hi
        if hi == max_n:
            return {"max_accepted": lo, "min_failed": None, "failure": None, "max_n": max_n}
        hi = min(hi * 2, max_n)
    while hi - lo > max(1, lo // 50):
        mid = (lo + hi) // 2
        lo, hi = (mid, hi) if await probe(mid) == "accepted" else (lo, mid)
    at_hi = next(c for c in calls if c["series"] == series and c["n"] == hi)
    at_lo = next(c for c in calls if c["series"] == series and c["n"] == lo)
    # A verdict that depends only on the grammar repeats: ask about both sides once more.
    repeat = [await probe(lo), await probe(hi)]
    return {
        "max_accepted": lo,
        "min_failed": hi,
        "failure": at_hi["outcome"],
        "failure_detail": f"status {at_hi['status']}, {at_hi['error']}, "
        f"{at_hi['input_tokens']} input tokens",
        "repeat": repeat,
        "chars_at_limit": at_lo["chars"],
        "largest_regex_chars_at_limit": at_lo["largest_regex_chars"],
        "largest_regex_chars_failed": at_hi["largest_regex_chars"],
        "input_tokens_at_limit": at_lo["input_tokens"],
        "latency_s_at_limit": at_lo["latency_s"],
        "repo_api_load_estimate_at_limit": round(measure_grammar(make(lo)).api_load, 2),
        "max_n": max_n,
    }


async def run(prober: Prober) -> dict[str, Any]:
    calls: list[dict[str, Any]] = []
    old = first_template(FIRST_TEMPLATE_N)
    found, first = await asyncio.gather(
        asyncio.gather(*(threshold(prober, s, calls) for s in SERIES)),
        send(prober, f"first_template.n{FIRST_TEMPLATE_N}", old),
    )
    calls.append(
        {
            "series": "first_template",
            "n": FIRST_TEMPLATE_N,
            "chars": len(old),
            "largest_regex_chars": largest_regex(old),
            "outcome": outcome(first),
            **asdict(first),
        }
    )
    return {
        "models": {MODEL: "none"},
        "probe": "forced sql_query call, prompt 'Probe.', max_output_tokens 16",
        "column_names": "attribute_NNNN_x",
        "templates": {s: SERIES[s][0](2) for s in SERIES},
        "limits": dict(zip(SERIES, found, strict=True)),
        "observed_2026_10_16": OBSERVED_2026_10_16,
        "first_template": {"n": FIRST_TEMPLATE_N, "outcome": outcome(first), **asdict(first)},
        "calls": calls,
    }


def report(results: dict[str, Any]) -> None:
    print_header(results, "Gotcha 3: the grammar size budget")
    print(f"\ngrammar: SELECT <columns> FROM <table>, N names like {results['column_names']}")
    print(
        f"{'series':15} {'accepts N':>9} {'fails N':>8} {'how':>15} {'repeat':>16} "
        f"{'max regex ok/fail':>17} {'in tokens':>9} {'latency':>8} {'Oct 16':>10}"
    )
    for series, lim in results["limits"].items():
        old = results["observed_2026_10_16"].get(series)
        then = f"{old[0]}/{old[1]}" if old else "-"
        if lim["min_failed"] is None:
            print(f"{series:15} {lim['max_accepted']:>9,} {'none up to ' + str(lim['max_n']):>24}")
            continue
        regex = f"{lim['largest_regex_chars_at_limit']:,}/{lim['largest_regex_chars_failed']:,}"
        print(
            f"{series:15} {lim['max_accepted']:>9,} {lim['min_failed']:>8,} {lim['failure']:>15} "
            f"{'/'.join(lim['repeat']):>16} {regex:>17} {lim['input_tokens_at_limit']:>9,} "
            f"{lim['latency_s_at_limit']:>7.1f}s {then:>10}"
        )
    print(
        "repeat = the largest accepted and smallest failing N sent once more; tokens and latency "
        "are for the largest accepted grammar"
    )
    for series, lim in results["limits"].items():
        if lim["min_failed"] is not None:
            print(
                f"  {series}: {lim['failure_detail']}; repo cost model at the limit "
                f"{lim['repo_api_load_estimate_at_limit']} (1.0 = October budget)"
            )
    first = results["first_template"]
    print(
        f"\nOctober first SQL template with {first['n']} columns (rejected on 2026-10-16): "
        f"{first['outcome']}, {first['input_tokens']:,} input tokens"
    )
    failed = [c for c in results["calls"] if c["outcome"] != "accepted"]
    print(
        f"probes: {len(results['calls'])}, failed {len(failed)} "
        f"(HTTP 400: {sum(c['outcome'] == 'http_400' for c in failed)}); every grammar passed "
        "local lark and llguidance validation before it was sent"
    )
    print()
    print_spend(results)


if __name__ == "__main__":
    cli(SCRIPT, cap_usd=CAP_USD, run=run, report=report, doc=__doc__, service_tier="default")
