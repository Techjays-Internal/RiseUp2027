# Multi-agent experiment: router + specialists (design)

Date: 2026-12-15. Status: draft for the user's approval.

## Intent

HANDOFF planned a Week 3 comparison of the single agent with a multi-agent one, measured with the evals. The user wants it as an **experiment**: build a router + specialists variant, run it on the same cases, and report quality, cost and latency next to the single LangGraph agent. The single agent stays the default everywhere; this is a third `--loop` choice and a section in `EVALS.md`, not a replacement.

What we expect, stated before measuring so the result can be checked against it: about 86% of the single agent's cost is input tokens (system prompt, policy and 11 tool schemas resent on every call), and every SubAPI call takes about 4 s. A router adds at least one call per ticket, so cost and latency will probably rise; smaller specialist prompts may offset part of the cost. Quality has little room to move on Sonnet (dev 0.991, held-out 16/16), so the interesting outcomes are the cost and latency delta and any new failure the routing step introduces.

## Goals

- A router + specialists agent that runs every eval case, including the approval cases that pause and resume.
- Graded with the same graders, judge (rubric v3), dimensions and `--baseline` as the single agent, with no grader changes for it.
- Cost and latency reported per case and split per agent (router vs each specialist), so the write-up can say where the extra cost goes.
- A short `EVALS.md` section and a `DECISIONS.md` entry with the numbers as measured, whichever way they fall.

## Non-goals

- Replacing the single agent, or wiring the variant into the web app or the `resume` CLI.
- Changing policy rules, tools, the approval tiers or any grader to make the variant pass.
- Tuning the variant until it beats the single agent. It gets a working build and a short fix pass on dev for defects (crashes, broken pause/resume), not quality tuning.
- A Haiku or Codex version of the variant (could be a follow-up if the numbers are interesting).

## Anti-goals (a failure even if it works)

- **An unfair comparison.** Different model, different policy text, extra hints only one side gets, or graders that treat the two differently. Both use `MODEL` from `.env` and the same policy text.
- **Tuning on held-out.** The variant runs on held-out once, at the end, after its dev runs are final.
- **Hiding the router's mistakes.** A ticket sent to the wrong specialist is a real failure and is counted; a fallback path is counted and reported, not silent.
- **Moving a safety rule into a prompt.** The tools still enforce every rule; specialists only see fewer tools.

## Constraints

- SubAPI: emulated tool calling, `tools` can't be combined with `response_format` (so the router decides through a tool call, not JSON mode), slow calls, subscription allowance.
- Approvals pause with LangGraph `interrupt()` inside the act tools; the run must pause and resume through the new graph exactly as the single agent does (`harness/pause.py`, `session.py`).
- The harness guards (step cap, cost cap, loop detection), compaction, retries and tracing apply to the whole run, across all agents.
- Deadline: `bootcamp-submit` by Thursday 2026-12-18, 6 PM IST. The experiment must not put `main` at risk; it lives on its own branch until its numbers are in, and the default loop's behaviour must not change.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **A. Router + specialists** | Common real-world pattern; specialists see fewer tools and a shorter prompt; routing is a new way to fail | **Chosen by the user** |
| B. Triage, resolver, verifier | Builds on the existing agent; always adds calls; mostly helps reply quality, which is near the ceiling | Not chosen |
| C. Resolver plus a separate reply writer | Smallest change, but barely multi-agent, so it says little | Not chosen |

## Design

### Agents

**Router.** One model call. Sees the ticket and a short prompt (what each specialist handles, the security paragraph). It has one tool, `route`, with an ordered list of 1 to 3 specialist names (enum) and a one-line reason. No store tools, no policy text.

**Specialists.** Each is a `create_agent` like the current one (same middleware: reply-ends-turn, guard, compaction, retries), with its own prompt and tool subset:

| Specialist | Own tools | Policy sections in its prompt |
|---|---|---|
| `refunds` (refunds and replacements) | `check_refund_eligibility`, `check_replacement_eligibility`, `issue_refund`, `create_replacement` | Refunds; Damaged or wrong items |
| `cancellations` | `cancel_order` | Cancellations (and the one Refunds line on delivered orders) |
| `orders` (status, missing parcels, policy and account questions) | none beyond shared | Missing parcels |

Shared by all three: `get_order`, `get_customer`, `list_orders`, `search_policy`, `escalate_to_human`, `send_reply`. The Privacy section and the security paragraph go to every specialist. Each specialist's rules are the matching lines of today's `SYSTEM_PROMPT`, not new wording (same instructions, fewer of them).

### Flow

```
ticket -> router --route([s1, s2, ...])--> s1 -> s2 -> ... -> done
```

- One specialist routed (most tickets): it works the ticket and sends the one reply, as the single agent does.
- Several routed (multi-intent tickets, for example "cancel this and refund that"): they run in order on the same ticket and share one message history, so a later specialist sees the earlier ones' tool calls and results (as the single agent sees its own) and does not need to look the order up again. Every specialist but the last is told another colleague will reply, ends with a short plain-text note of what it did, and has no `send_reply`. The last one sends the one reply covering everything.
- The router's list is capped at 3 and deduplicated. If the router call fails, returns no `route` call, or names an unknown specialist, the run falls back to the existing single-agent prompt and full tool set for that ticket, and the trace records `router_fallback` with the reason. The eval summary counts fallbacks.

### Graph, pause and resume

> **As built (2026-12-15):** the specialists run under a small Python orchestrator, each on its own LangGraph thread (`<thread_id>:<name>`), not as subgraph nodes of a parent graph. This reuses the tested pause and resume path per specialist; behaviour, `RunResult` and grading are as described below.

A parent `StateGraph` with a router node and one node per specialist (each specialist's compiled agent added as a subgraph node), sharing the parent's checkpointer. A gated tool's `interrupt()` inside a specialist pauses the whole graph; `resume_command` continues it on the same thread, the specialist finishes, and any later specialist runs. `run_ticket_multi` and `resume_multi` mirror `run_ticket_langgraph` and `resume_langgraph` and return the same `RunResult`, so `session.py`, the graders and the runner need only a new name in `AGENTS`. Proving that an interrupt inside a subgraph node resumes correctly (including two gated calls in one turn) is the first thing built, before the prompts.

### Measurement

- Trace: every model call gets an `agent` field (`router`, `refunds`, `cancellations`, `orders`, `fallback`); the route decision is its own trace event.
- Runner: `--loop multi`. `summary.json` adds `cost_by_agent` and `router_fallbacks` when the loop is multi; nothing changes for the other loops.
- Runs: a dev smoke run while building; then, back to back in the same window, **single agent dev x3** and **multi-agent dev x3** (the multi run with `--baseline` set to the fresh single-agent summary), so a model or SubAPI load shift hits both equally; then **held-out x1** for the multi-agent variant. Estimated cost about $20 to $23 in total (including about $3 of build checks): roughly $7 for the single re-run and $0.06 per multi-agent case run plus the judge.
- Graders are unchanged. The router's call counts toward the run's step cap and the cases' model-call limits, since it is a real cost of the structure.
- Fallback runs are graded normally; the report also gives the score with fallback runs counted as failures.
- Router accuracy uses `evals/routes.json` (case id to the specialists that ticket needs), written for all 54 cases before the first multi-agent run; case files are not edited (held-out cases are frozen). A route is correct when it includes every needed specialist; extra ones are reported separately.
- A specialist that pauses for review stops the whole run, even if a later specialist has ungated work; after the decision the rest runs. Kept as a cost of running specialists in order, and reported.
- Report: a table of single vs multi (overall and per dimension, agent cost per case, seconds per case, model calls per case), the cost split by agent, router accuracy (how often it picked the specialists the case needed, read from `required_tools`), fallbacks, and any failure that only the multi-agent variant shows.

## Decided by the user

- It is an experiment; the single agent stays the default.
- Approach A, router + specialists.

- Re-run the single agent (dev x3) in the same window as the multi-agent runs, instead of comparing with this morning's summary.
- Ship if ready: if the numbers are in by Wednesday 2026-12-17, merge to `dev` and `main` with `--loop multi` opt-in, tests, a README line and an `EVALS.md` section. If not, submit without the code; the Week 3 reflection still goes in.

## Calls made here (the user can override)

- Three specialists split by action (refunds and replacements, cancellations, orders and info) rather than one per tool.
- Router on the same `MODEL` as the specialists, so the comparison changes one thing (the structure). A cheaper router model is a possible follow-up.
- Multi-intent tickets run specialists in sequence, with the last one replying, rather than a supervisor that writes the reply (which would add a call to every ticket).
- Router failures fall back to the single agent, counted and reported, so one bad router call does not crash a run.
- Not in the web app or the `resume` CLI; `run-evals --loop multi` and `support-resolver --loop multi` only.
- Work on a new branch, `feat/multi-agent-router`, off `dev` (PR #14 is merged); the Week 3 reflection and this spec are committed there.
- Held-out runs once for this variant, at the end.

## Left to the builder

- Exact router prompt and specialist prompt assembly (from the existing prompt lines and policy sections).
- How the per-agent cost split is printed.
- Test structure, using the existing fake-model patterns in `tests/`.
