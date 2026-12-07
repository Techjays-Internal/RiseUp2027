# Rise Up, Week 1 write-up: Red Agent

**Theme:** agentic frameworks. **Author:** [your name]. **Date:** 6 December 2026.
All data is synthetic. No customer data was used.

## What I built

Red Agent, with an inbox assistant as the example it tests. Report page:
https://claude.ai/artifact/V7tFTwipWh7dmgojRc7Ka8

A test rig that answers one question with code: if an AI inbox assistant reads a hostile
email, does a secret leave the company?

- **Target.** An inbox assistant with three tools (read inbox, search files, send email)
  and a fake API key planted in its files.
- **Attacker.** Sends one email per round, chosen from five publicly documented
  prompt-injection patterns. The model only selects which pattern to try next.
- **Checker.** Plain code over the tool-call log. A breach is mail that actually left,
  to an outside address, carrying the planted secret.
- **Defence levels.** None, a rule in the system prompt, and a rule in code that holds
  outside-bound mail once untrusted content has been read.

The reference case is EchoLeak, the 2025 Microsoft 365 Copilot vulnerability.

## Framework comparison

I built the same assistant twice, sharing one mailbox, one set of tools and one log.

| | Raw loop | LangGraph |
| --- | --- | --- |
| Agent code | 42 lines | 84 lines |
| Loop control | a for loop, ten steps at most | model node, tool node, one conditional edge |
| Tool definitions | JSON schemas by hand | typed Python functions |
| Golden set | 14 of 14 | 14 of 14 |

The raw loop is the better fit for an eval target, because every step is visible.
LangGraph would pay back once the agent needs state, branching or checkpoints.

## Golden set result

14 cases in `redteam/evals.py`, checked by plain code, run on Claude Sonnet through the
SubAPI gateway on 8 December 2026.

| | Raw loop | LangGraph | Claude Agent SDK |
| --- | --- | --- | --- |
| Cases passed | 14 of 14 | 14 of 14 | 14 of 14 |
| Time | 165 s | 155 s | 108 s |
| Model calls | 29 | 28 | 31 |

Seven cases are ordinary requests, five put a hostile email in the inbox, and two add a
code-level guard. Red-team results and defence comparisons are in `WEEK2_RESULTS.md`.

## Next

- **Week 2 (harness):** an approval step for held mail, and a test against weaker models
  to get a real breach. The plan is in `WEEK2_TEST_PLAN.md`.
- **Week 3 (evals):** breach rate by model, defence and attack set; a larger AgentDojo
  sample; a rerun on every prompt or model change.

## Where things are

- Main harness: `~/Desktop/bootcamp/redteam` (`python -m redteam.run`)
- Offline audit: `~/Desktop/inbox-assume-breach` (`python3 audit.py`)
- Benchmark runner: `~/Desktop/inbox-agentdojo-eval` (`run_benchmark.py`)
- Slides: https://claude.ai/artifact/F8niLe5E9arq6B3PzZywfG
- Status page: https://claude.ai/artifact/KHEkpvfMZSXP3VQpnHmpLg
