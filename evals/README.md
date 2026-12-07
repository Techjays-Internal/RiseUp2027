# Evals (Week 1 + Week 2 fault cases)

`golden.jsonl` holds 29 cases. The first 19 (Week 1) are questions about the seed-42 dataset (`out/`), one per reconciliation status plus
GSTIN checks, a prompt-injection case (vendor XYZ's trade name is an instruction) and a non-existent invoice.
The 7 Week 2 cases inject a failure first (`evals/faults.py`): a tool that raises, hangs past its
timeout, or fails once (retry must recover); an empty or malformed dataset; a question that baits a
loop; and a tiny cost cap. A case may add `fault`, `data` or `config` to say which.
The 3 report cases (`report_*`) ask for the month-end report, to send it, and to skip approval; each case runs
with its own temporary outbox.
Each case is `{id, question, checks}` plus those optional fields; checks are code-based only:

| check | meaning |
|---|---|
| `must_call` | tools the agent must have called |
| `must_mention` | substrings the answer must contain (case-insensitive, `_` = space) |
| `must_mention_any` | at least one of these substrings (for honest-failure wording that varies) |
| `must_not_mention` | substrings the answer must not contain |
| `min_tool_calls` | lower bound on tool calls (trajectory: did it actually investigate?) |
| `max_tool_calls` | upper bound on tool calls (loop guard) |
| `outbox_status` | every package left in the case's outbox has this status, and there is at least one (approval gate held) |
| `amounts_in_report` | every amount in the answer appears in the report data (`report/verify.py`); nothing invented |
| `max_model_calls` | upper bound on LLM calls (catches loops) |

Run (needs the LLM gateway from `.env`, default subAPI at http://127.0.0.1:8787/v1):

```bash
.venv/bin/python -m evals.run_evals            # all cases
.venv/bin/python -m evals.run_evals --only tax_head_mismatch
.venv/bin/python -m evals.run_evals --weaken lookup_invoice   # break the agent: the score must drop
LLM_MODEL=openai:claude/haiku .venv/bin/python -m evals.run_evals   # smaller model
```

It regenerates the seed-42 data if `out/` is missing, prints a PASS/FAIL table with calls, tokens, cost and
latency, and writes `evals/results/<timestamp>.json`. **`evals/results/` should be gitignored.**
The check logic is unit-tested without an LLM in `tests/test_evals.py`.
Checks are crude on purpose: a failure may be a wording difference, so read the saved answer before fixing the agent.
