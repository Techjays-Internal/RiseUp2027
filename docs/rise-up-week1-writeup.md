# Rise Up — Saturday Write-up (Week 1)

**Name:** Sankaran Rajendran · **Team:** Engineering · **Track:** Engineering · **Week:** 1 · **Topic / blip:** Agentic frameworks — Pydantic AI vs a hand-written loop

## What I tried
A **Change Request Agent** for client-driven app changes. It reads client call notes, extracts each text change,
finds it in a Flutter app, warns when a request **reverses an earlier decision** (flip-flop), applies the edit only
after a developer confirms, and records **why / who asked / who confirmed / when** in an append-only decision log.
It also answers "why is this text like this?" from the log. Built a raw loop first, then rebuilt on Pydantic AI.
(Synthetic Flutter app + invented call notes; models via SubAPI.)

## What worked
- End to end on both engines: **12/12 golden cases pass** (9 record, 3 ask), graded by code — Pydantic AI
  avg 17 s / 17.0k tokens per case, raw loop 16 s / 15.7k (effectively tied; single runs vary ±6 s).
- Flip-flops caught with the exact decision cited ("reverts D-0003"); approvals never invented (no named confirmer →
  `pending`); ambiguous requests ("the button") left unresolved instead of guessed; `{name}` placeholders protected.
- Checked the evals can fail: with the flip-flop detector switched off, the flip-flop case fails.
- 47 offline unit tests; a JSONL trace per run (model calls, tool calls, tokens, latency).

## What I'd reuse
- **"Model proposes, code decides"** pattern: the model extracts and routes; deterministic code owns anything that
  must be right every time (approval status, history checks, ids, the human gate).
- The **Toolbox** with argument validation + errors returned as text — needed when the gateway emulates tool calls.
- The tiny **JSONL tracer** and the code-graded eval runner (fresh temp copy per case).
- SubAPI setup notes for using Claude through a CLI login with OpenAI-compatible clients.

## What I'd warn others about
- **Frameworks may run tool calls in parallel.** Pydantic AI ran two `apply_change` calls at the same millisecond →
  both got decision id D-0007, one write was lost. My evals passed 12/12 *with* this bug. Lock any tool with side
  effects, and make graders check ids, not just content.
- **SubAPI:** tool calls are emulated and arguments aren't validated; `temperature`/`max_tokens` are rejected
  (set `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`); one call hit a 2-minute `504` — catch it and still finish the trace.
- A passing injection test can be the *model* behaving, not your guard — test with the guard off.

## Where is the documentation / Repo
_Bootcamp repo link (submitted via bootcamp-submit)_ — see `README.md`, `DECISIONS.md`, `evals/`.

## What I'll demo
1. `cra record` on a call that reverses two earlier decisions → flip-flop warnings, pending status.
2. `cra ask "why does the onboarding title say 'Start your journey'?"` → cited answer (D-0003).
3. Eval run table + the parallel-tool-call bug and its regression test.
