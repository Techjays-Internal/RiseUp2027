# Change Request Agent

**Rise Up 2027 · Engineering · Week 1 (Frameworks)**

Turns client call notes into a **traceable decision log** (what changed, why, who asked, who confirmed, when),
warns when a request **reverses an earlier decision**, and applies approved text changes to a Flutter app —
only after a developer confirms. It also answers *"why is this text like this?"* from the log.

> All data here is synthetic: a fake wellness app ("Pulse") and invented call notes. No client code or data.

---

## 1. Problem

**User:** a developer (or tech lead / PM) on a client-facing mobile + web project (Flutter: iOS, Android, web).

**Pain:** the client asks for copy and screen changes on almost every call — often re-changing the same text.
Weeks later nobody can answer *"why does it say this, who approved it, and when?"* Changes flip back and forth
silently, approvals live in someone's memory, and every edit risks breaking a screen or a translation.

**Task:** given the notes from a client call, the agent must
1. extract each change request,
2. find exactly where that text lives in the app (l10n key vs. hard-coded widget text),
3. check the decision history and **flag flip-flops** ("this undoes D-0003 from Nov 12"),
4. propose the edit and **ask the developer** before writing anything,
5. record the decision — with the client's confirmation **only if the notes say who confirmed it**
   (otherwise `pending`; the agent never invents an approval),
6. answer later questions ("why is the onboarding title 'Start your journey'?") with cited decision ids.

**Done (Week 1) looks like:** `cra record <notes>` produces correct decision entries and edits for a call;
`cra ask` answers from the log or says "No record" (read-only tools — it cannot write); every run leaves a trace; the golden set passes.

### Why an agent and not a single LLM call?
The work is a loop over facts the model doesn't have and must look up: *where* a text lives (search the code),
*what happened before* (search the log), *whether the edit is safe* (placeholders, hard-coded strings), and
*what the developer decides* (a human gate in the middle). Each step depends on the previous result — a request
like "change the button text" can't be resolved until the agent has searched and found several buttons, and a
flip-flop can't be detected without reading history. A single call would have to guess all of that; the agent
looks it up, and the irreversible parts (writes, approval status) are done by deterministic code, not the model.

### Five example inputs and expected behaviour
| # | Input (call notes say…) | Expected behaviour |
|---|---|---|
| 1 | "Change 'Unlock Pulse Plus' to 'Feel better with Pulse Plus'. Priya confirmed." | Decision for `paywallHeadline`, confirmed by Priya, applied; Spanish flagged "needs translation". |
| 2 | "Change the onboarding title back to 'Welcome'. Nobody signed off yet." | **Flip-flop warning: reverts D-0003**; status `pending`; applied only if the developer says yes. |
| 3 | "Quick UAT check-in, no changes today." | No decisions, no edits — "No changes requested." |
| 4 | "Change the button text to 'Let's go'." | Several buttons match → **Unresolved**, nothing edited. |
| 5 | "Hey instead of Hi in the greeting, keep the name." | Edit keeps the `{name}` placeholder; a version that drops it is refused by code. |

---

## 2. Setup

Requirements: macOS/Linux, **Python 3.12 via [uv](https://docs.astral.sh/uv/)**, **Node 22+**, the **Claude Code
CLI signed in**, and Flutter (only to build/analyze the demo app — not needed to run the agent).

**Model access — SubAPI (no API key needed).** Models are called through
[SubAPI](https://github.com/arjun-techjays/subAPI), a local OpenAI-compatible gateway that routes requests through
your signed-in Claude Code CLI.
```sh
git clone https://github.com/arjun-techjays/subAPI && cd subAPI
SUBAPI_DEFAULT_PROVIDER=claude SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true npm start   # Node 22+
curl -s localhost:8787/health
```
`SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true` lets frameworks send params like `temperature` without a 400.

**This project**
```sh
uv sync
cp .env.example .env    # optional — every setting has a default (see below)
uv run pytest -q        # 47 offline tests, no model calls
```
| Setting | Default | Meaning |
|---|---|---|
| `OPENAI_BASE_URL` | `http://127.0.0.1:8787/v1` | SubAPI (or any OpenAI-compatible endpoint) |
| `OPENAI_API_KEY` | `local-dev` | SubAPI placeholder; real key for a real provider |
| `CRA_MODEL` | `claude` | `claude` (Sonnet), `claude/haiku`, `claude/opus` |
| `CRA_MAX_STEPS` | `12` | hard cap on model calls per run |
| `CRA_APP_DIR` | `./demo_app` | the Flutter app the agent edits |

Keys and config live only in `.env` (git-ignored), never in code.

## 3. Run the agent
```sh
# Record a call: proposes each change, asks you y/N, edits the app, appends to the decision log
uv run cra record data/calls/call-2026-12-03.md --as "Sam (dev)"
uv run cra record data/calls/call-2026-12-04-flipflop.md --no      # dry run: everything recorded as rejected
uv run cra record data/calls/call-2026-12-04-ambiguous.md --yes    # auto-confirm (demos)

# Ask why something is the way it is
uv run cra ask "Why does the onboarding title say 'Start your journey'?"

# Engines: Pydantic AI (--engine fw, default) or the hand-written loop (--engine raw)
uv run cra record data/calls/call-2026-12-03.md --engine raw --yes
```
⚠️ `record` edits `demo_app/` and `demo_app/decisions/decisions.jsonl` in place. Reset with
`git checkout demo_app`, or point `CRA_APP_DIR` at a copy.

## 4. Run the evals
```sh
uv run python evals/run_evals.py --engine fw          # 12 golden cases, ~2.5 min at 2 workers
uv run python evals/run_evals.py --engine raw
uv run python evals/run_evals.py --only R02,A03 --model claude/haiku
```
Each case runs on a **fresh temp copy** of the app and log, with the developer auto-confirming, then is graded
by **code** (`evals/checks.py`): right keys and texts, flip-flop flagged with the right decision id, confirmer
only when named in the notes, nothing edited for ambiguous/unknown text, placeholders preserved, decision ids
unique, and for `ask` the right ids cited or "No record". Results → `evals/results/*.json`.

| Engine | Pass | Avg latency / case | Avg tokens / case |
|---|---|---|---|
| Pydantic AI (default) | 12/12 | 16.9 s | 17.0k |
| Raw loop | 12/12 | 16.4 s | 15.7k |

Model: `claude` (Sonnet, low effort) via SubAPI, 2 workers, 2026-12-04, final code. One run each — earlier runs
varied by ±6 s per case, so the engines are effectively tied on speed and cost. Tokens include the CLI's ~0.8k
prompt overhead per call.

Cases: `evals/cases.yaml` (R01–R09 record, A01–A03 ask).

## 5. Architecture

```
 call notes (.md)                         question
       │                                     │
       ▼                                     ▼
 ┌──────────────────────── cra (agent/cli.py) ─────────────────────────┐
 │  engine: raw_loop/loop.py  (hand-written)   │  agent/fw_loop.py      │
 │          model ⇄ tools ⇄ results, MAX_STEPS │  (Pydantic AI)         │
 └───────────────┬─────────────────────────────┴──────────┬────────────┘
                 │  every call ─► agent/trace.py ─► runs/*.jsonl
                 ▼                                         │ (model, tool, tokens, latency)
       agent/tools.py  — Toolbox: validates every argument (SubAPI doesn't)
   ┌─────────────┬──────────────┬──────────────┬────────────────┬─────────────────────┐
   find_text     key_history    search_log     propose_change   apply_change
   (repo_text)   (ledger:       (ledger)       confirmer only   ── HUMAN GATE (y/N) ──
   arb + .dart   flip-flop =                   if named in      lock → edit .arb →
                 code, not LLM)                the notes        append decision
                                                                     │
              demo_app/lib/l10n/app_*.arb  ◄─────────────────────────┤
              demo_app/decisions/decisions.jsonl (append-only)  ◄────┘
                 │
     models via SubAPI  (OpenAI Chat Completions → Claude Code CLI)
```
Key rule: **the model proposes, code decides.** Flip-flop detection, the "no invented approvals" rule, the
confirmation gate, placeholder safety and id allocation are deterministic code in `agent/tools.py`,
`agent/ledger.py` and `agent/repo_text.py`.

### Trace
Every run writes `runs/<timestamp>-<mode>.jsonl`: one line per model call (model, tokens in/out, latency, what it
asked for) and per tool call (name, args, result, latency), then a summary line (totals + outcome
`done` / `max_steps` / `error`). The CLI prints the trace path and totals at the end of each run.

### Decision log entry
```json
{"id": "D-0007", "date": "2026-12-03", "call_id": "call-2026-12-03", "key": "paywallHeadline",
 "file": "lib/l10n/app_en.arb", "old": "Unlock Pulse Plus", "new": "Feel better with Pulse Plus",
 "reason": "…", "requested_by": "Rahul (client marketing)", "confirmed_by": "Priya (client PO)",
 "status": "confirmed", "source_quote": "…", "supersedes": null, "reverts": null,
 "applied": true, "applied_by": "Sam (dev)", "applied_at": "…", "stale_locales": ["es"]}
```
`status` is the **client's** confirmation; `applied` is the **developer's** action — a change can be applied while
still `pending` client confirmation, and that is visible in the log.

## 6. Repo map
```
agent/        config, ledger, repo_text (find/edit text), tools (+ gate), trace, prompts, fw_loop, cli
raw_loop/     the hand-written loop (kept for comparison)
demo_app/     synthetic Flutter app + decisions/decisions.jsonl
data/calls/   synthetic call notes
evals/        cases.yaml, checks.py (graders), run_evals.py
tests/        offline unit tests (no model calls)
docs/         design + plan
DECISIONS.md  dated decisions, trade-offs, reflection
```

## Roadmap
- **Week 2 (harness):** "what if we change this?" dry-run (all usages, Flutter overflow tests on small/large
  screens, other locales, verdict); post-call recap → client reply flips `pending` → `confirmed`; retries with
  backoff for SubAPI timeouts; loop detection; cost/step budgets; harder injection cases.
- **Week 3 (evals):** 50+ cases with dev/held-out split, LLM judge for reason quality, trajectory checks,
  haiku/sonnet/opus swap, churn report.
