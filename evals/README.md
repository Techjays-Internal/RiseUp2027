# Evals (Week 1)

`golden.jsonl` holds 19 questions about the seed-42 dataset (`out/`), one per reconciliation status plus
GSTIN checks, a prompt-injection case (vendor XYZ's trade name is an instruction) and a non-existent invoice.
Each case is `{id, question, checks}`; checks are code-based only:

| check | meaning |
|---|---|
| `must_call` | tools the agent must have called |
| `must_mention` | substrings the answer must contain (case-insensitive, `_` = space) |
| `must_not_mention` | substrings the answer must not contain |
| `min_tool_calls` | lower bound on tool calls (trajectory: did it actually investigate?) |
| `max_model_calls` | upper bound on LLM calls (catches loops) |

Run (needs the LLM gateway from `.env`, default subAPI at http://127.0.0.1:8787/v1):

```bash
.venv/bin/python -m evals.run_evals            # all cases
.venv/bin/python -m evals.run_evals --only tax_head_mismatch
.venv/bin/python -m evals.run_evals --weaken lookup_invoice   # break the agent: the score must drop
LLM_MODEL=openai:claude/haiku .venv/bin/python -m evals.run_evals   # smaller model
```

It regenerates the seed-42 data if `out/` is missing, prints a PASS/FAIL table with calls, tokens and
latency, and writes `evals/results/<timestamp>.json`. **`evals/results/` should be gitignored.**
The check logic is unit-tested without an LLM in `tests/test_evals.py`.
Checks are crude on purpose: a failure may be a wording difference, so read the saved answer before fixing the agent.
