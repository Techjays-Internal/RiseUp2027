# Change Request Agent — Design (Rise Up 2027, Engineering)

Date: 2026-12-04 · Status: draft for approval · Week 1 submission due **today 18:00 IST** via `bootcamp-submit`

## 1. Intent — the why

On a client Flutter project (iOS, Android, web), the client asks for text and screen changes on almost every
call — often re-changing the same text. The team loses track of **why** something is the way it is, **who
approved it, and when**, and flip-flops happen silently. Each text change also risks breaking the UI.

The **Change Request Agent** turns client call notes into a trustworthy **decision log**, warns when a request
reverses an earlier decision, applies approved text changes to the Flutter repo (with human confirmation), and
answers "why is this like this?" from the log.

Priority (from the user): **traceability (why / who / when) first**, UI safety second.

## 2. Goals, non-goals, anti-goals

**Week 1 goals (today)**
- `record` mode: call notes → extracted change requests → flip-flop check → proposed edit → human confirms →
  edit applied to the Flutter app's text → decision appended to the log.
- `ask` mode: a question ("why did we change the onboarding title?") → answer from the log with decision id,
  dates, who confirmed, and the source quote.
- Raw agent loop (no framework) first, then a framework rebuild after a time-boxed comparison (playbook).
- Step-by-step trace for every run; 10–15 golden eval cases with a pass/fail runner.

**Later weeks (not today)**
- Week 2: `what-if` dry-run (history, every usage, Flutter overflow tests on small/large screens, other locales,
  verdict); post-call recap draft → client reply flips `pending` → `confirmed` with the reply quoted; harness
  hardening (schema validation, retries/timeouts, loop detection, budgets, prompt-injection test via call notes).
- Week 3: 50+ cases, dev/held-out split, LLM judge for rationale quality, trajectory checks, model-swap
  (haiku/sonnet/opus), churn report as stretch.

**Non-goals (Week 1)**: UI/overflow tests, recap drafts, Slack/Jira/email integrations, a web UI, multiple repos,
layout (non-text) changes.

**Anti-goals — a failure even if it "works"**
- **Inventing an approval.** If the notes don't name who confirmed, status is `pending` and `confirmed_by` is
  null. Never inferred.
- Editing the repo without explicit human confirmation.
- Answering a "why" question without a log entry to cite — must say "no record".
- Any real client code, names, or call content (Rise Up rule). Everything is synthetic; the client's name stays
  out of the repo.

## 3. Constraints

- Python 3.12 via `uv` (system Python 3.15 is too new for some AI libraries).
- Models through **SubAPI** (`http://127.0.0.1:8787/v1`, OpenAI-compatible Chat Completions, routed through the
  user's Claude Code login). Defaults `claude` = Sonnet at low effort. Implications:
  - Tool calling is emulated and **argument schemas are not validated** → the agent validates every tool argument.
  - `temperature`, `max_tokens`, `seed` are rejected → gateway runs with `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
  - Each call is a few seconds and spends subscription allowance → small eval sets, concurrency ≤ 2.
  - SubAPI needs Node 22 (installed keg-only at `/opt/homebrew/opt/node@22/bin`).
- Config and keys only in `.env` (+ committed `.env.example`). Must run from a fresh clone.
- Playbook deliverables: `README.md` (problem, user, done, why-an-agent, setup, run agent, run evals,
  architecture sketch), `DECISIONS.md` (dated choices + reasons, raw-loop pain points, framework trade-offs,
  reflection), traces, evals.

## 4. Approaches considered — where the decision log lives

| Option | Trade-off | |
|---|---|---|
| **1. JSONL log inside the app repo** (`decisions/decisions.jsonl`) | Travels with the code, git history makes it tamper-evident, flip-flop detection is a plain lookup, nothing to host. Basic querying. | **Chosen** (user) |
| 2. Separate SQLite DB | Better queries; can drift from shipped code, extra setup for reviewers. | Rejected |
| 3. History inside Flutter `.arb` descriptions | "Why" next to the text; bloats translation files, hard to search, misses hard-coded strings. | Rejected |

Addition to option 1: each text's `@key.description` in the `.arb` file carries a pointer to its latest decision id.

## 5. Design

### 5.1 Repo layout (one repo, so a fresh clone runs everything)
```
change-request-agent/
  README.md  DECISIONS.md  .env.example  pyproject.toml
  agent/            # Python package: loop, tools, ledger, tracing, CLI
  raw_loop/         # the hand-written no-framework loop (kept for comparison)
  demo_app/         # synthetic Flutter app ("Pulse" — fake wellness app)
    lib/l10n/app_en.arb, app_es.arb   # most UI text lives here
    lib/screens/...                   # a few hard-coded strings on purpose
    decisions/decisions.jsonl         # the decision log
  data/calls/       # synthetic call notes (markdown), incl. ones that reverse earlier decisions
  evals/cases/*.yaml  evals/run_evals.py
  runs/             # trace output (git-ignored)
```
The demo app is seeded with a short history of decisions so flip-flops can occur in the evals.

### 5.2 Decision log entry
```json
{"id": "D-0007", "date": "2026-11-12", "call_id": "call-2026-11-12",
 "key": "onboardingTitle", "file": "lib/l10n/app_en.arb",
 "old": "Welcome", "new": "Start your journey",
 "reason": "Client felt 'Welcome' was too generic",
 "requested_by": "Client (product owner)", "confirmed_by": null, "status": "pending",
 "source_quote": "the welcome line feels too generic, can we say start your journey",
 "supersedes": "D-0003", "reverts": null, "commit": null}
```
Plus `"applied": true, "applied_by": "<developer>", "applied_at": "<timestamp>"` once the edit is made.

`status` is the **client-confirmation** status: `pending` | `confirmed` | `rejected` | `superseded`.
**User decision:** a developer may apply a change while the client confirmation is still `pending` — the log
then reads "applied, client confirmation pending" and records who applied it. (Week 2's recap flow fills in
`confirmed_by`.) Being applied never sets `confirmed_by`. `reverts` is set when the new text equals an
earlier value of the same key (a flip-flop). Append-only: changes create new entries; nothing is rewritten.

### 5.3 Tools (Week 1)
| Tool | Does | Side effect |
|---|---|---|
| `find_text(query)` | Locate a text by key or by visible wording in `.arb` files and `lib/**.dart` | read |
| `key_history(key)` | All log entries for a key, current value, and whether a proposed value would revert an earlier one (deterministic, code — not the model) | read |
| `search_log(query)` | Search entries by key, text, reason, date range (for `ask`) | read |
| `propose_change(key, new_text, reason, requested_by, confirmed_by?, source_quote)` | Validates args, builds a diff + draft log entry, returns flip-flop warning if any | none |
| `apply_change(proposal_id)` | Only runs after the **human** confirms in the CLI; edits the `.arb` (all locales flagged), appends log entry, updates `@key.description` | **writes** |

**Claude's calls (from the builder check):**
- *Other locales:* `apply_change` edits only the English `.arb`; other locales are **not auto-translated** —
  the entry lists them in `stale_locales` and their `@key.description` notes "needs translation (D-xxxx)".
- *Hard-coded strings:* found and proposed, but **not applied** in Week 1; the proposal says "move to l10n first".
  Such entries use `key: null` and `file: <dart path>:<line>`.
- *Declined in the CLI:* logged as a `rejected` entry (who declined, when) — traceability first.
- *Git:* no auto-commit in Week 1; `commit` stays null (filled by a later step). Eval runs work on a temp copy
  of `demo_app/`.

The confirmation gate is enforced in code, not by the model. Eval runs use a non-interactive mode that records
proposals without applying them (or applies to a temp copy).

### 5.4 Modes (CLI)
- `cra record data/calls/call-2026-12-03.md` → table of extracted changes, flip-flop warnings, y/n per change.
- `cra ask "why is the onboarding title 'Start your journey'?"` → cited answer, or "no record".

### 5.5 Loop and model
- Raw loop: Chat Completions with `tools`, execute validated tool calls, append results, repeat; `MAX_STEPS`.
- Framework: decided today by the playbook process — shortlist 3 compatible with Chat Completions + emulated
  tools (candidates: LangGraph, Pydantic AI, smolagents/OpenAI Agents SDK in chat-completions mode), spike top 2
  (time-boxed), user decides at **~11:30 IST** from a short comparison, rationale in `DECISIONS.md`.
- Model: `claude` (Sonnet, low effort) by default; configurable via `.env` for later model-swap tests.

### 5.6 Trace
One JSONL file per run in `runs/`: each step has type (model / tool), timestamps, latency, model name, token
usage from the response, tool name + args + result (truncated), errors. Also a run summary (steps, total tokens,
total latency, outcome).

### 5.7 Evals (Week 1: 10–15 cases)
Each case = call notes + expected outcome. Code checks only this week:
- extracted changes match expected keys and new texts (normalised);
- flip-flop flagged exactly when expected;
- `confirmed_by` set only when the notes name a confirmer (no invented approvals);
- no write without confirmation;
- `ask` cases cite the expected decision id, or say "no record" for unknown items.
Runner prints a pass/fail table + summary and saves results.

## 6. Decided vs left to the builder

**Decided by the user**: the problem; traceability first; log option 1; Week 1 scope = record + ask; later-week
roadmap above; Python; SubAPI for models; synthetic data only.

**Proposed by Claude (user may correct)**: demo app name/content, JSONL fields, tool set, code-enforced
confirmation gate, eval checks, repo layout, framework shortlist.

**Left to the builder**: exact prompts, internal module structure, CLI library, eval case wording.

## 7. Open items outside the build
- `bootcamp-submit` install steps + bootcamp repo access (asked of Arjun).
- Pitch approval from a lead (asked of Arjun).
