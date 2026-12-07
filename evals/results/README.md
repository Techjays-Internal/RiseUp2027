# Saved eval results

Eval runs normally go to `runs/` (not in git). This folder keeps selected runs as evidence.

## `evals-20261204-114256-gemini-pydantic/` (week 1, final)

- **Setup:** `AGENT_LOOP=pydantic LLM_BACKEND=gemini` (Gemini 4 Hydrogen), max 15 steps, the 12 synthetic incidents.
- **Score:** 11/12.
- **Files:**
  - `summary.json`: the backend, model, loop and score, plus one line of numbers per case (time, model and tool calls, tokens).
  - `<case>.json`: that case's grader checks, the agent's final report, and its **full step-by-step trace**. The trace records every model call and tool call, with arguments, latency, tokens, result size and ok/failed.
- **The one failure, `healthy-emails-delayed`:** the report says there is "no platform fault" (correct), then names a single `452 mailbox full` deferral as the cause of the candidates' delays with "Confidence: High". The grader flags confident causes in a no-incident case. Thursday's DECISIONS entry explains why we don't loosen it further.
- **Left out on purpose:** `worker-hang-2026-11`, which is anonymised real production data, kept out of git.

Re-grade without any model calls:

```sh
.venv/bin/python evals/run_evals.py --regrade evals/results/evals-20261204-114256-gemini-pydantic/
```

Reproduce (needs `GEMINI_API_KEY` in `.env`):

```sh
AGENT_LOOP=pydantic LLM_BACKEND=gemini .venv/bin/python evals/run_evals.py
```
