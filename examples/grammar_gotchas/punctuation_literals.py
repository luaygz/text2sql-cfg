"""Gotcha 1: a one-character punctuation literal the model cannot close.

In o200k_base, ` '+'` (space, quote, plus, quote) is a single token, and so are 15 more like it.
Asked to copy `x = '+'` under a grammar, gpt-6-luna wrote `x = '+ '` or `x = '*'` followed by a
curly quote (U+2019)
(docs/adr/005-grammar-design.md, 2026-10-16). This script prints the token facts, then runs the
copy task under four versions of `start: "x = " STRING`:

  naive         STRING is any single-quoted string                       (before)
  trap_rule     after a TRAP_PUNCTUATION character only `'` or a digit   (after: the fix)
  naive_nl      naive STRING, input may end with one "\\n"               (newline fix alone)
  trap_rule_nl  both, the shape of the repo's grammar today

    uv run --frozen python examples/grammar_gotchas/punctuation_literals.py
    uv run --frozen python examples/grammar_gotchas/punctuation_literals.py --report <json>
"""

from __future__ import annotations

import asyncio
import string
from dataclasses import asdict
from importlib.metadata import version
from typing import Any

import llguidance
import tiktoken
from _probe import Prober, cli, copy_prompt, print_header, print_spend
from llguidance.tiktoken import lltokenizer_from_encoding

from text2sql.config import ReasoningEffort
from text2sql.grammar.builder import STRING_REGEX
from text2sql.grammar.conventions import TRAP_PUNCTUATION

SCRIPT = "punctuation_literals"
CAP_USD = 0.40
# (model, reasoning effort, samples per literal and arm, max_output_tokens)
MODELS: tuple[tuple[str, ReasoningEffort, int, int], ...] = (
    ("gpt-6-luna", "none", 4, 120),
    ("gpt-6.1-sol", "low", 3, 300),
)
LITERALS = ("+", "-", "*", "#", ":", "=", "f")  # `f` is the control: a letter always closes
# The repo's string unit without the first-character rule: quotes, '' escape, no `\`, `;` or
# control characters, at most 255 characters.
NAIVE_STRING = r"'(?:[^'\\;\x00-\x1f\x7f]|''){0,255}'"


def grammar(string_regex: str, *, newline: bool) -> str:
    start = 'start: "x = " STRING' + (' "\\n"?' if newline else "")
    return f"{start}\nSTRING: /{string_regex}/\n"


ARMS = {
    "naive": (grammar(NAIVE_STRING, newline=False), "before: any quoted string"),
    "trap_rule": (grammar(STRING_REGEX, newline=False), "after: TRAP_PUNCTUATION rule"),
    "naive_nl": (grammar(NAIVE_STRING, newline=True), "naive + optional trailing newline"),
    "trap_rule_nl": (grammar(STRING_REGEX, newline=True), "both (repo grammar today)"),
}


def token_facts() -> dict[str, Any]:
    enc = tiktoken.get_encoding("o200k_base")

    def pieces(text: str) -> list[str]:
        return [enc.decode([t]) for t in enc.encode(text)]

    # `'` and `\` cannot be a one-character literal under the string regex, so they are left out.
    one_token = "".join(
        c for c in string.punctuation if c not in "'\\" and len(enc.encode(f" '{c}'")) == 1
    )
    matcher = llguidance.LLMatcher(
        lltokenizer_from_encoding(enc),
        llguidance.LLMatcher.grammar_from_lark(ARMS["naive"][0]),
        log_level=0,
    )
    ids = enc.encode("x = '+'")
    return {
        "encoding": "o200k_base",
        "one_token_literals": one_token,
        "trap_punctuation": TRAP_PUNCTUATION,
        "tokens": {t: pieces(t) for t in ("x = '+'", "x = 'f'", "x = '+'\n")},
        "llguidance": version("llguidance"),
        "llguidance_allows_one_token_literal": matcher.validate_tokens(ids) == len(ids),
    }


async def run(prober: Prober) -> dict[str, Any]:
    jobs, rows = [], []
    # Samples outermost, so every arm and model is spread over the whole run.
    for sample in range(max(m[2] for m in MODELS)):
        for literal in LITERALS:
            target = f"x = '{literal}'"
            for arm, (definition, _) in ARMS.items():
                for model, effort, samples, cap in MODELS:
                    if sample >= samples:
                        continue
                    rows.append({"model": model, "arm": arm, "literal": literal, "sample": sample})
                    jobs.append(
                        prober.call(
                            purpose=arm,
                            model=model,
                            prompt=copy_prompt(target),
                            grammar=definition,
                            effort=effort,
                            max_output_tokens=cap,
                        )
                    )
    replies = await asyncio.gather(*jobs)
    calls = []
    for row, reply in zip(rows, replies, strict=True):
        text = reply.tool_input or ""
        target = f"x = '{row['literal']}'"
        exact = reply.status == "completed" and text.removesuffix("\n") == target
        calls.append({**row, **asdict(reply), "exact": exact})
    return {
        "models": {m: e for m, e, _, _ in MODELS},
        "max_output_tokens": {m: cap for m, _, _, cap in MODELS},
        "prompt": copy_prompt("x = '<literal>'"),
        "arms": {arm: {"note": note, "grammar": g} for arm, (g, note) in ARMS.items()},
        "token_facts": token_facts(),
        "calls": calls,
    }


def report(results: dict[str, Any]) -> None:
    print_header(results, "Gotcha 1: one-character punctuation literals")
    facts = results["token_facts"]
    print(
        f"\n{facts['encoding']}: ` 'c'` (space, quote, c, quote) is ONE token for c in "
        f"{facts['one_token_literals']}"
    )
    for text, toks in facts["tokens"].items():
        print(f"  {text!r:12} -> {toks}")
    allowed = facts["llguidance_allows_one_token_literal"]
    print(f"local llguidance {facts['llguidance']} allows the token ` '+'` after `x =`: {allowed}")
    print(f"\ncopy task: {results['prompt']!r}; cell = exact copies / samples")
    calls = results["calls"]
    literals = list(dict.fromkeys(c["literal"] for c in calls))
    print(f"{'model':12} {'arm':13} " + " ".join(f"{lit:>5}" for lit in literals) + "  punct")
    for model in results["models"]:
        for arm in results["arms"]:
            mine = [c for c in calls if c["model"] == model and c["arm"] == arm]
            cells = []
            for lit in literals:
                got = [c for c in mine if c["literal"] == lit]
                cells.append(f"{sum(c['exact'] for c in got)}/{len(got)}".rjust(5))
            punct = [c for c in mine if c["literal"] in TRAP_PUNCTUATION]
            total = f"{sum(c['exact'] for c in punct)}/{len(punct)}"
            print(f"{model:12} {arm:13} " + " ".join(cells) + f"  {total:>5}")
    print("\narms: " + "; ".join(f"{a} = {v['note']}" for a, v in results["arms"].items()))
    print("\nfailed copies (up to 3 per model and arm):")
    for model in results["models"]:
        for arm in results["arms"]:
            bad = [c for c in calls if c["model"] == model and c["arm"] == arm and not c["exact"]]
            for c in bad[:3]:
                shown = c["tool_input"] if c["tool_input"] is not None else c["error"]
                print(f"  {model:12} {arm:13} {c['status']:10} {repr(shown)[:70]}")
    print()
    print_spend(results)


if __name__ == "__main__":
    cli(SCRIPT, cap_usd=CAP_USD, run=run, report=report, doc=__doc__)
