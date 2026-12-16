"""Shared plumbing for the grammar gotcha scripts: one forced custom-tool call, spend control.

`Prober.call` sends one Responses request straight to the API. The repo's response cache is
never read, so every run measures the API as it is today. Each billed call is priced from
config/pricing.yaml and appended to runs/spend_ledger.jsonl, and a call is refused before it is
sent if its worst-case cost would take the run past the script's hard cap.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import openai
from openai import AsyncOpenAI
from openai.types.responses import ResponseCustomToolCall

from text2sql.config import REPO_ROOT, ReasoningEffort, ServiceTier, get_settings
from text2sql.grammar.validate import validate_grammar_offline
from text2sql.llm.budget import LedgerEntry, RunBudget, SpendLedger
from text2sql.llm.cache import request_key
from text2sql.llm.client import SQL_TOOL_NAME, estimate_input_tokens, sql_tool, usage_of
from text2sql.llm.pricing import load_prices
from text2sql.llm.retry import RetryPolicy
from text2sql.llm.types import BudgetExceeded, Usage

RESULTS_DIR = Path(__file__).resolve().parent / "results"
PHASE = "grammar-gotchas"
COPY_DESCRIPTION = "Runs the given input."


def copy_prompt(target: str) -> str:
    """The copy task from docs/adr/data/literal_end_probes.json."""
    return f"Call sql_query with exactly this input: {target}"


@dataclass(frozen=True)
class Reply:
    status: str
    """The response status (`completed`, `incomplete` when it hit max_output_tokens,
    `failed`, ...), `rejected` (HTTP 400, no usage reported) or `skipped` (refused by the spend
    cap, never sent)."""
    tool_input: str | None
    """The custom_tool_call input; partial when the call is incomplete."""
    error: str | None
    """The HTTP 400 message, the response's own error, or why it is incomplete."""
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    cost_usd: float
    latency_s: float


class Prober:
    """Live calls for one script run, under a hard spend cap."""

    def __init__(
        self,
        script: str,
        *,
        cap_usd: float,
        service_tier: ServiceTier | None = None,
        concurrency: int = 8,
    ) -> None:
        settings = get_settings()
        if settings.offline:
            raise SystemExit("OFFLINE=true: these probes need the live API (--report re-prints)")
        if settings.openai_api_key is None:
            raise SystemExit("OPENAI_API_KEY is not set (.env)")
        self.script = script
        self.started = datetime.now(UTC)
        self.tier = service_tier or settings.service_tier
        self.budget = RunBudget(
            run_cap_usd=min(cap_usd, settings.max_spend_usd),
            lifetime_cap_usd=settings.total_spend_cap_usd,
            ledger=SpendLedger(settings.ledger_path),
            run_id=f"{self.started:%Y%m%dT%H%M%S}-{secrets.token_hex(3)}",
            phase=PHASE,
        )
        self._prices = load_prices(settings.pricing_path)
        self._retry = RetryPolicy(max_retries=settings.max_retries)
        self._api = AsyncOpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
            timeout=settings.request_timeout_s,
            max_retries=0,
        )
        self._slots = asyncio.Semaphore(concurrency)
        self._validated: set[str] = set()
        self._sent = 0

    async def call(
        self,
        *,
        purpose: str,
        model: str,
        prompt: str,
        grammar: str,
        effort: ReasoningEffort,
        max_output_tokens: int,
        description: str = COPY_DESCRIPTION,
    ) -> Reply:
        """One forced `sql_query` call whose input is constrained by the Lark `grammar`."""
        if grammar not in self._validated:
            validate_grammar_offline(grammar)  # lark + llguidance: catch typos before paying
            self._validated.add(grammar)
        request: dict[str, Any] = {
            "model": model,
            "input": [{"role": "user", "content": prompt}],
            "tools": [sql_tool(grammar, description)],
            "tool_choice": {"type": "custom", "name": SQL_TOOL_NAME},
            "parallel_tool_calls": False,
            "reasoning": {"effort": effort},
            "max_output_tokens": max_output_tokens,
            "service_tier": self.tier,
            "prompt_cache_options": {"mode": "explicit"},  # no breakpoints: no cache writes
            "store": False,
        }
        self._sent += 1
        key = request_key("responses", request, self._sent)  # ledger id only, never looked up
        worst = self._prices.max_cost_usd(
            model,
            input_tokens=estimate_input_tokens(request),
            output_tokens=max_output_tokens,
            service_tier=self.tier,
        )
        async with self._slots:
            try:
                reservation = self.budget.reserve(worst, purpose=purpose)
            except BudgetExceeded as exc:
                return Reply("skipped", None, str(exc), 0, 0, 0, 0.0, 0.0)
            started = time.perf_counter()
            try:
                response = await self._retry.run(
                    lambda: self._api.responses.create(**request), purpose=purpose
                )
            except openai.BadRequestError as exc:  # e.g. a grammar the API refuses; unbilled
                self.budget.release(reservation)
                return Reply(
                    "rejected", None, provider_message(exc), 0, 0, 0, 0.0, elapsed(started)
                )
            except BaseException:
                self.budget.release(reservation)
                raise
            latency = elapsed(started)
        usage = Usage(0, 0, 0, 0, 0) if response.usage is None else usage_of(response)
        tier = response.service_tier or self.tier
        cost = self._prices.cost_usd(model, usage, tier)
        self.budget.charge(
            reservation,
            LedgerEntry(
                run_id=self.budget.run_id,
                phase=PHASE,
                purpose=f"{self.script}.{purpose}",
                model=model,
                service_tier=tier,
                input_tokens=usage.input_tokens,
                cached_tokens=usage.cached_tokens,
                cache_write_tokens=usage.cache_write_tokens,
                output_tokens=usage.output_tokens,
                reasoning_tokens=usage.reasoning_tokens,
                cost_usd=cost,
                latency_s=latency,
                request_hash=key,
            ),
        )
        tool_input = next(
            (o.input for o in response.output if isinstance(o, ResponseCustomToolCall)), None
        )
        if response.error is not None:
            error: str | None = f"{response.error.code}: {response.error.message}"
        elif response.incomplete_details is not None:
            error = f"incomplete: {response.incomplete_details.reason}"
        else:
            error = None
        return Reply(
            status=response.status or "unknown",
            tool_input=tool_input,
            error=error,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            reasoning_tokens=usage.reasoning_tokens,
            cost_usd=cost,
            latency_s=latency,
        )

    def header(self) -> dict[str, Any]:
        return {
            "script": self.script,
            "run_utc": self.started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run_id": self.budget.run_id,
            "api": "OpenAI Responses API, custom tool with a Lark grammar",
            "openai_sdk": openai.__version__,
            "service_tier": self.tier,
            "spend_cap_usd": self.budget.run_cap_usd,
        }

    async def aclose(self) -> None:
        await self._api.close()


def provider_message(exc: openai.APIStatusError) -> str:
    body = exc.body
    if isinstance(body, dict) and isinstance(body.get("message"), str):
        return str(body["message"])
    return exc.message


def elapsed(started: float) -> float:
    return round(time.perf_counter() - started, 3)


def print_header(results: dict[str, Any], title: str) -> None:
    print(title)
    print(
        f"run {results['run_utc']} (UTC), {results['api']}, openai SDK {results['openai_sdk']}, "
        f"service tier {results['service_tier']}"
    )
    print("models: " + ", ".join(f"{m} (effort {e})" for m, e in results["models"].items()))


def print_spend(results: dict[str, Any]) -> None:
    skipped = sum(c["status"] == "skipped" for c in results["calls"])
    print(
        f"spend: ${results['spend_usd']:.4f} over {results['billed_calls']} billed calls "
        f"(cap ${results['spend_cap_usd']:.2f}); appended to runs/spend_ledger.jsonl"
    )
    if skipped:
        print(f"WARNING: {skipped} calls were not sent because they would exceed the cap")


def cli(
    script: str,
    *,
    cap_usd: float,
    run: Callable[[Prober], Awaitable[dict[str, Any]]],
    report: Callable[[dict[str, Any]], None],
    doc: str | None,
    service_tier: ServiceTier | None = None,
) -> None:
    """Run `run` live and save its results, or re-print a saved run with `--report`."""
    parser = argparse.ArgumentParser(
        description=doc, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--report", type=Path, metavar="JSON", help="re-print a saved run")
    args = parser.parse_args()
    if args.report is not None:
        report(json.loads(args.report.read_text(encoding="utf-8")))
        return
    results = asyncio.run(_live(script, cap_usd, service_tier, run))
    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{script}-{results['run_utc'].replace(':', '').replace('-', '')}.json"
    with path.open("x", encoding="utf-8") as fh:  # "x": never overwrite an earlier run
        json.dump(results, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    report(results)
    print(f"raw results: {path.relative_to(REPO_ROOT)}")


async def _live(
    script: str,
    cap_usd: float,
    service_tier: ServiceTier | None,
    run: Callable[[Prober], Awaitable[dict[str, Any]]],
) -> dict[str, Any]:
    prober = Prober(script, cap_usd=cap_usd, service_tier=service_tier)
    try:
        body = await run(prober)
    finally:
        await prober.aclose()
    return {
        **prober.header(),
        **body,
        "spend_usd": round(prober.budget.spent_usd, 6),
        "billed_calls": sum(c["input_tokens"] > 0 for c in body["calls"]),
    }
