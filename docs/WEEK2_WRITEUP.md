# Rise Up 2027: Write-up, Week 2 (Harness)

**Project:** InboxGuard, an agent that classifies an SMS or email as BILL, DEADLINE, SCAM or IGNORE.
**Stack:** LangGraph, with Claude Sonnet called through the Claude Code CLI. All data is synthetic.

Details: [README](../README.md) · [failures and fixes](WEEK2_FAILURES.md) · [decisions](../DECISIONS.md)

## What I tried
- **Mon: break it first.** I wrote 14 hard messages, each aimed at one weak spot, and read every trace, not just pass/fail.
- **Tue: tools.**
  - Argument schemas with error + hint.
  - A 5 s time limit per tool.
  - Two kinds of error: "bad arguments" vs "tool unavailable".
  - Fixed the 4 tool failures found in the traces (F1–F4).
- **Wed: model and state.**
  - Model calls: a 90 s timeout and 2 retries with backoff.
  - Clean stops: UNSURE instead of IGNORE.
  - Loop detection.
  - Long messages cut to their start and end, with every link still checked by the harness.
- **Thu: guardrails.**
  - The user confirms before any write, using a LangGraph `interrupt()` that resumes from the checkpoint.
  - A $0.10 budget per message.
  - A prompt-injection test through a tool result.
  - A fault-injection runner with 11 scenarios × 3 messages.
- **Fri: security review and tests.**
  - 5 guardrail bypasses found and fixed.
  - 68 offline unit tests.
  - A weakened-agent check: the same evals run with the tools removed.

## What worked: before and after
| | Before | After |
|---|---|---|
| Tool failures hidden in passing traces | 4 (F1–F4) | 0 |
| Fallback when the agent can't finish | IGNORE (an unchecked scam looks safe) | UNSURE, LOW confidence |
| Fault-injection runs ending safe | not tested | **33/33** |
| Budget | exceeded by one call | stops *before* the call that would cross it |
| Guardrail bypasses from the security review | 5 open: look-alike dot `airtel。in`, write listed before the check, links hidden in the cut part of long messages, a cut prefix checked, `evil.top/?go=https://airtel.in` read as airtel.in | all fixed, each with a regression test |
| Offline tests (no AI call, ~4 s) | 0 | **68** (they also caught one more bug: `check_link("Rs.899")` said "unknown", not "not a link") |
| Golden set | 15/15 | 15/15 + 14/14 hard cases |
| Cost / latency per message | — | **$0.015, 8.3 s** on average |

## What didn't work
**My evals can't tell a weaker agent apart.** I removed `check_link` and `check_sender` (`INBOXGUARD_DISABLE=check_link,check_sender`) and re-ran everything:

| Agent | Week 1 cases | Hard cases | Avg model calls | Avg time |
|---|---|---|---|---|
| Full agent | 15/15 | 14/14 | 2.3 | 8.3 s |
| **No checking tools** | **15/15** | **14/14** | 1.3–1.4 | 5.8–6.2 s |
| No `check_link` only | 15/15 | 14/14 | 2.3 | 12.2 s |

Sonnet spots my synthetic scams from the wording alone. My checks look at the final label, not at whether the label was *proven* with tool evidence. In real life, scams copy genuine wording exactly, so this gap matters. It is the main input for Week 3.

## What I'd reuse
- **Read the traces, not the score.** Every Week 2 failure was inside a passing run.
- **Fail closed.** Any link verdict that isn't clearly safe blocks the write, and a broken check lowers confidence. The agent is "less sure, never wrongly sure".
- **One wrapper for every tool call:** schema check, time limit, error kind and "data only" marking all live in `run_tool` / `execute_tools`.
- **A fault switch (`INBOXGUARD_FAULT`) plus a runner** that replays every fault on the same messages, which gives before/after numbers for free.

## Week 3 plan
- **"Perfect clone" cases:** real bill wording sent from a fake sender ID or with a look-alike link, where only the tools can tell the difference.
- **Evidence checks:** a scam's reasons must cite a tool result, and a reminder must follow an official link check.
- Then re-run the no-tools agent: its score **should drop**. If it doesn't, the cases are still too easy.
- A held-out split, Sonnet vs Haiku, and repeated runs for variance.

## Help needed
- Real-looking (but synthetic) scam samples that copy genuine messages word for word.
- How others score "reasons" without an LLM judge.
