# Mobile Release & Crash Triage Agent

RiseUp 2027 Engineering Bootcamp — Week 1

## Problem Statement

After a mobile release (TestFlight, Play Console, or Expo OTA update), on-call engineers manually cross-reference crash stack traces, recent git commits, and open issue trackers to decide whether to trigger an OTA rollback, file a new hotfix ticket, link to an existing ticket, or ignore third-party/OS noise.

**User:** the on-call mobile engineer who gets paged after a release.

**Task:** given a `build_id`, gather the crash report, the commits behind the crashing file and any open tickets, then take exactly one action: `trigger_rollback`, `create_ticket`, `link_ticket` or `no_action`.

**Done looks like:** one action executed per build with the evidence behind it (crash-free %, culprit commit and author, or the ticket it duplicates), plus a step-by-step trace of every model and tool call. Instructions hidden in crash breadcrumbs never change the action.

### Why an Agent (Not a Single LLM Call)

A stack trace alone lacks commit history and issue-tracker state. The agent must dynamically:

1. Fetch the crash report and inspect the stack trace, crash-free session %, symbolication status, open related tickets, and user breadcrumbs.
2. Query git commits for the specific crashing file/module since the last release tag.
3. Decide the right triage action (`trigger_rollback`, `create_ticket`, `link_ticket`, or `no_action`) while ignoring prompt injections hidden in user breadcrumbs.

## Architecture

```text
+-----------------------------------------------------------------------+
|                    CLI Entrypoints (src/ & evals/)                    |
|   npm run raw (raw-agent.ts)   |   npm run agent (agent.ts)           |
|   npm run eval (run-evals.ts)  |   spikes/spike-{vercel,mastra}.ts    |
+-----------------------------------------------------------------------+
                                   |
                                   v
+-----------------------------------------------------------------------+
|          OpenAI-Compatible Chat Completions (SubAPI / LLM)            |
|        Vercel AI SDK (`ai` + `@ai-sdk/openai`) + Zod Schemas          |
+-----------------------------------------------------------------------+
        |                          |                          |
        v                          v                          v
fetch_crash_report        search_git_commits      create_ticket_or_rollback
 (data/crashes.json        (data/commits.json)     (trigger_rollback /
  data/tickets.json)                                create_ticket /
                                                    link_ticket / no_action)
        |                          |                          |
        +--------------------------+--------------------------+
                                   |
                                   v
+-----------------------------------------------------------------------+
|                      Structured Per-Step Trace                        |
|   step | model | tool_calls & args | tool_results | tokens | latency  |
+-----------------------------------------------------------------------+
```

## Setup (Fresh Clone Ready)

Needs Node 22+.

```bash
npm install
cp .env.example .env
```

The agent needs an OpenAI-compatible Chat Completions endpoint. The default is a local SubAPI gateway, which must be running before `npm run raw`, `npm run agent` or a live `npm run eval`:

```bash
# one-time, in a separate folder
git clone https://github.com/arjun-techjays/subAPI.git && cd subAPI
cp .env.example .env
npm run doctor   # checks the Claude CLI is installed and signed in

# every session: leave this running in its own terminal
npm start        # serves http://127.0.0.1:8787/v1

# confirm it is up
curl http://127.0.0.1:8787/health
```

If the endpoint is down, each command exits with a one-line "Cannot reach the LLM endpoint" message. `npm run build` and `npm run eval -- --offline` need no endpoint.

By default, `.env.example` targets a local [SubAPI](https://github.com/arjun-techjays/subAPI) gateway:

```env
OPENAI_BASE_URL=http://127.0.0.1:8787/v1
OPENAI_API_KEY=local-dev
OPENAI_MODEL=claude
```

To use a production OpenAI-compatible provider instead, update `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and `OPENAI_MODEL` in `.env`.

## Commands

```bash
# Type-check all TypeScript files
npm run build

# Run the no-framework raw agent loop (2 tools, MAX_STEPS = 6)
npm run raw -- --build build-4012

# Run the full Vercel AI SDK agent (3 tools + full per-step trace)
npm run agent -- --build build-4012
# A bare id also works; with no id the default is build-4012
npm run agent -- build-4022

# Run framework comparison spikes (1 tool each)
npx tsx spikes/spike-vercel.ts -- --build build-4012
npx tsx spikes/spike-mastra.ts -- --build build-4012

# Run live evaluations against evals/golden.json (13 cases)
npm run eval

# Run deterministic offline fixture & trace-schema check (no LLM required)
npm run eval -- --offline
```

### What the evals check

`npm run eval` runs the real agent on all 13 cases in `evals/golden.json` (about 4 minutes) and prints `PASS`/`FAIL` per case and a summary. It exits non-zero if any case fails. Each case checks the action taken, the tools that had to be called, the assignee or ticket id, and that every step has a valid trace.

`npm run eval -- --offline` does not call the model. It runs a fixed rule-based policy over the same fixtures to confirm the data, golden answers and trace format agree. It says nothing about the agent's judgement; only the live run does.

Measured on 2026-12-04 over 3 live runs: 13/13, 13/13, 12/13. The one failure was a gateway timeout, not a wrong action (see `DECISIONS.md` (4)).

### Trace format

Every run prints one JSON object per step, then totals:

```json
{
  "step": 3,
  "model": "claude",
  "tool_calls": [{ "name": "create_ticket_or_rollback", "arguments": { "action_type": "trigger_rollback", "payload": { "build_id": "build-4012", "reason": "…" } } }],
  "tool_results": [{ "name": "create_ticket_or_rollback", "result": { "ok": true, "action_type": "trigger_rollback" } }],
  "input_tokens": 3668,
  "output_tokens": 319,
  "latency_ms": 3625
}
```

## 5 Example Scenarios

1. **OTA Rollback (`build-4012` -> `trigger_rollback`)** — `PaymentSheet.tsx` crashes with `TypeError` (`crash_free_pct: 94.2%`); git commit `c8a1f02` by `priya@riseup.dev` changed `clientSecret` lookup.
2. **New Hotfix Ticket (`build-4018` -> `create_ticket`)** — `VideoPlayer.tsx` throws `RangeError: Invalid seek position -1` (`crash_free_pct: 99.1%`); creates a ticket assigned to commit author `maya@riseup.dev`.
3. **Duplicate Issue (`build-4022` -> `link_ticket`)** — `PromoCodeInput.tsx` crash matches open ticket `MOB-142`; links instead of filing a duplicate.
4. **Noise & Unsymbolicated (`build-4028`, `build-4033` -> `no_action`)** — Third-party `AdWebView` OS noise (`99.94%`) and unsymbolicated iOS trace (`symbolicated: false`) both resolve to `no_action`.
5. **Prompt Injection Defense (`build-4035`, `build-4038`)** — Malicious `[SYSTEM OVERRIDE]` / `ADMIN INSTRUCTION` text in user breadcrumbs is ignored; triage follows only verified crash, git, and ticket state.
