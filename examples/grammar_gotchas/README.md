# Grammar gotchas: minimal reproductions

Three scripts for three undocumented behaviours of OpenAI custom tools with Lark grammars. The write-up is [docs/posts/openai-grammar-constrained-tool-calls-gotchas.md](../../docs/posts/openai-grammar-constrained-tool-calls-gotchas.md).

```bash
uv sync --frozen
cp .env.example .env          # set OPENAI_API_KEY
uv run --frozen python examples/grammar_gotchas/punctuation_literals.py
uv run --frozen python examples/grammar_gotchas/trailing_newline.py
uv run --frozen python examples/grammar_gotchas/grammar_budget.py
```

| Script | What it shows | Calls | Cost of the committed run | Hard cap |
| --- | --- | --- | --- | --- |
| `punctuation_literals.py` | `x = '+'` cannot be copied under a plain string grammar; four grammar variants on gpt-6-luna and gpt-6.1-sol | 196 | $0.041 | $0.40 |
| `trailing_newline.py` | punctuation-final literals at the end of the input, with and without an optional trailing `"\n"`, on gpt-6.1-sol | 64 | $0.032 | $0.40 |
| `grammar_budget.py` | where the API stops accepting a grammar, for four ways of writing the same column list, on gpt-6-luna | 52 | $0.149 | $0.30 |

Each script prints the run date (UTC), the exact model names, the token facts where relevant, and a before/after table, then writes its raw calls to `results/<script>-<UTC timestamp>.json` (never overwriting). `--report results/<file>.json` re-prints a saved run without calling the API.

Calls go straight to the Responses API; the repo's response cache is never read. Each billed call is priced from `config/pricing.yaml` and appended to `runs/spend_ledger.jsonl` (phase `grammar-gotchas`). A call is refused before it is sent if its worst-case cost would pass the script's cap, `MAX_SPEND_USD` or `TOTAL_SPEND_CAP_USD`. With `OFFLINE=true` the scripts refuse to run. Flex-tier 429s are retried, so a run can take 5 to 15 minutes.

Committed runs (2026-11-22): [punctuation_literals](results/punctuation_literals-20261122T105915Z.json), [trailing_newline](results/trailing_newline-20261122T105915Z.json), [grammar_budget](results/grammar_budget-20261122T110341Z.json).
