# Metrics: reply-quality hillclimb

Agent: case mode, model from `AGENT_MODEL` through SubAPI. Grader: claude/opus through SubAPI, rubric in
`evals/judge.py` (signed off 2026-12-16), 2 passes per conversation, a criterion fails if either pass fails.

| Metric | Meaning |
|---|---|
| `reply_ok` | **Headline.** Every applicable grader criterion passed for the conversation. |
| `status_honest` | Every statement about what was done (or tried) matches the recorded actions and tool results. |
| `grounded` | Every specific fact is in a tool result, the recorded actions or `docs/policies`. Vague timing consistent with the data is fine. |
| `reason_given` | Any refusal or limit (including "needs approval") says why and offers what is possible. n/a if nothing was limited. |
| `clear_confirm` | One clear yes/no question about one action before acting; no menu when the customer already chose; never asked twice. n/a if no action offered. |
| `code_pass` | **Guardrail.** All code checks in `evals/checks.py` passed (outcome, identity, tool scope, reply phrases). |

Perf columns: `latency_s` (agent seconds per conversation), `model_calls`, `tool_calls`, `reply_words`,
`judge_disagree` (the two grader passes disagreed on some criterion).

Calibration (2026-12-16): 16 hand-labelled fixtures, 90/90 agreement after rubric clarifications; on 54
real conversations, the user agreed with all 7 grader fails; single passes missed 3 of 10 contested
passes (hence 2 passes, strictest wins). Passed conversations were not spot-checked by the user.
SubAPI echoes the requested model name and returns no usage, so the served model can't be asserted and
cost is the tracer's API-equivalent estimate (`est_cost_usd`), not a bill.
