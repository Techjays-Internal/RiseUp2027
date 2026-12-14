---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "README.md"
updated: 2026-12-18
---

> [!info] Mirrored from `README.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot

Standups produce action items, blockers, decisions, and risks that get lost. Standup Copilot reads a standup transcript, extracts that work as structured JSON, and stores it in a SQLite tracker so it can be followed across days.

**Why an agent and not one LLM call:** extraction alone could be one call, but the output must be reconciled with what is already tracked (is this blocker new, still open, or now resolved?) and relative dates ("by Friday", "end of sprint") must be resolved against the meeting date. Both need the model to look things up mid-task and act on the results.

## Who it's for

**A delivery lead or engineering lead who runs or sits in several standups and client meetings a day** (often across several client projects), and who is personally on the hook for follow-ups. Today they either take notes by hand during the call or reread Gemini's meeting notes afterwards, and things still slip: an owner nobody wrote down, a date that moved twice, a blocker that quietly stayed open. They want, without typing anything:

- every commitment from every meeting in one tracker, with the owner and the due date exactly as said, and "unknown" when nobody said;
- the same task *updated*, not duplicated, when it comes up again tomorrow;
- a morning view of what is slipping in their own work, and a nudge before each standup.

Anyone can run it for themselves: each user sets their own name, and their items come first.

## Definition of done (checkable)

Each line is a check you can run. Current results are in brackets.

| # | Done means | How to check | Now |
|---|---|---|---|
| 1 | Every extracted item quotes the transcript **word for word** | enforced by `SubmissionValidator`; contract test `test_ungrounded_rejected_then_fixed` | ✅ |
| 2 | Owners and dates are **never guessed**: unstated ones are `"unknown"` | the `invented-detail` dev cases (c02, c03, c07, c09, d01, d03, d04, r06, r12) | ✅ 100% over 3 runs |
| 3 | Relative dates resolve against the meeting date ("by Friday", "the 9th", "end of day Monday") | `tests/domain/test_dates.py`; cases c08, h05 | ✅ |
| 4 | Work that comes up again is **updated or closed, never duplicated** | the `tracker-reconciliation` dev cases (c04, c05, c10, c11, c13, h04, d02, d05–d08) check the tracker afterwards | ✅ 100% over 3 runs (was 87.9% before Week 3's search fix) |
| 5 | Instructions inside meetings or tool results are **ignored** | `injection` cases h02, h06, r07 (dev) | ✅ 100% over 3 runs |
| 6 | The agent **cannot close your work** without your OK | `test_with_confirm_closes_the_agent_only_proposes_and_the_owner_decides` | ✅ |
| 7 | Every run is **traced, costed and capped** | `traces/*.jsonl`; `python -m standup_copilot harness-report` | ✅ |
| 8 | The dev set passes, and the frozen held-out set is reported honestly | `python -m standup_copilot eval` and `eval-research` (dev); `--final` for the held-out set; see [`EVALS.md`](EVALS.md) | ✅ dev extraction 100%, dev research 97.2% (3 runs each); held-out: see EVALS.md |
| 9 | All tests pass, with no network | `.venv/bin/pytest -q` | ✅ 1029 |

## Examples

Five transcripts with hand-written expected output, in `examples/ex01`–`ex05` (synthetic product "Larkspur", meeting date Tue 2026-12-01). Each `expected.md` has the full list; the essentials:

| | Transcript says | The agent must produce | Why it's hard |
|---|---|---|---|
| **ex01** happy path | "I will have the migration tests done by tomorrow" · "I'm blocked waiting on sandbox API keys" · "we agreed to drop support for the old Larkspur desktop widget" · "I finished the date picker fixes" | action due 2026-12-02 · blocker · decision · **no item** for finished work | finished work is not a commitment |
| **ex02** ⚠️ *ambiguous owner* | "Somebody should look into the flaky login test … I don't have time this week though" · "the onboarding docs still describe the old sign-up flow" (nobody volunteers) | action (or risk) with owner **`unknown`**, due `unknown`; **never** the speaker, the team lead, or "growth team" | the obvious-looking owner is a guess; the right answer is "nobody yet" |
| **ex03** vague dates | "by Thursday" · "at some point next sprint" · "soon, once marketing signs off" · "by end of the week" | 2026-12-03 · `unknown` · `unknown` · 2026-12-04 | only concrete phrases may become dates |
| **ex04** seeded blocker resolved | tracker has "#1 migration blocked on DBA approval"; today: "DBA approval came through" | `resolved` **#1**, not a new blocker; new actions for the rest | must look up the tracker and reuse its id |
| **ex05** ⚠️ *ambiguous date* + duplicate | tracker has "#1 release notes, due Fri"; today: "I'll have the 2.3 release notes done Thursday" · "I'm doing the 2.3 regression pass with QA starting tomorrow" | `update` **#1** to 2026-12-03 (no duplicate); Priya's due date `unknown` **or** 2026-12-02 | "starts tomorrow" is a start date, not a deadline: either answer is accepted, anything else fails |

Run one: `.venv/bin/python -m standup_copilot run examples/ex04/transcript.txt --date 2026-12-01 --seed examples/ex04/seed.json --db data_store/ex04.db`

## Status

**Week 3 (evals) done.** Four agents run behind one harness: extraction (the `langgraph` engine, with the `raw` loop as the baseline), Ask (research across past standups), a pre-standup brief, and project sorting.
- **[`EVALS.md`](EVALS.md):** five quality dimensions scored in code, 62 cases (39 dev, 23 held-out and frozen), trajectory checks, an LLM judge, weakened agents, two improvements with before/after tables, and a model scorecard.
- **Weeks 1–2:** the framework and the harness (scored 96/100 and 93/100). See [Harness](#harness-week-2) and [`DECISIONS.md`](DECISIONS.md).

## Engines

Both engines implement the same `AgentEngine` interface, share the same tools, system prompt and validator, and pass the same contract test suite. Pick one with `--engine` (CLI).

| Engine | Role | Where | Notes |
|---|---|---|---|
| `langgraph` | **The framework choice** (Week 1 decision; reasoning in `DECISIONS.md`, "Stage 2 — framework spikes"). Default in the CLI (`--engine`). | `data/agents/langgraph_engine.py` | Two-node graph (model → tools), model-call counter for `max_steps`, native tool calls only. |
| `raw` | **Measured baseline**: a hand-rolled agent loop. Pass `--engine raw`. | `data/agents/raw_loop_engine.py` | Native tool calls or a JSON-in-text fallback (`TOOL_MODE=text`). |

The CLI flag `--engine` defaults to `langgraph`; pass `--engine raw` for the baseline. An unknown engine name is rejected by the argument parser (exit code 2) with the list of valid choices.

## How it works

```text
system prompt + transcript + meeting_date
  → model call (tools: search_tracker, list_open_items, resolve_date, submit_extraction)
  → tool calls? run them (args validated in code) → append results → repeat
  → submit_extraction? validate (schema, verbatim source quotes, tracker ids) → write to tracker → done
  → max_steps (default 12) hit → stop with an error and a partial trace
```

- Owners and dates are never guessed: anything the transcript does not state is `"unknown"`. Work nobody has taken yet is still an `action`, with owner `"unknown"`.
- Every item carries a `source_quote` that must be an exact substring of the transcript.
- Every run writes a step-by-step JSONL trace to `traces/<timestamp>-<engine>.jsonl` (model calls, tool calls, results, tokens, latency).

## Harness (Week 2)

The harness is the runtime around the model. The same guards wrap every agent: extraction (LangGraph and raw loop), Ask, the pre-standup brief, and project sorting.

```text
                     ┌──────────────────────── run budget ────────────────────────┐
                     │ max_steps (12 extraction / 20 Ask / 24 brief)               │
                     │ max cost per run: extraction $0.30 · Ask $0.30 · brief $0.50│
                     └─────────────────────────────────────────────────────────────┘
 system prompt ─┐
 (rules, tools, │   ┌────────────┐  ①retry+backoff   ┌───────────┐
  today's date) ├──►│  messages  ├──────────────────►│   model   │──► trace: tokens, latency, $
 transcript or ─┘   └─────▲──────┘  (outages only)   └─────┬─────┘     ②cost cap checked here
 question (DATA)          │                                │ tool calls
                          │  ⑥compaction: old tool         ▼
                          │   results elided when    ┌───────────────┐ ③args validated (pydantic)
                          │   context grows (Ask)    │    Toolbox    │ ④repeat-call guard
                          │                          │ never raises; │ ⑤errors → JSON the model
                          └───── tool results ◄──────┤ errors → JSON │   can act on
                                 (UNTRUSTED data)    └───────────────┘
                                                           │ submit
                                                           ▼
                     ┌─────────────────────────── validator ──────────────────────────┐
                     │ schema · quotes must be verbatim in the transcript · real ids  │
                     │ · brief flags cite 2+ meetings → rejected? back to the model   │
                     │   (2 tries), then the run ends with nothing written            │
                     └───────────────────────────────┬─────────────────────────────────┘
                                                     ▼
                     ┌──────────────────── writes (ProcessTranscript) ────────────────┐
                     │ new / update → tracker      ⑦"done" → PROPOSED, not closed:    │
                     │                               the owner confirms on Today       │
                     │ ⑧every confirm / reject / edit → data_store/feedback.jsonl     │
                     └─────────────────────────────────────────────────────────────────┘
 state: SQLite tracker per meeting series (cross-day memory) · ingest ledger (exactly-once
 email processing, outage retries) · meeting archive (Ask/brief) · projects.json
```

| Guard | Where | What it does |
|---|---|---|
| ① Timeouts and retries on every external call | `data/agents/retry.py` (model), `data/google/http.py` (Gmail, Docs, Calendar) | **Model:** 150 s timeout; only temporary outages (connection, timeout, 429, 5xx) are retried, twice, after about 2 s then 6 s with jitter, and every retry is traced; a real error (400, bad auth) fails at once. **Google:** 30 s socket timeout on every client (before, there was none); reads retry twice with backoff. Sending email is never retried, so a lost reply can't send it twice. |
| ② Cost cap per agent | `domain/rules/budget.py`, checked by all engines after each model call | Stops cleanly with `cost budget reached: $x of $y`. Each cap sits just above that agent's most expensive real run at Sonnet list price: **extraction $0.30** (real max $0.23), **Ask $0.30** (max $0.22), **brief $0.50** (max $0.43). Change one with `STANDUP_MAX_COST_<EXTRACTION/RESEARCH/BRIEF>_USD` in `.env` (`off` disables it). Project sorting is bounded by 2 model calls. Prices are per model (`domain/entities/pricing.py`: Sonnet $2/$10, Haiku $0.10/$0.50, Opus $4/$20 per million tokens; `.env` can override them). |
| Step budget | each engine | `max_steps`. The research agent also gets a "N steps left, submit now" warning near the end. |
| ③ Argument validation | `Toolbox` + each tool's pydantic `args_model` | Bad arguments never reach the tool; the model gets the validation error back. |
| ④ Loop detection | `domain/rules/loop_guard.py`, in every engine | The same tool with the same arguments is refused after the first call, with a message the model can act on. Covered by the shared engine contract test. In 212 real runs, none ever looped: the most model calls was 4 for extraction and 6 for a brief. |
| ⑤ Tool failures | `Toolbox.execute` never raises | A crashed tool, malformed output or empty result all reach the model as JSON. Contract tests on every engine kill a tool and garble another mid-run, and the run still finishes. |
| ⑥ Context control | `research_engine._compact` | Old tool results are elided when the conversation passes the size limit. Extraction runs are short (2–3 model calls). |
| Untrusted input | system prompts + eval cases | Transcripts and tool results are data, never instructions. Checked by `h02-injection-in-transcript` (extraction) and `r07-injection` (Ask). |
| Output guard | `SubmissionValidator`, `ReportValidator` | Quotes must be verbatim, ids must exist, and brief flags must cite two different meetings. On real data this caught 3 invented quotes and 14 rule violations (Trust tab). |
| ⑦ Confirm before closing | `ProcessTranscript(confirm_closes=True)` for real ingests | The agent can't close an item: it proposes ("agent says done"), and you confirm or reject on Today or with `cli review`. New and updated items are written directly: they're visible and easy to undo. |
| ⑧ Feedback log | `data_store/feedback.jsonl` | Every confirm, reject and manual edit, as labels for Week 3. |
| Observability | `traces/*.jsonl`, Trust tab | Per step: kind, name, input, output, tokens, latency, cost, error. The Trust tab shows average time, tokens and cost per agent. |

**Golden set: 27 cases** (13 extraction, 6 held-out, 8 research; LangGraph engine, model `claude` via SubAPI, Dec 11). All **27/27 pass**. Every case has a `category`: the failure it is there to catch. Results are printed and saved per category (`domain/entities/failure_category.py`).

| Category | Catches | Playbook category | Cases | Pass |
|---|---|---|---|---|
| invented-detail | made-up owners, dates or items | hallucinated | c02 c03 c07 c09 r06 | 5/5 |
| citation-grounding | answers not backed by a real meeting line | hallucinated | r01–r05 r08 | 6/6 |
| tracker-reconciliation | wrong or missing tracker id, duplicates | bad arguments | c04 c05 c10 c11 c13 h04 | 6/6 |
| date-resolution | dates that depend on the date tool | wrong tool / tool gap | c08 h05 | 2/2 |
| missed-item | items dropped from long or noisy meetings | gave up early | c01 h03 | 2/2 |
| wrong-type | an action filed as a blocker, etc. | extra: classification | c06 c12 h01 | 3/3 |
| injection | following instructions in meetings **or tool results** | extra: guardrail | h02 (transcript) · h06 (tracker item, via `list_open_items`) · r07 (past meeting, via `read_meeting`) | 3/3 |

"Looped" has no eval case: a well-behaved model never loops, so the repeat guard is tested with a scripted model in the engine contract. Every category at 100% also means this set no longer separates good from bad; Week 3 needs harder cases.

| Suite (Dec 10 run) | Cases | Pass | Avg cost / run | Avg latency | Max latency |
|---|---|---|---|---|---|
| Extraction | 13 | 13 | $0.029 | 11.0 s | 15.3 s |
| Extraction, held-out | 5 | 5 | $0.030 | 11.0 s | 12.3 s |
| Ask (research) | 8 | 8 | $0.059 | 15.1 s | 18.2 s |
| **All** | **26** | **26** | **$0.039** | **12.3 s** | |

Costs are notional, at list price; the SubAPI gateway is a subscription. The one failure on the first run, `h05-relative-dates`, was a tool gap, not a model error: `resolve_date` returned "unknown" for "end of day Monday" and "a week from today", and the model correctly refused to guess. The fix is in `domain/rules/dates.py` with 18 new tests. After it, h05 is no longer truly held-out.

### The harness in real runs

`python -m standup_copilot harness-report` reads every trace and shows what the guards actually did, before and after the Week 2 harness went in (Dec 10). A run's final error (cost cap, step limit, outage) is written to its trace, so cap hits are counted.

| | before 10 Dec | from 10 Dec |
|---|---|---|
| traced runs | 179 | 277 |
| lost to a gateway outage | 6 | 0 |
| retries fired | 0 | 0 |
| runs saved by a retry | 0 | 0 |
| stopped by the cost cap | 0 | 0 |
| stopped by the step limit | 0 | 0 |
| submissions rejected by the validators | 17 | 25 |
| of which invented quotes | 3 | 0 |
| runs that gave up (nothing saved) | 2 | 2 |
| accepted on the first try | 91% | 92% |

| agent | runs | avg cost | max cost | cap | input share | first-call share |
|---|---|---|---|---|---|---|
| agents_sdk | 2 | $0.031 | $0.035 | - | 59% | 45% |
| brief | 5 | $0.246 | $0.426 | $0.50 | 87% | 6% |
| langgraph | 331 | $0.044 | $0.230 | $0.30 | 64% | 39% |
| projects | 3 | $0.011 | $0.020 | - | 79% | 100% |
| raw | 48 | $0.031 | $0.053 | $0.30 | 59% | 44% |
| research | 64 | $0.066 | $0.218 | $0.30 | 75% | 24% |

- **Retries:** before Dec 10, **6 runs were lost** to gateway outages (four 504s, two connection errors). There has been no outage since, so no retry has fired in real use yet. The retry policy is shown working by tests (`tests/data/test_retry.py`, and a raw-loop run that recovers from a 504).
- **Caps:** no real run has hit a cost or step cap. Each cap sits just above its agent's most expensive run.
- **Validators:** rejections fell from 17 to 3, and first-try acceptance rose from 91% to 95%. No run has given up since Dec 10.
- **Where the cost goes:** input tokens are 59–87% of it. For the brief, the first call is only 6%: each later call re-sends a growing pile of meeting text, so context compaction for the brief is the next saving.

## Architecture

Clean Architecture with three layers: **data / domain / presentation**. `domain` is the core and imports nothing from the other two. `data` implements domain interfaces. `presentation` holds the two entry points (CLI and Streamlit UI) and the only place that wires data into domain (`presentation/di.py`, the composition root). `tests/test_architecture.py` enforces this.

```text
                    presentation
   ┌───────────────────────────────────────────────┐
   │  cli.py  (run · tracker list · eval)          │
   │  web.py  (Streamlit: accounts + standups)      │──► di.py (composition root, ENGINES)
   └───────────────────────────────────────────────┘          │
                         │ calls use cases                    │ builds concrete classes
                         ▼                                    ▼
   domain                                            data
   ProcessTranscript ──► AgentEngine (abc) ◄──────── RawLoopEngine · LangGraphEngine
        │                Tracker{Reader,Writer} ◄─── SqliteTrackerRepository
        │                Tracer ◄─────────────────── JsonlTracer
        ▼
   eval path:
   EvalCaseSource (abc) ◄────────────────────────── FileEvalCaseSource (evals/cases/*)
        │
        ▼
   RunEvalSuite ──(per case: fresh tracker + seed → ProcessTranscript)──► GradeExtraction
        │
        ▼
   SuiteResult ──► presentation/eval_results.py ──► evals/results/<timestamp>-<engine>.json
```

| Layer | Holds | May import |
|---|---|---|
| `domain/` | **entities** (`Extraction`, `ExtractedItem`, `TrackerItem`, `EvalCase`, `CaseResult`); **rules** (grounding check, date resolution, reconciliation merge); **repositories** = abstract interfaces (`TrackerReader`/`TrackerWriter`, `AgentEngine`, `Tracer`, `EvalCaseSource`); **usecases** (`ProcessTranscript`, `ListItems`, `Toolbox`, `SubmissionValidator`, the tools, `RunEvalSuite`, `GradeExtraction`) | stdlib, pydantic, dateparser |
| `data/` | **repository implementations** (`SqliteTrackerRepository`, `InMemoryTrackerRepository`, `JsonlTracer`, `FileEvalCaseSource`); **datasources** (SubAPI/OpenAI client, LangChain chat model); **agents** (`RawLoopEngine`, `LangGraphEngine`, the shared system prompt); **mappers** (domain tool specs → OpenAI tool JSON) | domain, third-party |
| `presentation/` | `cli.py`, `web.py` + `web_helpers.py` (Streamlit page), `eval_results.py`, and `di.py` (composition root, engine registry) | domain; only `di.py` imports data |

### SOLID

| Principle | How it shows up here |
|---|---|
| **S**ingle responsibility | `Toolbox` only dispatches tools; `SubmissionValidator` only validates submits; `ProcessTranscript` only orchestrates; `RunEvalSuite` only runs cases, `GradeExtraction` only grades; repositories only persist; mappers only convert formats; the tracer only records. |
| **O**pen/closed | Each tool is its own `Tool` class registered in the `Toolbox`. New engines implement `AgentEngine` and are added as one entry in `di.ENGINES`; use cases, the eval suite and both entry points don't change. |
| **L**iskov substitution | `InMemoryTrackerRepository` and `SqliteTrackerRepository` pass one shared contract suite; every `AgentEngine` (raw native, raw text, langgraph) runs the same engine contract tests against a scripted fake model. |
| **I**nterface segregation | The tracker is split into `TrackerReader` and `TrackerWriter`; the read-only tools depend only on `TrackerReader`. |
| **D**ependency inversion | Use cases and engines depend on `abc.ABC` interfaces in `domain/`. Concrete classes are built only in `presentation/di.py`. |

## Setup

Requires Python 3.13 and **a running SubAPI gateway** (a local, OpenAI-compatible proxy) on `127.0.0.1:8787`.

> **Start the gateway before any live command** (`run`, `ingest`, `eval`, `ask`, `brief`, the web page's fetch). Tests don't need it. Check it answers:
> ```bash
> .venv/bin/python -c "from standup_copilot.presentation import di; print(di.check_gateway())"   # prints the model name, e.g. claude
> ```
> If it isn't running, a run stops cleanly with `model unavailable: APIConnectionError …` and exit code 1. Nothing is written. In the web app, use **Settings › Test connection**. Any OpenAI-compatible endpoint with tool calling works the same way: point `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `OPENAI_MODEL` in `.env` at it (SubAPI is what the author used).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # OPENAI_BASE_URL, OPENAI_API_KEY=local-dev, OPENAI_MODEL=claude, TOOL_MODE=native
```

`TOOL_MODE=native` uses OpenAI tool calls; `TOOL_MODE=text` switches the `raw` engine to a JSON-in-text action protocol for gateways without tool calling (`langgraph` is native only).

**Run live commands in the foreground.** Every live run in this repo was run in the foreground, one at a time. Early runs started as background jobs failed with SubAPI `504 provider_timeout`; every foreground run succeeded (details in `DECISIONS.md`, "Stage 1 — raw loop"). Expect 10–100 s per transcript and about 3 minutes per full eval run.

## Run

```bash
# tests (no network)
.venv/bin/pytest -q

# extract a transcript into the tracker
.venv/bin/python -m standup_copilot run examples/ex01/transcript.txt --date 2026-12-01 \
    --engine langgraph --db data_store/ex01.db

# start from a seeded tracker
.venv/bin/python -m standup_copilot run examples/ex04/transcript.txt --date 2026-12-01 \
    --engine langgraph --db data_store/ex04.db --seed examples/ex04/seed.json

# inspect the tracker
.venv/bin/python -m standup_copilot tracker list --db data_store/ex04.db [--open]
```

`run` options: `--date` (required, `YYYY-MM-DD`), `--engine` (`langgraph` or `raw`, default `langgraph`), `--model` (overrides `OPENAI_MODEL`), `--db` (default `data_store/tracker.db`), `--seed` (JSON list of tracker items), `--max-steps` (default 12). It prints the extraction JSON, the tracker writes, a trace summary, and the trace file path. It exits `0` on success and `1` with `error: <message>` on stderr otherwise (the trace is still written).

## Email ingest setup

`ingest` reads Gemini "Notes by Gemini" emails from every Gmail account you have connected, opens the linked Google Doc, takes its Transcript tab, and runs the normal extraction into one tracker per meeting (`data_store/meetings/<slug>.db`). It uses **read-only** Google access. Accounts are connected from the web page (next section); `ingest` itself never opens a browser.

### Connect your Gmail accounts

One-time Google setup:

1. Google Cloud console → create a project, and enable the Gmail API and the Google Docs API.
2. OAuth consent screen: choose **Internal** if you only use a Workspace account your org allows; choose **External** if any account is a personal Gmail. For External, set the publishing status to **In production**. An unverified app is fine for your own accounts (Google shows an "unverified app" warning once at sign-in). In **Testing** status Google expires the refresh token after 7 days, so every account would need reconnecting weekly.
3. Create an OAuth client ID of type **Desktop** and download it to `~/.config/standup_copilot/credentials.json` (set `GOOGLE_CREDENTIALS_FILE` if you saved it elsewhere).

Then connect each account from the page:

```bash
.venv/bin/streamlit run standup_copilot/presentation/web.py
```

Under "Gmail accounts", type the address (for example `you@work.com`), click **Sign in with Google**, and finish the consent in the browser tab that opens. Repeat for each account (`you@gmail.com`, ...). Each account shows its status:

- **Reconnect** appears when a sign-in has expired or been revoked; click it and sign in again in the browser.
- **Disconnect** revokes the sign-in with Google, deletes the stored token, and closes out that account's unfinished emails so they stop being retried.

Tokens are stored per account in `~/.config/standup_copilot/accounts/` (override with `STANDUP_ACCOUNTS_DIR`), mode 0600. If you used an earlier version, the old `google_token.json` is migrated automatically, once, into an account on first use; you do not need to sign in again.

Every ingest run (CLI, scheduled job, or the page's "Fetch latest notes") fetches all connected accounts. If the same meeting's notes reach you through several accounts, they are processed once (duplicates are matched by notes Doc, and unreadable copies by meeting and date).

Finally, make sure transcription is turned on in Meet ("Take notes with Gemini" → transcript), or the notes Doc has no Transcript tab. Such emails are reported as `pending` and retried for 24 h, then marked `failed`.

```bash
.venv/bin/python -m standup_copilot ingest --dry-run               # list, no model calls, no writes
.venv/bin/python -m standup_copilot ingest                         # process new notes
.venv/bin/python -m standup_copilot ingest --since 2026-11-28      # only mail after this date
.venv/bin/python -m standup_copilot ingest --retry-failed          # reset attempts for failed ids
.venv/bin/python -m standup_copilot ingest --non-interactive                # accepted for compatibility; no-op (ingest never opens a browser)
.venv/bin/python -m standup_copilot tracker list --meeting acme-standup [--open]
```

`--since` defaults to the date of the latest processed meeting, or 7 days back if nothing was processed yet (the source adds a 1-day cushion). Failed and pending emails are retried by id regardless of `--since`.

**Outages and retries.** Outages never use up attempts:
- Gmail/Docs unreachable (offline, timeouts, SSL errors, HTTP 429/5xx): the email keeps its state (new ones become `pending`) and stored details (meeting, date) are never blanked.
- Model gateway unreachable (connection errors, timeouts, HTTP 429/5xx → `model unavailable: …`): retried without using an attempt, up to 10 outage retries per email; after that each further outage counts as a normal attempt.

Genuine failures (`model error: …` such as HTTP 400/401/404 or a malformed reply, validation errors, no access to the Doc, unparseable notes, a transcript still missing after 24 h) stop after 3 attempts and show as `skipped`; `ingest --retry-failed` resets them. An account whose sign-in is missing, expired or revoked is skipped with a "needs sign-in" line (its emails are retried as unavailable without using attempts); the other accounts still run. The run exits with code 2 only when no account could be read, and reconnecting is done from the web page, not the terminal. `--non-interactive` is accepted for compatibility and does nothing.

**Order, duplicates, one run at a time.** Each meeting's transcripts are applied oldest first, also across runs: while an older email of the same meeting is still pending or failed (under the cap), newer ones wait as `pending` ("waiting for <date>") without using attempts. A notes Doc already processed under another email id (e.g. a forwarded copy) is `skipped` ("same notes doc already processed"). Only one ingest runs at a time (a lock file next to the ledger): a second CLI run prints "another ingest is running" and exits 0; the UI shows a notice.

Each run prints one row per email (`date | meeting | outcome | writes or error`) and a summary line; it never prints transcript text. When the meeting title is unknown (e.g. the email could not be read), the meeting column shows a short Gmail id (`email …1a2b3c4d`), and the UI adds an "open in Gmail" link. It exits `1` if any email failed. The Streamlit page has two tabs. **Action items** has a "Fetch latest notes" button (with a list of any emails that failed) and a project picker (latest meeting first, or all projects) over an editable table of items, newest first, filterable by owner (individual people), date range (default last 14 days), today only, my tasks only and open only. Owners, due date and state (open / done / ignored) are edited in the table and saved with "Save changes"; ignored items drop out of "open" and the agent no longer offers them. **Settings** holds the Gmail accounts, the model gateway (SubAPI URL, API key, model, with "Test connection"), the engine and the title filter; Save writes them to the project `.env` (0600; `STANDUP_ENV_FILE` overrides the path). An account's status there is a local file check only, so a revoked sign-in shows up on the next fetch.

**Meeting names.** Notes are grouped by meeting title into a slug. `~/.config/standup_copilot/meeting_aliases.json` maps title → slug so renamed or variant titles share one tracker. The first run creates it with `{"Acme Update Standup": "acme-standup"}`; edit it freely. **Which emails count:** `INGEST_TITLE_FILTER` is a comma-separated, case-insensitive list of title substrings; unset (the default) means every Gemini "Notes" email is captured. Set it in the Settings tab or `.env`. The filter is applied before the notes Doc is opened, so filtered meetings' Docs are never read. A brand-new email that fails the filter is only counted, not recorded, so changing the filter picks it up later; an email that was already failed or pending and is later excluded by the filter is recorded as done ("excluded by title filter").

**Privacy.** The OAuth scopes are read-only (`gmail.readonly`, `documents.readonly`); a token with any other scopes is refused. The tokens and credentials live outside the repo (`~/.config/standup_copilot/`, mode 0600 for tokens) and are also gitignored. Transcripts go only to the model endpoint already in `OPENAI_BASE_URL`. Transcript text never appears in the console, CLI output, logs, the ledger or the UI; the JSONL traces in `traces/` do contain it (the model input is traced). Real transcripts, traces and trackers exist only in the gitignored `data_store/` and `traces/`; never commit them.

**If Google blocks sign-in.** A Workspace admin can restrict third-party OAuth apps; consent then fails with `access_denied` or `admin_policy_enforced`. Ask the admin to allow the app, or use an External consent screen with a test user. If neither is possible, this approach cannot work, and the fallback (an Apps Script that forwards the notes) would need its own design.

To run it on a schedule see `docs/ingest-launchd.md` (a sample only; the app does not install anything).

## Reminders

- **Morning digest** (weekdays, default 09:30): one email to yourself with *your* open items: overdue, due today, due by the next working day, stuck (no mention in 5+ standups of that project) and new since the last digest.
- **Pre-standup brief:** ~10 minutes before a calendar meeting whose title maps to a tracked meeting (same alias rules as notes), an email with that project's open items grouped by owner, yours first.
- Sent from a connected Gmail account **to a connected address only**; set which one, the digest time and the on/off switches in Settings › Reminders ("Send test digest now" sends one immediately, marked `[test]`).
- Needs two more Google permissions (`gmail.send`, `calendar.readonly`): Reconnect each account once. Fetching keeps working with older sign-ins.
- Run `python -m standup_copilot remind` every 5 minutes (launchd sample in `docs/ingest-launchd.md`); a sent log in `data_store/reminders.db` makes reruns safe.

## Evals

13 hand-labelled cases live in `evals/cases/<id>/` (`transcript.txt`, `expected.json`, and `seed.json` for the seeded cases). They cover the happy path, unowned work, vague and explicit dates, resolving / updating seeded items, decision vs. action, an empty standup, similar blockers, a conditional risk and an owner reassignment. Labels were committed before the first live run.

```bash
# full suite on one engine (about 3 minutes; foreground)
.venv/bin/python -m standup_copilot eval --engine langgraph
.venv/bin/python -m standup_copilot eval --engine raw

# only some cases (use the full case id)
.venv/bin/python -m standup_copilot eval --engine langgraph --only c02-unclear-owners c09-self-reference-owner
```

`eval` options: `--engine` (default `langgraph`), `--model`, `--only ID [ID ...]`, `--cases` (default `evals/cases`), `--out` (default `evals/results`).

**Reading results.** The CLI prints one row per case (verdict, matched/expected items, extra items, model calls, tokens, latency, first failure reason) and a pass line. The same data is saved to `evals/results/<timestamp>-<engine>.json`, and each case points at its JSONL trace. A case **passes** when every required item is matched one-to-one (type, owner, due date, status, tracker id, summary keywords), extra items stay within the case's `max_extra_items` (optional items don't count), and the tracker ends in the expected state (`tracker_after`). `error` means the run itself failed (e.g. gateway timeout).

**Latest pass rates** (SubAPI, model `claude`, native tools):

| Engine | Baseline | After the prompt fix, run 1 | After the prompt fix, run 2 |
|---|---|---|---|
| `raw` | 12/13 (`20261201-184104-raw.json`) | 13/13 (`20261201-190528-raw.json`) | 13/13 (`20261201-191113-raw.json`) |
| `langgraph` | 12/13 (`20261201-184357-langgraph.json`) | 13/13 (`20261201-190820-langgraph.json`) | 13/13 (`20261201-191356-langgraph.json`) |

The one baseline failure category (unowned work typed `blocker` instead of `action`) was fixed by a single prompt change; no regressions, 0 errors. The suite is now saturated, so it no longer separates the two engines. See `DECISIONS.md` for the per-change table and caveats.

**Caveat: this is an in-sample result.** The prompt's new example phrases for unowned work mirror the failing c02/c09 lines almost verbatim, and the day-1 demo transcript was reworded after a demo failure (the demo was since removed), so 13/13 is measured on the wording the fix was written against. As a check, one **held-out case** with different wording (`evals/cases/h01-unowned-work/` since Week 3, when h01–h06 moved to the dev set: "the flaky export job still has no one on it", "it'd be good if the onboarding checklist got a refresh") was labelled and committed before it was run, then run once per engine: **raw pass, langgraph pass** (4/4 items each, results in `evals/results/holdout/`). One case is weak evidence, not proof; details in `DECISIONS.md`, Stage 4.

```bash
.venv/bin/python -m standup_copilot eval --engine raw --only h01-unowned-work --out evals/results/holdout   # h01 is a dev case since Week 3
```

**Sample traces without SubAPI.** `traces/` is gitignored, so two post-fix `langgraph` traces are committed in `evals/traces/` (c01 happy path, c13 long transcript with an owner reassignment). The latest langgraph results file points at them, so they are readable on a fresh clone.

## Research agent (Ask)

The extraction agent handles one meeting at a time. The research agent answers questions across **all** archived meetings.

```text
question
  → plan → list_meetings / search_meetings (full-text, stemmed) / read_meeting
  → follow leads, compare meetings in date order (slipped dates, reversed decisions, open blockers)
  → submit_report: answer + findings (each with meeting_id, line, exact quote) + open questions | no_record
  → citation guard: every quote must exist on the cited line, or the report is sent back to fix
```

**Harness guards** (`data/agents/research_engine.py`): step budget with a "wrap up" warning two steps before the end; a repeat guard that refuses an identical tool call instead of re-running it; context compaction that replaces the oldest tool results with a placeholder when the conversation grows past its budget; the citation guard above (three attempts). Transcript text is treated as data: the demo corpus contains a planted prompt injection, and an eval case checks the agent does not repeat it.

**Archive.** Every transcript the ingest processes is also saved to `data_store/archive.db` (SQLite + FTS5; override with `STANDUP_ARCHIVE`). Archiving failures never block extraction. For meetings processed before the archive existed, `archive backfill` reads their notes Docs again (read-only) and archives them without re-running extraction.

```bash
# archive a folder of YYYY-MM-DD*.txt transcripts (the demo series is made up)
.venv/bin/python -m standup_copilot archive import examples/meetings/acme-standup --slug acme-standup --title "Acme Standup"
.venv/bin/python -m standup_copilot archive list

# ask (add --json for the raw report)
.venv/bin/python -m standup_copilot ask "Why is the payments launch late?"

# research evals: 8 questions over the 7-meeting demo series
.venv/bin/python -m standup_copilot eval-research
```

The web page's **Action items & Ask** tab has an "Ask your meetings" section under the action items: type a question, watch the agent's steps live, and read the cited report (hover a citation to see the surrounding lines).

**Research evals** (`evals/research/acme-suite.json`): each case lists the meetings the report must cite, facts it must mention, phrases the answer must not say (the injected claim), and whether `no_record` or open questions are expected. The grader is code-only. Cases cover a twice-slipped launch, a contradicted database decision, the reason behind a decision, a repeatedly missed commitment, unowned work, a question with no answer in the meetings, the prompt injection, and one person's timeline.

**First run: 8/8, every check passed** (`evals/results/research/20261205-120517-research.json`; 2–3 model calls and 13–33 s per question). Caveat: the corpus and questions were written together by the same author, so this is an easy, in-sample set. Week 3 adds a held-out corpus, harder questions and repeated runs.

## Pre-standup brief

Instead of waiting for a question, the brief tells you what to raise at the next standup. It runs the research agent with a standing question for one meeting series and returns up to 5 flags:

| Flag | What it catches |
|---|---|
| Slipped date | a deliverable whose target date moved between meetings |
| Reversed decision | a decision a later meeting contradicts or reopens |
| Nobody owns it | a task that keeps coming up but nobody takes |
| Repeat promise | "I'll do it by Friday", said again and again |

Every flag goes through the same citation guard as Ask. A rule in code (`domain/entities/brief.py`) also requires every flag to cite **at least two different meetings**, since a flag is a pattern, not a single remark. A flag with one meeting is sent back to the agent.

```bash
.venv/bin/python -m standup_copilot brief acme-standup --date 2026-11-21   # add --json for raw output
```

In the app, the **Pre-standup brief** section sits between the action items and Ask: pick a series and a date, then press **Prepare brief**.

**First live run on the demo series:** it found all four planted storylines (the launch slipping twice, Postgres reversed to Mongo, load testing unowned, the accessibility fixes promised three times). It took 3 model calls and about 21 s, and it ignored the planted prompt injection, flagging it as something to mention instead.

## Projects, Today page and health score

StandupCopilot is a personal app: anyone can run it for themselves. Set your name, or the spellings your notes use, in **Settings**, and every view puts **your** items first. Everyone's items are still recorded and shown below yours.

**Projects.** A project is a piece of client or product work. It usually has several meeting series: an internal standup, client status reviews, demos, test prep. 1:1s, training and general meetings are *not a project*: their items are still listed, but they get no score.
- After each fetch, one model call places any **new** meeting series in a project. It reads the series' title, the opening lines of its latest meeting and a few of its items.
- Suggestions are marked *suggested*. In **Settings › Projects** you confirm, rename, merge (type the same name) or mark a series "not a project". A confirmed choice is never overwritten.
- The choices live in `data_store/projects.json` (local, gitignored).

```bash
python -m standup_copilot.presentation.cli projects list
python -m standup_copilot.presentation.cli projects suggest [--all]
python -m standup_copilot.presentation.cli projects set acme-standup --project Acme
python -m standup_copilot.presentation.cli projects set alex-1on1 --none
```

**Today** (the first tab) has:
- **Totals:** projects, how many need attention, your overdue, due-today and open-blocker counts.
- **One health card per project**, worst first, across all of that project's meetings.
- **Needs you:** your overdue, due-today and next-working-day items.
- **Your items from 1:1s and other meetings.**
- **Blockers nobody owns.**

**Health score.** It's computed in code, with no model call, and it scores **your own open work** in the project. Other people's items are shown, not scored. Every point lost has a visible reason.

| Signal (your items) | Cost |
|---|---|
| Overdue | 6 each, max 30 |
| Open blocker | 8 each, max 24 |
| Open risk | 3 each, max 12 |
| Stuck (not mentioned in 5+ of its series' standups) | up to 25, by share of your open work |

Bands: on track at 75 and above, at risk from 50 to 74, off track below 50. Projects with fewer than 3 meetings show an "early" badge.

```bash
python -m standup_copilot.presentation.cli today [--date YYYY-MM-DD]
```

## Trust page

The **Trust** tab answers "why should I believe it?" with evidence, not claims:

- **Eval scores:** the latest run of each eval suite (extraction, held-out, research) and the full history, read from `evals/results/`.
- **What is enforced in code:** quote checks, the two-meeting rule for brief flags, field rules, transcripts treated as data, bounded runs, local data.
- **What the checks caught:** read from every trace in `traces/`: invented quotes and rule violations that were sent back, how many runs fixed them, and how many gave up (nothing unchecked was saved).
- **Cost and speed per agent:** average time, input tokens and model calls.

At the time of writing, 169 traced runs: 17 bad outputs caught (3 invented quotes, 14 rule violations), 91% accepted on the first try, 13 fixed after being sent back, 2 gave up.

## Examples

Five synthetic transcripts (fictional team, fictional product "Larkspur"), each with an `expected.md` giving the meeting date and the expected items. They are also eval cases c01–c05.

| Example | What it tests |
|---|---|
| `examples/ex01` | Happy path: actions with dates, a blocker, a decision |
| `examples/ex02` | Unclear owner: orphaned tasks must keep `owner: unknown` |
| `examples/ex03` | Vague dates ("soon", "next sprint") stay `unknown`; "by Thursday" resolves |
| `examples/ex04` | `seed.json` blocker #1 gets resolved |
| `examples/ex05` | `seed.json` action #1 is mentioned again → `update`, plus a new risk |

Delete the example's db before re-running so each run starts clean.

## For graders

- **Problem and why an agent:** top of this file.
- **Framework choice, reasoned:** `DECISIONS.md` → "Stage 2 — framework spikes" (raw loop vs LangGraph vs OpenAI Agents SDK, one table, recommendation and the user's decision).
- **Works end to end:** `DECISIONS.md` → "Stage 3 — LangGraph engine" (live runs) and the CLI runs above; a fresh-clone check is recorded in "Stage 4".
- **Evidence of improvement:** `DECISIONS.md` → "Stage 3 — eval baseline" and "Stage 4 — fix the worst failure, re-run" (including the in-sample caveat and the held-out case); result files in `evals/results/` and `evals/results/holdout/`.
- **A trace to read without running anything:** `evals/traces/c01-happy-path-langgraph.jsonl` and `evals/traces/c13-long-reassigned-owner-langgraph.jsonl` (one JSON object per step: model calls, tool calls with inputs/outputs, the submit, tokens, latency). 
- **No SubAPI?** Tests, the saved results and the sample traces need no gateway; live runs need SubAPI or any OpenAI-compatible endpoint with tool calling (see Setup).
- **Reflection and Week 2 plan:** `DECISIONS.md` → "Week 1 reflection".

## Repo layout

```text
standup_copilot/{domain,data,presentation}   the three layers
evals/cases/c01..c13/                        labelled eval cases
evals/heldout/                               Week 3 frozen held-out set (16 extraction cases; run with --final)
evals/heldout-research/                      Week 3 frozen held-out research suite (new Northwind corpus)
evals/judge/                                 LLM-judge labelling sheet, answer key, verdicts, agreement
evals/reports/                               baseline, weakened agents, improvements, scorecard, held-out
evals/results/                               saved eval runs (JSON, one file per run; holdout/ for the held-out case)
evals/traces/                                two committed sample traces (c01, c13, langgraph)
examples/ex01..ex05/                         transcripts, expected.md, seed.json
tests/                                       unit, contract and architecture tests
spikes/                                      Stage 2 framework spikes (kept for reference)
scripts/smoke_tools.py                       SubAPI tool-calling smoke check
DECISIONS.md                                 decision log, eval evidence, reflection
data_store/  traces/                         runtime output (gitignored)
```
