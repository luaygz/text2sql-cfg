"""Gotcha 2: the model wants to end a tool input with a newline.

gpt-6.1-sol ends a custom-tool input with "\\n" whenever the grammar allows it. When the grammar
forbids it, string literals that end in punctuation at the very end of the input come out
garbled (`'#'` as `'#159'`, `'1:54%'` with a stray U+02BC before the quote), or the input runs on
(docs/adr/005-grammar-design.md, 2026-10-16). This script runs the copy task from
docs/adr/data/literal_end_probes.json under the same grammar with and without one optional
trailing newline:

  no_newline  start: "x" OP STRING (" AND y = 1")?          (before)
  newline     start: "x" OP STRING (" AND y = 1")? "\\n"?    (after: the fix)

STRING is the repo's string regex (text2sql.grammar.builder.STRING_REGEX). The two controls put
the same punctuation-final literals in the middle of the input.

    uv run --frozen python examples/grammar_gotchas/trailing_newline.py
    uv run --frozen python examples/grammar_gotchas/trailing_newline.py --report <json>
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any

import tiktoken
from _probe import Prober, cli, copy_prompt, print_header, print_spend

from text2sql.config import ReasoningEffort
from text2sql.grammar.builder import STRING_REGEX

SCRIPT = "trailing_newline"
CAP_USD = 0.40
MODEL = "gpt-6.1-sol"
EFFORT: ReasoningEffort = "low"
SAMPLES = 4
MAX_OUTPUT_TOKENS = 300
# Punctuation-final literals at the end of the input; the first six are the ADR-005 probes.
TARGETS = (
    "x = '#'",
    "x = '*'",
    "x = 'Understanding what Dassault iSight is doing?'",
    "x = 'ratio:'",
    "x = 'Smith,'",
    "x LIKE '2010-02-22%'",
)
CONTROLS = ("x = 'ratio:' AND y = 1", "x = 'Smith,' AND y = 1")


def grammar(*, newline: bool) -> str:
    start = 'start: "x" OP STRING (" AND y = 1")?' + (' "\\n"?' if newline else "")
    return f"{start}\nOP: / (?:=|LIKE) /\nSTRING: /{STRING_REGEX}/\n"


ARMS = {
    "no_newline": (grammar(newline=False), "before: input must end after the query"),
    "newline": (grammar(newline=True), 'after: one optional "\\n" at the end'),
}


def token_facts() -> dict[str, Any]:
    enc = tiktoken.get_encoding("o200k_base")
    tail = {}
    for target in (*TARGETS, *CONTROLS):
        plain = [enc.decode([t]) for t in enc.encode(target)]
        with_nl = [enc.decode([t]) for t in enc.encode(target + "\n")]
        tail[target] = {"end": plain[-2:], "end_with_newline": with_nl[-2:]}
    return {"encoding": "o200k_base", "last_tokens": tail}


async def run(prober: Prober) -> dict[str, Any]:
    jobs, rows = [], []
    for sample in range(SAMPLES):
        for target in (*TARGETS, *CONTROLS):
            for arm, (definition, _) in ARMS.items():
                rows.append({"arm": arm, "target": target, "sample": sample})
                jobs.append(
                    prober.call(
                        purpose=arm,
                        model=MODEL,
                        prompt=copy_prompt(target),
                        grammar=definition,
                        effort=EFFORT,
                        max_output_tokens=MAX_OUTPUT_TOKENS,
                    )
                )
    replies = await asyncio.gather(*jobs)
    calls = []
    for row, reply in zip(rows, replies, strict=True):
        text = reply.tool_input
        done = reply.status == "completed" and text is not None
        calls.append(
            {
                **row,
                **asdict(reply),
                "exact": done and text is not None and text.removesuffix("\n") == row["target"],
                "ended_newline": text is not None and text.endswith("\n"),
            }
        )
    return {
        "models": {MODEL: EFFORT},
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "prompt": copy_prompt("<target>"),
        "arms": {arm: {"note": note, "grammar": g} for arm, (g, note) in ARMS.items()},
        "controls": list(CONTROLS),
        "token_facts": token_facts(),
        "calls": calls,
    }


def _rate(calls: list[dict[str, Any]], key: str = "exact") -> str:
    return f"{sum(c[key] for c in calls)}/{len(calls)}"


def report(results: dict[str, Any]) -> None:
    print_header(results, "Gotcha 2: the trailing newline")
    print(f"\ncopy task: {results['prompt']!r}; cells = exact copies / samples")
    calls, controls = results["calls"], set(results["controls"])
    facts = results["token_facts"]["last_tokens"]
    width = max(len(t) for t in facts) + 2
    head = f"{'target':{width}} {'before':>7} {'after':>7} {'ends \\n':>7}"
    print(head + "  last o200k tokens (without -> with newline)")
    for target, tail in facts.items():
        before = [c for c in calls if c["target"] == target and c["arm"] == "no_newline"]
        after = [c for c in calls if c["target"] == target and c["arm"] == "newline"]
        ends = _rate(after, "ended_newline")
        print(
            f"{target!r:{width}} {_rate(before):>7} {_rate(after):>7} {ends:>7}  "
            f"{tail['end']} -> {tail['end_with_newline']}"
        )
    for label, chosen in (("at the end", False), ("controls", True)):
        before = [
            c for c in calls if (c["target"] in controls) == chosen and c["arm"] == "no_newline"
        ]
        after = [c for c in calls if (c["target"] in controls) == chosen and c["arm"] == "newline"]
        print(f"total, literal {label}: before {_rate(before)}, after {_rate(after)}")
    print("\narms: " + "; ".join(f"{a} = {v['note']}" for a, v in results["arms"].items()))
    print("\nfailed copies:")
    for c in calls:
        if not c["exact"]:
            shown = c["tool_input"] if c["tool_input"] is not None else c["error"]
            print(f"  {c['arm']:10} {c['status']:10} {repr(shown)[:80]}")
    print()
    print_spend(results)


if __name__ == "__main__":
    cli(SCRIPT, cap_usd=CAP_USD, run=run, report=report, doc=__doc__)
