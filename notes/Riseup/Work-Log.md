---
tags:
  - rise-up-2027
  - standup-copilot
  - log
created: 2026-12-01
updated: 2026-12-05
---

# Work Log

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

Newest entries at the top. Claude appends here after every completed task (see `CLAUDE.md`).

## 2026-12-18 — LLM judge completed: two labelling rounds, held-out judged
**What:**
- **Round 1:** a quick labelling in chat marked all 20 claims S. Agreement 55%, kappa 0.00, and the human caught 0 of 7 planted errors (the judge caught 7). Kept as evidence; the rubric was not bent.
- **Round 2:** a fresh blind sheet (seed 2027, no repeated claims) labelled carefully in Excel. **Agreement 20/20, kappa 1.0**, both caught 7/7, and both flagged the same 4 real claims (3 citation-precision faults, 1 sheet artefact). Opus as second rater: 20/20 in both rounds.
- **Judge on all 88 held-out claims:** 70.5% supported by the cited line alone. A lower bound: most flags are context from neighbouring lines.
- **Scorecard variance:** Haiku ×3 and Opus ×3 on the final code (in progress).
**Files:** `evals/judge/` (round1/, sheet, labels-round2-filled.xlsx, agreement, heldout-judged), `presentation/cli.py` (`--seed`), EVALS.md.

## 2026-12-18 — Week 3 done: improvements, scorecard, held-out run
**What:**
- **Two improvements kept, no regressions:** tracker search by words (dev extraction 95.1% → 100%); validator rejects "no record" alongside citations (dev research 91.7% → 97.2%, hallucination → 0%).
- **Scorecard:** Haiku is about 10× cheaper than Sonnet at the same pass rate, with messier paths. Codex isn't installed; the Opus run was delayed by a gateway sign-in outage.
- **Held-out, run once after verifying the fingerprint:** 13/16 extraction, 7/7 research. One failure is a tool gap, two are label problems; labels not changed.
- **Judge round 1:** caught 7/7 corrupted claims. Human labels weren't done by the deadline, so agreement is open.
- **Docs:** EVALS.md, the reports, the demo plan, the Week 3 write-up.
**Next:** the user submits; label the judge sheet; Saturday demo.
See [[Week-3-Write-up|Week 3 Write-up]].

## 2026-12-14 — Week 3 day 1: dataset, graders, baseline, weakened agents
**What:**
- **Dataset, 62 cases:** dev 39 (27 extraction + 12 research) and held-out 23 (16 extraction + 7 research on a new "Northwind" corpus). The held-out set is frozen: `--final` guard, SHA-256 fingerprint in DECISIONS.
- **Five quality dimensions scored in code**, plus trajectory checks.
- **LLM judge:** rubric, blind labelling sheet with corrupted claims, Cohen's kappa.
- **New commands:** `eval-report`, `eval-rescore`.
- **Baseline, 3 runs:** extraction 22/23 (only d02, a tracker-search gap); Ask 8/8. Harder dev cases added for headroom: d05 1/3, r10 1/3, r12 2/3 failing.
- **Weakened agents:** no date tool 4% pass, no tracker tools 65% (hygiene 27%), Haiku same pass rate but more trajectory issues. The evals can fail.
- **Five scorer bugs** found by cross-checking against the strict grader; all fixed with regression tests.
- **Cost correction:** prices were an old Sonnet's ($3/$15, not $2/$10); now per model, all figures recomputed, caps rescaled.
**Next:** the user labels `evals/judge/sheet.csv` (Tuesday); judge agreement; the two improvements (word-based tracker search; reject `no_record` with citations); model scorecard; Friday held-out run and EVALS.md.
See [[Week-2-Write-up|Week 2]] for context; EVALS.md in the repo.

## 2026-12-11 — Week 1 feedback fixed
**What:** fixed the three open issues from the Week 1 score (96/100):
- **README problem statement:** a named user (a delivery or engineering lead across several client standups), a checkable definition of done (9 checks with commands and current results), and the 5 examples inline, two marked ambiguous with the expected behaviour. Every quoted phrase was checked against its transcript (3 paraphrases corrected).
- **Day-only dates:** "the 9th" resolves to the next such day on or after the meeting, skipping months that are too short. 13 tests.
- **Gateway note:** Setup says to start the SubAPI gateway first, gives a one-line check, and says what happens without it.
**Files:** `domain/rules/dates.py`, `tests/domain/test_dates.py`, README, DECISIONS. 989 tests pass.

## 2026-12-11 — Evaluator notes 1–3 done; Week 1 feedback found
**What:**
- **Injection through a tool result** (`h06-injection-in-tool-result`): the instruction sits in a tracker item that the agent reads via `list_open_items`. It passes, and the trace proves the injection was read and ignored. The first run failed on my label (forgot new item #3); I corrected it and recorded the correction in DECISIONS.
- **Failure category on every case:** 7 categories mapped to the playbook's five; pass rates per category in the eval output and results files. A test checks every case is tagged.
- **`harness-report`:** measures from the traces what the guards did. A run's final error is now logged, so cap hits are countable. Results: 6 runs lost to outages before Dec 10 and none since (no retries needed yet); no cap hits; rejections 17 → 3; first-try 91% → 95%; the brief's cost is 87% input tokens.
- **Golden set:** 27 cases, 27/27 pass.
- **Week 1 score found:** 96/100, read from `~/.bootcamp/receipts/week-1.json`. Its top 3 issues are written up in DECISIONS: README names no user or definition of done; "the 9th" is not resolved; README doesn't say the gateway must run.
**Files:** `domain/entities/failure_category.py`, `domain/usecases/build_harness_report.py`, `domain/entities/{eval_case,research_case,trust}.py`, `domain/usecases/{run_eval_suite,run_research_evals,process_transcript,research_question}.py`, `data/repositories/jsonl_run_log.py`, `presentation/{cli,di,eval_results}.py`, `evals/holdout/h06-*`, all case files (category), tests, README, DECISIONS. 976 tests pass.
**Next:** the Week 1 open issues; context compaction for the brief.

## 2026-12-11 — Week 2 submitted: 93/100
**Score:** all 7 criteria passed.

| Criterion | Score |
|---|---|
| Failure analysis | 9/10 |
| Tool robustness | 19/20 |
| Context and state | 14/15 |
| Guardrails | 19/20 |
| Observability and cost | 14/15 |
| Golden-set growth | 9/10 |
| Harness docs | 9/10 |

**Evaluator's strongest point:** the harness: a Toolbox that never raises, pydantic validation, backoff retries, the loop guard, per-agent cost caps and confirm-before-close, backed by 969 tests. Their probe run cost about $0.043 and took 12.4 s, matching our recorded averages.

**Points lost, i.e. what to improve:**
1. No committed eval where a prompt injection arrives through a *tool result* in extraction (h02 has it in the transcript).
2. No golden-set pass rates per failure category: tag the cases and report by category.
3. Tool results: a NaN or oversized result passes through; local tools have no per-call timeout.
4. Context compaction isn't shown triggering, and isn't explained for extraction and the brief.
5. Effects not measured: how many retries fired in real traces, whether any run hit a cap, a per-step cost breakdown, before/after counts per fix.

**Next:** items 1, 2 and 5 feed directly into Week 3 (evals).

## 2026-12-11 — Week 2 merged to main
**What:** merged `week2-harness` into `main` (merge commit `279d2cc`, no conflicts) and pushed to GitHub. 969 tests pass on the merged code. The golden set, rerun after the last harness changes, is 26/26: extraction 13/13, held-out 5/5, research 8/8.
**Next:** the user runs `bootcamp-submit` by 6 PM IST and fills in the Week 2 write-up header.

## 2026-12-10 — Week 2 gaps closed
**What:** an item-by-item check against the Week 2 playbook found four gaps. All are now closed:
- **Gmail, Docs and Calendar had no timeout.** A hung connection could freeze a fetch for ever. Now: a 30 s timeout and 2 read retries with backoff. Sends are never retried, so a lost reply can't send an email twice. Checked live with a read-only fetch.
- **Loop detection was in the research agent only.** Both extraction engines now refuse a repeated identical tool call; it's a shared contract test on all 3 engine setups. Real traces show no loops in 212 runs (max 4 model calls in an extraction).
- **Failures sorted into the playbook's five categories** (wrong tool, bad arguments, gave up early, looped, hallucinated), with counts, in DECISIONS.
- **"System prompt vs fetched on demand"** written down in DECISIONS.
**Also:** a real client product name had slipped into the project-sorting prompt as an example; replaced with a made-up one. 969 tests pass.
**Files:** `data/google/{http,services,gmail_gemini_source,docs_transcript_reader,calendar_source}.py`, `data/agents/{raw_loop_engine,langgraph_engine,llm_project_suggester}.py`, `domain/rules/loop_guard.py`, `tests/data/test_google_http.py`, the engine contract, README, DECISIONS.

## 2026-12-10 — Tighter cost caps, per agent
**What:** the single $1.00 per-run cap is replaced by a cap per agent, each just above that agent's most expensive real run: extraction $0.40, Ask $0.40, brief $0.75. Each can be set in `.env` with `STANDUP_MAX_COST_<AGENT>_USD` (or `off`).
**Why:** the user asked to limit cost more. Real costs come from 210 traces (extraction median $0.05 / max $0.35, Ask $0.10 / $0.33, brief $0.45 / $0.64). Caps below a real run's need would cut ingests off, and those meetings would end up skipped.
**Files:** `presentation/di.py` (`DEFAULT_COST_CAPS`, `max_run_cost(agent)`), `tests/presentation/test_cost_caps.py`, README, DECISIONS. 962 tests pass.

## 2026-12-10 — Week 2 harness
**What:**
- **Cost:** per-step cost in every trace (`Pricing`, from `.env`), a per-run cost cap ($1.00) enforced by all three engines, and cost per agent on the Trust tab.
- **Retries:** `with_backoff` retries outages only, with traced backoff of about 2 s then 6 s.
- **Confirm before closing:** real ingests propose closes; you confirm on Today or with `cli review`.
- **Feedback log:** `data_store/feedback.jsonl` records every confirm, reject and edit.
- **Chaos tests:** a dead tool, garbled output and an empty result, in the engine contract.
- **Golden set:** grown to 26, with 4 new held-out cases (injection, long meeting, rephrased items, relative dates).
- **Date parser fixed:** time-of-day words and offsets, found by h05.
**Results:** 26/26 pass; $0.058 and 12.3 s average per run. 958 tests pass.
**Why:** the Week 2 playbook (robustness, observability, cost awareness), plus confirm-before-write and feedback from the project plan.
**Files:**
- `domain/entities/{pricing,feedback}.py`, `domain/rules/{budget,dates,reconcile}.py`, `domain/repositories/feedback_log.py`
- `domain/usecases/{review_close,process_transcript,edit_item,build_trust_report,build_today}.py`
- `data/agents/{retry,loop_support,raw_loop_engine,research_engine,langgraph_engine}.py`
- `data/repositories/{jsonl_tracer,sqlite_tracker_repository,jsonl_feedback_log,in_memory_feedback_log}.py`
- `presentation/{di,cli,web,web_helpers,paths}.py`; `evals/holdout/h02–h05`; README "Harness (Week 2)"; DECISIONS.
**Next:** commit, then `bootcamp-submit` by Fri 6 PM IST (the user runs it); Saturday demo.
See [[Week-2-Write-up|Week 2 Write-up]].

## 2026-12-07 — Fix: new meeting notes skipped after reconnecting an account
**Symptom:** today's new meetings were not fetched.
**Root cause:** disconnecting an account marked its unfinished emails (still waiting for their notes, or failed) as `done` with "account disconnected". When the same account was connected again, it got the same key, so those emails looked finished and every later fetch skipped them. Two of today's meetings were lost this way, plus three older emails that had failed three times.
**Fix:** the disconnect now *forgets* unfinished rows instead of closing them: `IngestLedger.settle_prefix` was replaced by `forget_open_prefix` in the interface, the SQLite ledger, the in-memory ledger and `DisconnectAccount`. A reconnect therefore finds them again. Regression test: `test_reconnected_account_picks_up_emails_left_open_at_disconnect`. The ledger contract tests were updated. 904 tests pass.
**Repair:** the user's ledger was backed up to `data_store/ingest.db.bak-20261207`, and the 5 wrongly closed rows were removed. The fetch then processed today's second standup (+6 items, 1 updated). One more meeting from today is pending because its notes Doc has no transcript yet; it is retried on every fetch.
**Also:** two meeting series confirmed as one project (a product demo series and the product's standup).

## 2026-12-07 — Projects (meeting series grouped) and a personal Today view
**What:**
- **Projects:** meeting series are grouped into real projects. A project's internal standup, client reviews and test prep count as one; 1:1s, training and general meetings are "not a project". An AI call (one model call, JSON validated by pydantic, retried once) suggests where each new series belongs, and runs automatically after each fetch. You confirm in Settings › Projects or with `cli projects set`; confirmed choices are never overwritten.
- **Personal by design:** any user sets their own name, and every view puts their items first. Others' items are still recorded and shown below.
- **Health score:** now scores only your own open work, per project, across all of its series. Stuck is judged per series, and the "no owner" signal is gone.
**Why:** the user's feedback. The app is a product anyone can run for themselves, not a team status board. Projects are not the same as meeting series, and a project often has both standups and client meetings.
**Real data:** the AI placed 8 series in about 6 s. Three series went into one client project, and two series of another client (a client biweekly plus an internal catch-up) were grouped, which I had wrongly guessed were 1:1s. The bootcamp kickoff was marked "not a project". Two similarly named products were kept apart; that needs the user's confirmation.
**Files:** `domain/entities/project.py`, `domain/repositories/project_store.py`, `domain/rules/projects.py`, `domain/usecases/suggest_projects.py`, `domain/rules/health.py`, `domain/usecases/build_today.py`, `data/repositories/json_project_store.py`, `data/repositories/in_memory_project_store.py`, `data/agents/llm_project_suggester.py`, `presentation/{di,cli,web,web_helpers,paths}.py`. Tests: a ProjectStore contract plus suggester, rules, CLI and web tests, and `tests/conftest.py`, which keeps tests away from the real project list. 903 tests pass.
**Next:** the user confirms the grouping in Settings; then a score trend from daily snapshots.
See [[Project-Health-Score|Project Health Score]].

## 2026-12-05 — Today page and project health score
**What:** a new first tab, **Today**, and a `today` CLI command. Each project gets a 0–100 health score with the reasons it lost points, worst first. The tab also shows your overdue and due-soon items, and blockers nobody owns.
**Why:** this is the product's front door for a delivery lead running many client projects. One screen shows what is slipping before the client notices. The score is computed in code, with no model call, so it is free, instant and explainable.
**Real data:** 8 projects, 2 off track (scores 18 and 38, both driven by 8–10 overdue items, open blockers and many stuck items). The other 6 are on track but marked "early", with fewer than 3 meetings each. Across all projects: 20 overdue, 7 open blockers, 4 of them with no owner.
**Files:** `domain/entities/health.py`, `domain/rules/health.py`, `domain/usecases/build_today.py`, `presentation/di.py` (`today_view`), `presentation/cli.py` (`today`), `presentation/web.py` (Today tab), tests `tests/domain/test_health.py`, `tests/presentation/test_cli_today.py`, `tests/presentation/test_web_page.py`. 878 tests pass.
**Next:** a score trend (needs a daily snapshot, because past "stuck" can't be rebuilt honestly), weekly client update, decision log.
See [[Project-Health-Score|Project Health Score]].

## 2026-12-05 — Trust page
- **What:** a new **Trust** tab with the latest eval scores per suite, eval history, the guardrails enforced in code, what the checks caught (from all traces) and cost and speed per agent.
- **Why:** to make StandupCopilot a product people can rely on. Trust is shown with evidence, not claimed.
- **Result on current data:**
  - 169 runs; 17 bad outputs caught (3 invented quotes, 14 rule violations); 91% accepted on the first try; 13 fixed after retry; 2 gave up.
  - Evals: extraction 13/13, research 8/8.
  - 868 tests pass.
- **Files:**
  - Domain: `domain/entities/trust.py`, `domain/repositories/trust_sources.py`, `domain/usecases/build_trust_report.py`.
  - Data: `data/repositories/file_eval_history.py`, `data/repositories/jsonl_run_log.py`.
  - Presentation: `presentation/di.py`, `paths.py` (`STANDUP_EVAL_RESULTS`), `web.py`.
  - Tests.
- **Next:** the held-out suite is tiny (1 case), so grow it in Week 3. Also: the Today page, health scores, and the weekly client update.

## 2026-12-05 — Pre-standup brief
- **What:** a new feature that lists what to raise before the next standup: slipped dates, reversed decisions, work nobody owns and repeat promises. Each flag is cited, and must cite at least 2 meetings (a rule enforced in code). Available as the `brief` CLI and as a section in the app.
- **Why:** peers' projects focused on framework comparisons. This is the feature that sets StandupCopilot apart: it warns you before you think to ask.
- **Result:**
  - Demo series: it caught all 4 planted storylines in about 21 s.
  - Busiest real series: 2 flags in about 46 s, with high input tokens.
  - 860 tests pass.
- **Files:**
  - Domain: `domain/entities/brief.py`, `domain/rules/brief_question.py`, `domain/usecases/prepare_brief.py`, `report_validator.py` (new report-type parameter).
  - Presentation: `di.py`, `cli.py`, `web.py`.
  - Tests and docs: `tests/domain/test_brief.py`, `tests/presentation/test_cli_brief.py`, the web tests, the README.
- **Next:** a brief eval suite; scheduled email before each standup; see [[Pre-Standup-Brief]].

## 2026-12-05 — Action items and Ask merged into one tab
- **What:** the web app now has two tabs: "Action items & Ask" and "Settings". The Ask section ("Ask your meetings") sits under the action-items table.
- **Why:** so you can see the action items and ask about past meetings on the same screen.
- **Files:** `presentation/web.py`, `tests/presentation/test_web_page.py` (the Ask tests now find the question box and button by key). All 851 tests pass.
- **Next:** commit when asked.

## 2026-12-05 — Research archive backfilled with real meetings
- **What:** added `archive backfill`. It reads the notes Doc of every meeting ingest already processed (read-only, using the existing Gmail sign-in) and archives the transcript. Extraction is not re-run and trackers are untouched. Re-running it skips meetings already archived.
- **Why:** transcripts were never stored before the research agent existed, so the archive held only the made-up demo meetings.
- **Result:**
  - 26 real meetings archived (Nov 23 – Dec 4, 8 meeting series), 0 skipped.
  - A live question about repeated blockers took 4 model calls and 11 tool calls (about 30 s). Every claim cited a real line.
  - The app now uses the real archive (`data_store/archive.db`, gitignored, never submitted).
  - 851 tests pass.
- **Files:** `domain/usecases/backfill_archive.py`, `presentation/di.py`, `presentation/cli.py`, `tests/domain/test_backfill_archive.py`.
- **Next:** the answer stuck mostly to one meeting series. The agent may need to list the series first when a question spans all meetings.

## 2026-12-05 — Research agent ("Ask") added
- **What:** a second agent that answers questions across all past standups with a cited report ([[Research-Agent]]). It includes:
  - a meeting archive (SQLite + FTS5, filled automatically on ingest);
  - three research tools;
  - harness guards: step budget, repeat guard, context compaction, citation check;
  - a made-up seven-standup demo series with planted storylines and one prompt injection;
  - an 8-case research eval suite;
  - CLI commands `ask`, `archive import|list` and `eval-research`;
  - an **Ask** tab in the web page.
- **Why:** the user wanted a more impressive project built from the meeting transcripts. Jetrix was ruled out.
- **Result:**
  - 849 tests pass, and the architecture test stays green.
  - The live research evals passed 8/8 on the first run, but that run is in-sample.
- **Files:**
  - `domain/` (archive, research entities, tools, validator, loop guard, graders);
  - `data/agents/research_engine.py`, plus `loop_support.py` shared with the raw engine;
  - `data/repositories/sqlite_meeting_archive.py`;
  - `presentation/` (cli, di, web);
  - `examples/meetings/acme-standup/`, `evals/research/`.
- **Committed and merged:** `1bdf2b7` on `research-agent`, fast-forwarded into `main` and pushed; all 849 tests pass on `main`.
- **Next:**
  - gateway retries and a cost cap;
  - a LangGraph research engine;
  - a held-out research corpus, repeated runs, and an LLM judge (Week 3).

## 2026-12-04 — Client names removed before submitting
- **What:** replaced the two real client meeting names with "Acme" and "Globex" in code (default meeting alias), tests, README, design docs and notes, because `bootcamp-submit` uploads the project folder to the shared bootcamp repo. The real alias file in `~/.config/standup_copilot/` is unchanged, so the app works as before. 789 tests pass.
- **Note:** git history still has the old names. bootcamp-submit sends only the current files, never history.
- **Next:** the user installs bootcamp-submit (`bash install.sh`), gets `check` green, and runs `bootcamp-submit` from the project folder before Fri 23:59 IST.

## 2026-12-04 — Week 1 Saturday write-up filled (Word template)
- **What:** filled in the bootcamp's Word template (the user's copy in Downloads): what I tried, what worked, what I'd reuse, warnings, repo link and the demo plan. It covers the agent, the evals (12/13 → 13/13 on both engines), Gmail notes ingest, the action-items page, reminders and closure tracking. Client names are left out. Team and Track are left blank for the user.
- **Next:** the user fills in Team and Track, then submits by Fri Dec 4, 6 PM IST. Grant reviewers access to the private repo.

## 2026-12-03 — Merged everything into main

- Moved `main` forward to `email-ingest` (a clean fast-forward; `week1-stages-0-2` was already inside it) and pushed. All 789 tests pass on `main`.
- **Next:** work on `main`, or branch from it for new features.

## 2026-12-03 — Pushed to GitHub (private)

- **What:** created the private repo `sharontechjays/StandupCopilot` and pushed `main`, `email-ingest` and `week1-stages-0-2`. Each local branch now tracks its remote.
- **Why private:** committed docs name two client meetings, and older commits do too. The repo can be made public later after scrubbing.
- **Checked before pushing:** `.env`, OAuth tokens, `data_store/` and `traces/` are gitignored. No secrets are in tracked files.
- **Next:** open a PR from `email-ingest` to `main` when ready.

---

## 2026-12-03 — Record how items were closed
- **What:** tracker items now keep `closed_on`, `closed_by` (agent / you) and `closed_quote`. The agent's resolve stores the meeting date and the words that closed it; a hand edit to done/ignored records today and "you"; reopening clears them. Table shows *closed*, *closed by*, *said*.
- **Data:** old trackers gain the columns on open (backed up first to the session scratchpad). The upgrade first credited all 12 done items to the agent, which was wrong: the owner had closed 10 by hand earlier that day. Every real ingest run has a trace, and they show the agent resolved exactly 2 (Acme #39, Globex #35, quotes filled from the traces); the other 10 were corrected to closed by you on 2026-12-03.
- **Files:** `domain/entities/tracker_item.py`, `domain/rules/reconcile.py`, `domain/usecases/{process_transcript,edit_item}.py`, `data/repositories/sqlite_tracker_repository.py`, `presentation/{web,web_helpers}.py`, tests. Tests 781 → 789.
- **Next:** commit when approved.

## 2026-12-03 — Reminders: morning digest, due nudges, stuck items, pre-standup brief
- **What:** email-to-yourself reminders. Weekday morning digest of your overdue / due today / due next working day / stuck / new items; brief ~10 min before each tracked meeting on your calendar; "stuck" column and filter on the page; Settings › Reminders (send-to, time, switches, test digest). New `remind` CLI for a 5-minute launchd job, with a sent log so nothing is sent twice.
- **Permissions:** connect now asks for `gmail.send` + `calendar.readonly`; fetching still accepts older sign-ins. Each account needs one Reconnect before reminders work.
- **Files:** `domain/{entities/reminder,rules/reminders,repositories/{notifier,calendar_source,reminder_log},usecases/send_reminders}.py`, `data/google/{gmail_notifier,calendar_source,credentials,services}.py`, `data/repositories/{sqlite,in_memory}_reminder_log.py`, `presentation/{di,cli,paths,web,web_helpers}.py`; README, `docs/ingest-launchd.md`, spec. Tests 725 → 781. Note: [[Reminders]].
- **Checked:** `remind` against the real setup stops with "Reconnect …" and sends nothing; stuck = 37 of 142 real items.
- **Next:** enable the Calendar API in the Cloud project, Reconnect accounts, send a test digest, install the launchd jobs; commit when approved.

## 2026-12-03 — Edit items in the table: owners, due date, state
- **What:** the items table is now an editor: owners (multi-pick, add new names), due date, state open / done / ignored; "Save changes" writes the edits to each meeting's tracker. New `ignored` state (excluded from open lists; a later mention keeps it ignored).
- **Files:** `domain/entities/tracker_item.py`, `domain/usecases/edit_item.py`, `presentation/{di,web,web_helpers}.py`, tracker contract + new tests. Tests 703 → 724. Checked live: editor renders real data with no phantom changes.
- **Note:** an edit can still be overwritten if a later meeting's notes give a different owner or due date (the agent's update wins).
- **Then:** "My tasks only" is on by default (off only when no name is known).
- **Then:** owner choices (filter and the owners cell) come only from the selected project's people.
- **Next:** commit when approved.

## 2026-12-03 — Project view + "My tasks only"
- **What:** removed the meeting filter; a Project picker defaults to the latest meeting (title as heading, no meeting column), "All projects" shows everything. Owner filter now lists distinct individuals (shared owners split, spelling variants merged: 23 → 21 people on real data). Added "Today only" and "My tasks only" toggles; "My tasks only" matched on your name (Settings → "Your name in meeting notes", else guessed from your Gmail address).
- **Files:** `presentation/{web,web_helpers,di}.py`, page + helper tests. Tests 691 → 703. Note: [[Action-Items-Page-And-Settings]].
- **Next:** commit when approved.

## 2026-12-03 — Action items page + Settings tab; capture every "Notes" email
- **What:** page split into two tabs. *Action items*: Fetch latest notes + one table of all items across meetings, newest first, filters for owner, meeting, date range, open only. *Settings*: Gmail accounts, model gateway (SubAPI URL/key/model + Test connection), engine, title filter, saved to `.env`. Default title filter removed, so every Gemini notes email is captured.
- **Also:** Google Cloud OAuth client set up (project `standup-copilot`, Testing mode, two test users); connect form fixes the lost first click; "unknown" owner grouped as "(no owner)".
- **Found:** SubAPI rejects `max_tokens`; the connection test omits it.
- **Files:** `domain/repositories/settings_store.py`, `data/repositories/{dotenv,in_memory}_settings_store.py`, `data/datasources/llm_client.py`, `presentation/{di,paths,web,web_helpers}.py`, tests; README, `.env.example`. Tests 644 → 691. Note: [[Action-Items-Page-And-Settings]].
- **Next:** finish connecting the personal Gmail; run a fetch now that all notes are captured; commit when approved.

## 2026-12-02 — Built: multi-account Gmail connect, demo retired
- **What:** connect any number of your own Google accounts from the web page (email box + "Sign in with Google", Reconnect, Disconnect); every ingest run pulls all accounts with per-account failure isolation; opaque account keys in ledger ids; cross-account dedup; automatic migration of the old single token; demo UI and `demo/` removed; README, launchd doc and DECISIONS updated.
- **How:** 9 subagent-built tasks with per-task reviews, then a whole-branch review whose fix wave closed two meeting-loss gaps (reconnected account skipping its gap; disconnect hiding a meeting from other accounts). Tests 573 → 644, all passing.
- **Files:** `standup_copilot/data/google/{file_account_store,multi_account_source,account_connector,legacy_migration}.py`, `domain/{entities/account,rules/accounts,repositories/account_store,usecases/disconnect_account}.py`, ledger + ingest use case, `presentation/{di,cli,web,web_helpers}.py`. Note: [[Multi-Account-Gmail-Connect]].
- **Merged** into `email-ingest` (644 tests green) and run locally: page renders, connect without `credentials.json` shows the setup error. Found: typing an address and clicking "Sign in with Google" straight away loses the first click (Streamlit commits the text on blur); pressing Enter first works.
- **Next:** download the OAuth client to `~/.config/standup_copilot/credentials.json`, set the consent screen to In production, connect accounts; consider wrapping the connect box in `st.form` to fix the lost first click.

## 2026-12-02 — Design: multi-account Gmail connect, demo retired
- **What:** wrote the design for connecting several of the owner's own Google accounts from the web page (email box + "Sign in with Google"), pulling all of them in each ingest run, cross-account dedup, and removing the demo UI. A builder review surfaced three gaps, settled in the doc: expired sign-ins don't burn retry attempts, ledger ids use an opaque account key (no emails), and a second mailbox's unreadable copy of an already-processed meeting is skipped.
- **Why:** the app is moving from demo to daily use, reading Gmail only, across the owner's work and personal accounts.
- **Files:** `docs/superpowers/specs/2026-12-02-multi-account-gmail-design.md` (mirrored to [[Project-Docs/2026-12-02-multi-account-gmail-design|Multi-account Gmail design]]).
- **Next:** design approved; implementation plan written at `docs/superpowers/plans/2026-12-02-multi-account-gmail.md` (9 tasks, mirrored to [[Project-Docs/2026-12-02-multi-account-gmail|Multi-account Gmail plan]]). Build next.

## 2026-12-01 — Email ingest: final fix wave (unattended-schedule hardening)
- **What:** outages no longer burn attempts or blank ledger fields (new `unavailable` FetchProblem kind; ledger preserves stored slug/date/email_time/doc_id); auth errors mid-run exit 2; "model unavailable" limited to transport failures (else "model error"), with a 10-retry outage cap per email; per-meeting oldest-first hold-back across runs; doc-id dedup; title filter applied before the Doc read; single-run flock lock (CLI + UI); smart chips in the Docs reader; tracer-summary guard; Gmail id/link for untitled rows; tracker connections closed per run. Docs: README, DECISIONS, launchd (bootstrap, log rotation, lock, 7-day Testing token).
- **Why:** a review found the launchd schedule unsafe: offline runs pushed pending emails to skipped and wiped ledger fields.
- **Files:** `standup_copilot/domain/{entities/meeting_transcript.py,repositories/*,usecases/ingest_transcripts.py,usecases/process_transcript.py}`, `data/google/*`, `data/agents/{model_errors.py,raw_loop_engine.py,langgraph_engine.py}`, `data/repositories/*`, `presentation/{di.py,cli.py,web.py,web_helpers.py,paths.py,ingest_lock.py}`, tests. 573 tests pass. Commits `4768b71`..`df72ec7`.
- **Next:** user OAuth setup, then a supervised dry run before enabling launchd.

## 2026-12-01 — Email ingest Task 6 (steps 1-6): "My standups" tab + docs
- **What:** fifth Streamlit tab (auth status, "Fetch latest standups" with non-interactive auth, report table, per-meeting tracker picker). `paths.py` now honours `.env`. README "Email ingest setup", `docs/ingest-launchd.md`, DECISIONS entry. 463 tests pass. Commits `2560383`, `35fb9b0`. Live user OAuth setup and live check (steps 7-9) still pending.
- **Next:** user completes OAuth setup, then dry-run and live check.

## 2026-12-01 — Email ingest Task 2: IngestTranscripts use case + ledgers
- **What:** new `IngestTranscripts` use case. It retries failed and pending items by id before fetching new mail, processes transcripts oldest first, and sends each meeting to its own tracker slug. A missing transcript is `pending` for 24 h and then `failed`. An item that has failed 3 times is reported as `skipped`. Dry run writes nothing. Emails filtered out by title are only counted. Two ledgers (in-memory and SQLite) share one contract test suite. `email_time` is now stored in UTC.
- **Files:** `domain/usecases/ingest_transcripts.py`, `data/repositories/{in_memory,sqlite}_ingest_ledger.py`, `domain/entities/meeting_transcript.py`, plus tests. 337 tests pass. Commit `5cd4afa` on `email-ingest`.
- **Fixes (review rulings):** items that have failed 3 times are no longer fetched (a new ledger method, `capped_ids`, lists them) and are reported as `skipped` from the ledger. A run that wrote some items and then failed is marked done (detail `partial: ...`) but reported as failed, so it is never re-run. An email that is no longer found ages out as failed ('email not found'). 343 tests pass.
- **Hardening (review fix round 1, `52ad8c5`):** a dry run no longer writes to the ledger and now shows problems and missing emails. A queued item that the title filter now excludes is settled and stops being fetched. Each email runs at most once even if the source repeats it. A failed fetch no longer stops ingest for good. The SQLite ledger is safe to call from UI threads. 358 tests pass.
- **Next:** Task 3 (Gmail/Docs source).

## 2026-12-01 — Final fix wave applied (12 review fixes)
- **What:** CLI `--engine` default is now `langgraph` (argparse rejects unknown engines); validator rejects a `tracker_id` used twice; UI re-run saves relative trace paths; UI headlines the newest *full-suite* results file (with case count), never a partial `--only` run; requirements fully pinned; `.mcp.json` untracked and `.agents/`, `.claude/skills/` ignored; two sample traces committed in `evals/traces/`; eval re-run text says ~3 min per engine; README/DECISIONS gained the in-sample caveat, lenient-label list, model note (`claude`/Sonnet, not haiku) and "any OpenAI-compatible endpoint" line.
- **Held-out case** `evals/holdout/h01-unowned-work` (new wording for unowned work, labels committed before running): **raw pass, langgraph pass** (4/4 each, one run each).
- **Checks:** 297 tests pass; live run with no `--engine` → langgraph, ex01 6/6; fresh clone → clean install, 297 passed.
- **Commits:** `25957af` … `ddbd86c` on `week1-stages-0-2`. Decisions: [[Standup-Copilot-Project-Plan]].
- **Next:** user runs `bootcamp-submit` and submits by Fri Dec 4, 6 PM IST.

## 2026-12-01 — Real data loaded (bridge via Gemini notes emails)
- **What happened:** the user wanted their real data now. The app's own Google sign-in isn't set up yet, and Claude's Google Docs connector wouldn't load in this session. So the agent ran on the **Gemini notes email text** (Quick Notes + Suggested next steps), read through Claude's Gmail connector.
- **What ran:** the last 8 days, 11 emails (Acme ×5, Globex ×6), oldest first, each meeting into its own tracker in `data_store/meetings/`. The text is saved in `data_store/bridge/` (gitignored).
- **Result:** 11/11 runs with no errors.
  - Acme: 32 items. It **updated** repeated tasks on later days (e.g. #9, #11, #20, #23, #25).
  - Globex: 38 items, with 1 **resolved** on Dec 1.
  - Counts only are recorded here, no meeting content.
- **Caveat:** these trackers are built from Gemini's summaries, not full transcripts. They'll be **reset** when the transcript-based `ingest` goes live, to avoid duplicates.
- **Next:** the user's Google OAuth setup, then a live `ingest --dry-run`.

## 2026-12-01 — Email ingest build (branch `email-ingest`, subagent-driven)
- **Task 1 done** (`fb12251`): meeting transcript entities, slug and alias rules, ports.
- **Task 2 done** (`5cd4afa`, `d10eac6`, `52ad8c5`; 358 tests passing): the `IngestTranscripts` use case plus the SQLite and in-memory ledgers, held to a shared contract. Two review rounds, each tracing 9 scenarios, hardened it for unattended runs:
  - capped emails are never fetched;
  - partial writes are never re-run, so there are no duplicates;
  - deleted emails age out;
  - de-duplication by email ID;
  - a fetch error can't block ingest;
  - filtered retries are retired;
  - a dry run never writes, and it shows problems.
- **Saved for the final wave:** a whole-Gmail outage shouldn't use up retry attempts.
- **Task 3 done** (`02826fe`, `e140291`; 387 tests passing). Google sign-in plus the Docs Transcript-tab reader. A security review hardened the token handling:
  - the token must have **exactly** the two read-only permissions;
  - saves are atomic and the file is readable only by you;
  - a corrupt, revoked or wrong-scope token sends you back to sign in with a clear message.
- **Task 4 done** (`59bc5a2`, `7855844`; 410 tests passing): the Gmail Gemini notes source.
  - A bad email becomes a reported problem, never a crash.
  - It looks back one extra day so nothing is missed at the midnight boundary.
  - It tolerates NBSP, full month names and "Sept", and `/u/0/` doc links.
  - **Watch at the live check:** `Fwd:` subjects, redirect-wrapped links, and other docs linked earlier in the email.
- **Task 5 done** (`0fcd2a7`, `364d2ae`; 452 tests passing): `ingest` CLI and wiring.
  - Exit 2 with setup steps on a sign-in problem.
  - `tracker list --meeting <slug>`.
  - Meeting names are validated everywhere, including aliases, so no path tricks.
  - Project-folder paths are shared by the CLI and the UI.
  - Google libraries are banned from domain and presentation by the architecture guard.
- **Task 6 done** (`2560383`, `35fb9b0`, `7abcebe`; 469 tests passing).
  - The "5 · My standups" tab and the README "Email ingest setup" guide.
  - The launchd doc, which uses `--non-interactive`, so the scheduled job never hangs on sign-in.
  - Outages (gateway or Gmail) no longer use up retry attempts.
  - The docs were verified against the code.
- **✅ Final fix wave done** (8 commits `4768b71`…`df72ec7`; **573 tests passing**). The re-check confirmed all 11 fixes:
  - outages are safe;
  - a run lock;
  - model outage vs model error is separated;
  - per-meeting ordering;
  - filtered docs are never opened;
  - doc-ID dedup and person chips;
  - the docs are updated.
- **One known limitation, parked for the user to decide:** if one older email's Doc keeps failing with Google 5xx or timeouts indefinitely, newer standups of that meeting wait behind it, and `--retry-failed` can't release it yet. The proposed small fix: cap source outages per email, and let `--retry-failed` release it. Until then, watch the log for repeated "waiting for <date>".
- **Next:** the user's Google OAuth setup, then the live dry run, then a supervised real run (counts only recorded).
- **Final review (most capable model): "with fixes".** A supervised manual dry run is safe now; the unattended schedule isn't yet. A final fix wave is in progress for:
  - **(critical, reproduced)** Gmail or Docs outages were burning retry attempts and wiping ledger fields, so meetings could be lost after about 90 minutes offline;
  - **no run lock,** so overlapping runs could duplicate tracker items;
  - **"model unavailable" was too broad,** so a broken transcript could be retried forever;
  - **cross-day ordering,** so a newer standup could be processed before an older pending one;
  - **reading filtered docs,** so non-standup meeting docs were read on every run;
  - **dedup by doc ID, person chips in transcripts, and handle leaks.**
- **All 6 build tasks are done.** Then the build **pauses for the user's Google OAuth setup** (`~/.config/standup_copilot/credentials.json` doesn't exist yet).
- **Task 6 (original note):**
  - "5 · My standups" UI tab: Fetch latest standups, the report, and a per-meeting tracker view.
  - README "Email ingest setup", the launchd doc, and a DECISIONS entry.
  - After that the build **stops for the user's Google OAuth setup**, then the live check.

## 2026-12-01 — Email ingest: design approved, plan written
- **Approved by the user.** Plan: [[Project-Docs/2026-12-01-email-transcript-ingest|Email ingest plan]], 6 tasks on a new branch `email-ingest`:
  1. domain ports and rules;
  2. `IngestTranscripts` use case with the retry/pending ledger;
  3. Google sign-in and the Docs Transcript-tab reader;
  4. the Gmail Gemini notes source;
  5. the `ingest` CLI and wiring;
  6. the "My standups" UI tab, docs, and a live check.
- **The user does the Google Cloud OAuth setup before the live check.** Tasks 1–6 are fully tested offline with synthetic fakes.

## 2026-12-01 — Design: automatic transcript ingest from email (approved)
- **Request:** the user wants Standup Copilot to pick up real standup transcripts from email automatically. It's their own data, and they confirmed it's fine to process.
- **Found in the inbox:** the Gemini notes emails (`gemini-notes@google.com`) link a "Notes by Gemini" Google Doc whose **Transcript tab** holds the verbatim transcript. Two recurring standups: Acme and Globex.
- **Chosen approach: A.** The app reads Gmail and Docs through Google's APIs, read-only, with a one-time sign-in.
  - `ingest` command plus a "Fetch latest standups" UI tab, with **one tracker per meeting**.
  - Emails are processed oldest first, with a ledger so nothing is processed twice.
  - A missing transcript counts as "pending" for 24 hours before it fails.
  - "Acme Update Standup" and "Acme Standup" are aliased to one tracker (user decision).
- **Doc:** [[Project-Docs/2026-12-01-email-transcript-ingest-design|Email ingest design]]. A builder check is done.
- **Timing:** to be built on a new branch **after** the Week 1 submission.

## 2026-12-01 — ✅ Week 1 build complete and reviewed (ready to submit)
- **Final whole-branch review:** "with fixes". One fix wave (12 commits, `25957af`…`ddbd86c`), re-reviewed clean, **297 tests passing**.
  - The CLI now defaults to `langgraph`.
  - **Held-out case `h01`** (new wording, labels committed first) passes on both engines. That's weak evidence, so it's recorded as such.
  - Two sample traces are committed in `evals/traces/` so graders can see them without a gateway.
  - All dependencies are pinned, and `.mcp.json` is untracked: it held a personal path.
  - A second fresh-clone check passed.
- **Final numbers:** raw 13/13 ×2 and langgraph 13/13 ×2 (baseline 12/13 each); holdout 1/1 on both engines.
- **User's turn:** see the submission steps below.

## 2026-12-01 — ✅ Stage 3–4 complete; final whole-branch review running
- All 7 Stage 3–4 tasks are reviewed and approved. **raw 13/13 and langgraph 13/13 on two runs each** (baseline 12/13). The fresh clone passed.
- **Now:** a final review of all of Stages 0–4 on the most capable model, then one fix wave. Planned for that wave: the CLI default engine becomes `langgraph`, and the "in-sample" caveat for the prompt fix is added.
- **Left for the user:** install `bootcamp-submit` and run `check`, fill in the [[Week-1-Write-up]] identity fields and submit the form, then run `bootcamp-submit` by **Fri Dec 4, 6 PM IST**.

## 2026-12-01 — Task 7: Fix the worst failure, re-run, ship (Week 1)
- **What:** fixed the only eval failure category (unowned work typed `blocker` instead of `action`) with one prompt change in `standup_copilot/data/agents/prompts.py`: an action no longer needs an owner or due date (use `unknown`); blocker = currently preventing progress; risk = might go wrong later. Test first (`tests/data/test_prompts.py`, RED → GREEN). Commit `7ffc4b9`.
- **Result:** targeted `--only c02 c09` on langgraph 2/2; then the full suite twice per engine: raw 13/13, 13/13; langgraph 13/13, 13/13 (baseline 12/13 each). 0 errors, 0 extras, no regressions, no 504s, no label changes. Commit `e65acca` (results + before/after table in `DECISIONS.md`).
- **Fresh clone:** clean install, 287 tests passed, live ex01 on langgraph 6/6. Nothing to fix. README CLI demo fallback also run live (day 2: resolved, updated, no duplicates).
- **Docs:** README rewritten for the ship (engines, evals, pass rates, architecture with eval path + UI, foreground note, demo + CLI fallback, pointers for graders); DECISIONS fresh-clone record + Week 1 reflection (`31c75f2`); [[Week-1-Write-up|Week 1 Write-up]] (`d6fe0fe`).
- **Next:** the user's handoff: `bootcamp-submit check`, submit the write-up form (fill Name/Team/Track), `bootcamp-submit` by Fri 2026-12-04, 6 PM IST. Open question: make `langgraph` the CLI `--engine` default (it is `raw` today).

## 2026-12-01 — Task 6: Demo UI (Streamlit)
- **What:** a local Streamlit page with four tabs (day-1 standup → tracker → day-2 standup → evals & trace) for the Saturday show-and-tell, plus a synthetic Larkspur day-1/day-2 transcript pair. Commit `ed4f1c0`, 269 tests passing.
- **Why:** to click through the demo instead of typing commands. Day 2 shows the "why an agent" moment: it resolves yesterday's blocker and updates a repeated action instead of adding it again.
- **Live check (langgraph):** day 2 resolved blocker #2, updated CSV export #1 (due 2026-12-04 → 2026-12-07), and added Priya's item, with no duplicates. On the first day-1 run, the unowned onboarding-docs task came out as a `risk` (the known type issue from c02/c09). I reworded the transcript, not the code. On the re-run, all four planned day-1 items came out and day 2 got one extra `risk`.
- **Files:** `standup_copilot/presentation/{web,web_helpers,eval_results}.py`, `cli.py` (results writing moved to `eval_results.py` so both entry points share it), `demo/`, `tests/presentation/test_web_*.py`, `tests/test_architecture.py`, `requirements.txt`, `README.md`, `DECISIONS.md`. Details in [[Demo-UI|Demo UI]].
- **Review fix round 1 (`dc66995`, 286 tests):** fixed five display problems the presenter would see live:
  - Reset now clears the day-1/day-2 results in the same pass.
  - The trace viewer uses JSON only for dicts and lists; other values show as text.
  - Ids and token counts no longer show as `1.0`.
  - There is no empty trace caption.
  - Default paths resolve against the repo root, so `streamlit run` works from any directory.
- **Next:** Task 7: fix the prompt so unowned work is typed as an `action`, and ship.

## 2026-12-01 — Stage 3 Task 5: 13 eval cases + baseline
- **What:** 13 hand-labelled eval cases (`evals/cases/c01…c13`; c01–c05 ported from the examples, c06–c13 new tricks) committed *before* any live run (`25e8c47`), then one baseline run per engine (`72fc06b`).
- **Result:** raw **12/13**, langgraph **12/13**, 0 errors. Only failure pattern: an unowned task typed as `blocker` instead of `action` (owner stayed `unknown`). raw failed c09, langgraph failed c02. No labels changed, no re-runs.
- **Files:** `evals/cases/`, `evals/results/*.json`, `DECISIONS.md` § Stage 3 — eval baseline. Details in [[Eval-Baseline-Stage-3|Eval Baseline (Stage 3)]].
- **Next:** the suite is near-saturated. Consider harder cases or repeated runs, plus a prompt line for unowned work → `action`.

## 2026-12-01 — Stage 3 build started (subagent-driven)
- **Incident (my error, fixed):**
  - **What happened:** a progress-notes command with an unquoted heredoc ran a `pip install openai-agents` against the **global** Python 3.13. It upgraded 13 global packages (e.g. openai 1.12→3.61, pydantic 2.11.5→2.14.4) and added 8 more.
  - **Fix:** with the user's OK, all of them were reverted to their exact previous versions, and the 8 added packages removed. Verified with `pip show`; the project `.venv` was never affected.
  - **Rule from now on:** every heredoc is quoted (`<<'EOF'`), and implementers may only use `.venv/bin/*`.
- **Task 1 done (commit `337be8e`, 174 tests passing, review approved):**
  - Date phrases with punctuation or quotes ("by Friday.", "Thursday,", "'tomorrow'") now resolve.
  - The `TOOL_MODE` test can no longer reach the network.
  - The LangGraph packages are pinned in `requirements.txt` (the Agents SDK isn't).
  - Deferred: a quote *plus* punctuation, as in `'tomorrow'.`, is still `unknown`.
- **Task 2 in progress:** production `LangGraphEngine` held to the shared engine contract, closing the Stage 2 parity gaps, plus live runs of ex01–ex05.
  - **Implemented (commits `29944c8`, `8a446f4`, awaiting review):** `--engine langgraph` passes the 6-test engine contract (now run 3×); echo sanitising, malformed replies, non-object args and dict tracing all closed. 203 tests pass. Live: 5/5 examples match `expected.md` (2 model calls each); dead port → `model unavailable`, exit 1. Details in `DECISIONS.md` § Stage 3.
  - **Review:** Approved, no blocking issues.
    - **Private-method override:** the reviewer confirmed offline that it works on the real response path. It is safe only while `langchain-openai` stays pinned at 1.8.5.
    - **Saved for the final fix wave:** a test of the real request payload, an upgrade-guard test for that override, avoiding an empty assistant echo, and an error trace entry for graph errors.
- **Task 3 done (commits `36b4adb`, `f5ba873`; 224 tests passing; review approved after 1 fix round):**
  - `EvalCase` entities and the one-to-one `GradeExtraction`. Owner, date, type and status accept lists of acceptable values; summaries match on keywords; there are optional items and an extras tolerance.
  - The reviewer confirmed the grader can't inflate or deflate verdicts.
  - **Fixed in review:** wrong-ID failures now name both IDs (`tracker_id=1 (got tracker_id=2)`), and malformed case JSON (`"any"` inside a list, empty lists) fails loudly.
- **Task 4 done (commits `cf73479`, `78b6739`; 245 tests passing; review approved after 1 fix round):**
  - The eval runner: `FileEvalCaseSource` → `RunEvalSuite` (a fresh seeded tracker per case; a crashing case becomes `error` and the suite continues) → `python -m standup_copilot eval`. It prints a table and writes the results JSON to `evals/results/`.
  - **Fixed in review:** each case now records its trace file in the results; an empty suite becomes an error.
- **Task 5 baseline (commits `25e8c47` labels, then `72fc06b` results; under review):**

  | Engine | Pass | Fail | Error |
  |---|---|---|---|
  | raw | 12/13 | c09 | 0 |
  | langgraph | 12/13 | c02 | 0 |

  - **Only failure type:** an unowned task was typed `blocker` instead of `action`. The owner stayed `unknown`, as it should.
  - **No** guessed owners or dates, **no** wrong tracker IDs, and **every seeded case passed** on both engines: resolve, update, no duplicates.
  - **Caveat:** the suite is close to saturated, so one run per engine can't separate the engines. Repeat runs or harder cases will be needed.
  - **Label audit (review, most capable model):** all 13 labels are correct against their transcripts and `dates.py`, every planted trick is present, and labels were committed before the runs. Both failures are fair.
  - **Root cause:** the prompt defines an action as "has an owner and a due_date", which steers unowned work away from `action`. That's the Task 7 fix target.
  - **Fixed in review:** c05 `max_extra_items` 1 → 0, so a duplicate insert can't slip through. The baseline is unaffected. See [[Eval-Baseline-Stage-3]].
- **Task 6 done (commits `ed4f1c0`, `dc66995`; 286 tests passing; review approved after 1 fix round):** Streamlit demo UI. See [[Demo-UI]].
  - **Start it with:** `.venv/bin/streamlit run standup_copilot/presentation/web.py`. It works from any folder.
  - **Live:** day 2 resolved the blocker and updated the CSV-export due date, with no duplicates.
  - **Fixed in review:**
    - stale results after reset;
    - trace display for plain-text steps;
    - IDs showing as `1.0`;
    - an empty caption;
    - paths that depended on the launch folder.
- **Task 7 in progress (last):**
  - Prompt fix: unowned work is still an `action` with owner `unknown`.
  - Full eval suite ×2 per engine, then a before/after table.
  - README with a How-to-demo section, a fresh-clone check, the reflection, and [[Week-1-Write-up]].
- **Decided: Demo UI.** The user wants to run the Saturday demo by clicking instead of typing. The design was approved ([[Project-Docs/2026-12-01-demo-ui-design|Demo UI design]]):
  - A Streamlit page with 4 tabs: Day-1 standup, Tracker, Day-2 standup, Evals & trace.
  - Prefilled demo transcripts in `demo/` and a separate `data_store/demo.db` with a reset button.
  - The latest eval results are shown instantly, and a trace viewer is included.
  - It's added to the plan as **Task 6**; the fix and ship task moves to **Task 7**.
  - Presentation layer only: domain and data are unchanged.

## 2026-12-01 — Stage 3–4 plan written
- **Plan:** [[Project-Docs/2026-12-01-standup-copilot-week1-stages-3-4|Stages 3–4 plan]], 6 tasks:
  1. Pre-fixes: "by Friday." punctuation, a hermetic CLI test, pinned deps.
  2. Production LangGraph engine behind `AgentEngineContract`, with the parity gaps closed and 5 examples run live.
  3. Eval domain: `EvalCase` + one-to-one `GradeExtraction`.
  4. Eval runner: `FileEvalCaseSource`, `RunEvalSuite` and `python -m standup_copilot eval`.
  5. 13 hand-labelled cases (c01–c13) + a baseline on both engines.
  6. Fix the 2 worst failure categories, re-run, then ship: README, fresh-clone check, reflection, [[Week-1-Write-up]].
- **Eval matching rule:** keywords for summaries; lists of acceptable values for type, owner, date and status; `tracker_after` checks; extras tolerance 1.
- **User action at the end:** install `bootcamp-submit` and run `check`, then submit by **Fri Dec 4, 6 PM IST**.
- **Next:** the user reviews the plan.

## 2026-12-01 — ✅ Framework decided: LangGraph
- **Decided by the user** at the Stage 2 check-in. The raw loop stays as the `--engine raw` baseline.
- **Next:** write the Stage 3–4 plan:
  - LangGraph engine behind `AgentEngineContract`, closing its parity gaps;
  - 10–15 eval cases + a pass/fail runner;
  - fix the deferred "by Friday." punctuation bug;
  - ship: fresh-clone check, reflection in `DECISIONS.md`, Saturday write-up, `bootcamp-submit` by Fri Dec 4, 6 PM IST.

## 2026-12-01 — Task 9: framework comparison → ⏸ awaiting user choice
- **Done (commits `7330ca7`, `b389822`; review approved after 1 fairness fix round):**
  - Three-way comparison in `DECISIONS.md` (Stage 2 section) and [[Framework-Spike-Results]].
- **What the evidence says:**
  - On the table alone, the **raw loop** is the most complete and best-tested engine, with the fewest dependencies. Neither framework saves code once its error handling matches the raw loop. The table favours raw, or is at best a tie.
  - **LangGraph over the Agents SDK** is evidence-based: fewer gaps in how tools run, and it's synchronous.
  - **LangGraph over raw** rests on the bootcamp's framework-rebuild expectation and on Week 2 features nobody has tried yet.
- **Recommendation:** LangGraph, with keeping the raw loop as the stated alternative. **The user decides.** Stage 3 waits for that choice.
- **Fixed in review:** the first draft's recommendation leaned on non-table reasons, under-reported LangGraph's gaps, and over-weighted the SDK's async issue. All three were corrected.

## 2026-12-01 — Task 8: OpenAI Agents SDK trial (Spike B)
- **Done (commits `085165a`, `05bcba7`; review approved after 1 round of report fixes):**
  - `spikes/agents_sdk_engine.py`: about 134 engine lines without debug instrumentation; about 190–220 estimated once its error handling matches the raw loop.
  - Uses `OpenAIChatCompletionsModel`, since SubAPI has no Responses API.
- **Works through SubAPI with no workaround** (happy paths). Live results:
  - ex01: 6/6.
  - ex04: blocker #1 resolved, no duplicate.
- **Friction:**
  - `stop_at_tool_names` also stops on a *rejected* submit, so a custom `tool_use_behavior` was needed for retries.
  - A plain-text reply ends the run, so an outer nudge loop was needed.
  - The engine is async only: each run is wrapped in `asyncio.run`, which breaks inside an already-running event loop.
  - Tools run as one batch, without our submit-last ordering.
- **Token finding:** the first request bodies were nearly identical (5003 vs 4952 bytes), yet first-call tokens differed 2×. Single-run token and latency numbers are **not comparable across engines**.
- **Next:** Task 9 (comparison table + recommendation), then the user picks the framework.

## 2026-12-01 — Task 7: LangGraph trial (Spike A)
- **Done (commit `a505f31`):** `spikes/langgraph_engine.py` (130 lines) + `spikes/run_spike.py` (58 lines). It runs behind the same `AgentEngine` interface and through the real `ProcessTranscript`.
- **Works through SubAPI with no workaround.** LangChain's own message format passed SubAPI as-is, and no rejected parameters were sent.
- **Live results:**
  - ex01: 6/6 expected items; 2 model calls, 7107/1008 tokens, ~10.5 s.
  - ex04: blocker #1 resolved, no duplicate; 2 model calls, 11010/1459 tokens, ~14.7 s.
- **Observations:**
  - `recursion_limit` counts graph supersteps (2 per loop), so `max_steps` needs to be mapped to 2× to match.
  - The 2-attempt submit validation and the never-crash error handling still had to be written by hand.
  - Time spent: about 25 min.
- **Review:** Sent back once for **overstating parity**, then fixed (`674147d`):
  - `max_steps` is now enforced as model calls.
  - Malformed tool calls get feedback and count as failed attempts.
  - The report was made honest: "works via SubAPI" is shown for happy paths only. The fair line-count comparison is 153 lines native-only, about **210–240 lines once error handling matches the raw loop**, vs the raw engine's 258. The framework saves little; much of the logic is the same, expressed as graph nodes.
- **Controller re-run after the fix:** ex01 still 6/6, ~13 s.
- **Next:** Task 8 (OpenAI Agents SDK trial), in progress.

## 2026-12-01 — Task 6: CLI + first live end-to-end runs ✅
- **Done (commits `caf0e88`, `c9e9559`; 166 tests passing):**
  - `presentation/di.py` (engine registry) and `presentation/cli.py`: `run`, `tracker list`.
  - 5 synthetic Larkspur transcripts in `examples/`, each with an `expected.md`.
  - `README.md` and `DECISIONS.md` entries.
- **Live results through SubAPI: 5/5 match expected.**

  | Example | Case | Result |
  |---|---|---|
  | ex01 | happy path | ✅ |
  | ex02 | unclear owner → `unknown` | ✅ |
  | ex03 | vague dates → `unknown`, "by Thursday" resolved | ✅ |
  | ex04 | seeded blocker → `resolved` (tracker #1), no duplicate | ✅ inserted [3,4,5], resolved [1,2], 2 model calls, ~103 s |
  | ex05 | seeded action → `update` (due moved to 12-03), no duplicate, plus a risk | ✅ updated [1], inserted [2,3,4], ~21 s |
- **Error check:** with the gateway unreachable, the run prints `error: model unavailable…`, exits 1, and still writes a trace file. ✅
- **Watch out:** ex04's model calls took about 50 s each, close to SubAPI's 120 s `SUBAPI_TIMEOUT_MS`. Two runs started as background jobs hit `504 provider_timeout`. Keep demo runs in the foreground; Week 2 adds timeouts and retries.
- **Review:** Approved after 1 fix round (`0b88ae5`, 168 tests passing): `DECISIONS.md` table corrected to 5/5, a stronger seed test, and `TOOL_MODE` validated.
- **Notes hook fixed:** docs that share a filename (the five `expected.md`) are now mirrored as `examples-exNN-expected` instead of overwriting each other.
- **Next:** Task 7 (LangGraph trial, ≤2 h), in progress.

## 2026-12-01 — Task 5: hand-written agent loop + ProcessTranscript
- **Done (commits `122819e`, `4843109`; 158 tests passing; review approved after 1 fix round):**
  - `RawLoopEngine`: model call → tools → `submit_extraction`, with 2 submit retries and a `max_steps` limit of 12. It works in native mode and in the text fallback mode.
  - `ProcessTranscript` writes new, update and resolved items to the tracker only after a valid submit.
  - `ListItems`.
  - A shared `AgentEngineContract` that the Stage 3 framework engine must also pass.
- **SubAPI catch handled:** the assistant's tool-call turn is sent back as a minimal plain dict, which SubAPI requires.
- **Fixed in review:**
  - The text-mode prompt now builds its tool list from the Toolbox (open/closed).
  - Malformed model responses and all `APIError`s become a clean `model unavailable` error.
  - Bad tool-argument JSON is echoed back as `{}` so a strict gateway doesn't reject it.
- **Next:** Task 6 (CLI + DI wiring, 5 synthetic example transcripts, live runs through SubAPI, README, DECISIONS), in progress.

## 2026-12-01 — Task 4: SQLite repository, JSONL tracer, OpenAI tool mapper
- **Done (commits `c791e1c`, `a2e7817`, `e763f06`; 106 tests passing; review approved after 1 fix round):**
  - `SqliteTrackerRepository` and `JsonlTracer`: one file per run, never overwritten.
  - `to_openai_tools` mapper.
  - The shared contract suite now holds **both** trackers to the same behaviour: atomic `seed`, duplicate-id rejection, save, type filters, copies, and id ordering.
- **Fixed in review (Liskov):**
  - SQLite search used `LIKE`, so `%` and `_` acted as wildcards. It is now a literal, Unicode-aware match ("ünal" finds "Ünal").
  - Result order was made identical in both trackers.
- **Next:** Task 5 (hand-written agent loop + `ProcessTranscript` use case + engine contract suite), in progress.

## 2026-12-01 — Task 3: tools, toolbox, submission validator
- **Done (commits `fe7e256`, `1eda292`; 69 tests passing; review approved after 1 fix round):**
  - Read-only tools `search_tracker`, `list_open_items`, `resolve_date`. Each is its own class and depends only on `TrackerReader`.
  - `Toolbox` never crashes: bad arguments go back to the agent as an error. Unexpected tool failures are also **logged**, so bugs stay visible.
  - `SubmissionValidator` checks the format, that quotes appear in the transcript, and that tracker IDs exist. It never raises.
- **Fixed in review:** moved `SUBMIT_TOOL_NAME` to `submission_validator.py`, added logging for unexpected tool errors, and added a guard for tracker reads.
- **Next:** Task 4 (SQLite repository, JSONL tracer, OpenAI tool mapper + stronger shared contract tests), in progress.

## 2026-12-01 — Task 2: interfaces + in-memory tracker + contract tests
- **Done (commit `0659c1d`, 52 tests passing, review approved):**
  - Interfaces: `TrackerReader`/`TrackerWriter`/`TrackerRepository`, `Tracer`, `AgentEngine` (with `AgentRequest`/`AgentOutcome`).
  - `InMemoryTrackerRepository`, which returns copies so callers can't change stored items.
  - A shared `TrackerRepositoryContract` test suite that every tracker implementation must pass.
- **Carried into Task 4:** expand the contract suite (save updates, type filters, summary search, `all()`, copy isolation, duplicate-id and `seed` errors), so that SQLite and in-memory are proven interchangeable.
- **Next:** Task 3 (tools, toolbox, submission validator), in progress.

## 2026-12-01 — Task 1: domain entities and rules
- **Done (commit `e7bf7ef`):**
  - `Extraction`/`ExtractedItem`/`TrackerItem` entities.
  - Grounding check that handles curly quotes, dashes and extra whitespace.
  - `resolve_date` rules: weekdays, today/tomorrow, end of week, explicit dates; vague phrases become `unknown`.
  - Reconciliation rules that never overwrite a known owner or date with `unknown`.
  - Hardened the layering guard: missing layers, relative imports, and exact `di.py` path.
  - 38 tests passing.
- **Behaviour to know:** "Tuesday" said in a Tuesday standup means *next* Tuesday (+7 days).
- **Review:** Passed after one fix round (`3ba3327`, 44 tests passing):
  - The layer guard now fails on a missing or empty layer.
  - Dates are no longer guessed: past dates like "3 days ago" and ambiguous forms like "10/12" become `unknown`.
- **Deferred to final review:** "by Friday." with a trailing full stop returns `unknown`. Fix this before the Stage 3 evals.
- **Next:** Task 2 (repository/tracer/engine interfaces + contract tests), in progress.

## 2026-12-01 — Build started: Task 0 (scaffold + SubAPI check)
- **Done:**
  - Git repo set up, with work on branch `week1-stages-0-2`.
  - SubAPI cloned to `~/Documents/subAPI` and running on the Claude login (provider set to `claude`).
  - Task 0 commit `8656b1c`: folder layout (`domain/data/presentation`), import-rule guard test (4 passing), SubAPI client, smoke test.
- **Finding:** **Tool calling through SubAPI works** (`TOOL_MODE=native`). One catch: when the assistant's tool call is sent back to SubAPI, it must be a minimal dict. Echoing the SDK's full message object fails with `400 Only text message content is supported`. Recorded in `DECISIONS.md`; matters for the raw loop (Task 5).
- **Next:** Task 0 review → Task 1 (domain entities and rules).

## 2026-12-01 — Switched to Clean Architecture (data / domain / presentation) + SOLID
- **Decided by the user:** use Clean Architecture with `data/`, `domain/` and `presentation/` folders, and follow SOLID strictly.
- **Changes:**
  - Design §5.8 now has the three layers, the dependency rule and a SOLID table.
  - The plan was rewritten as 10 tasks. Domain first: entities, rules, interfaces, use cases. Then data: SQLite, tracer, SubAPI client, agent engines. Then presentation: CLI + `di.py`.
  - Shared contract tests cover the Liskov principle. `tests/test_architecture.py` enforces the import rules.
  - The agent engine is now an interface, so the framework chosen in Stage 3 slots in as one new class plus one line in `di.py`.
- **Also:** Renamed the runtime folder from `data/` to `data_store/` so it doesn't clash with the data layer. Updated `.gitignore`, the sync hook and `CLAUDE.md`.
- **Next:** User reviews the plan and picks how it gets carried out.

## 2026-12-01 — Week 1 design approved; plan written for Stages 0–2
- **Done:** The user approved the design. Wrote the implementation plan for Stages 0–2 in 10 tasks: scaffold + SubAPI check → schema → tracker → dates/tools → tracer → hand-written loop → CLI + 5 examples → LangGraph trial → Agents SDK trial → comparison and check-in.
- **Doc:** `docs/superpowers/plans/2026-12-01-standup-copilot-week1-stages-0-2.md` (mirrored in [[Project-Docs]]).
- **Next:** User reviews the plan and picks how it gets carried out. Stages 3–4 get their own plan after the framework check-in.

## 2026-12-01 — Week 1 design: build in stages
- **Decided:** Build in stages with a check-in. Stage 0 (setup + tool-calling check) → 1 (hand-written loop) → 2 (try LangGraph and the OpenAI Agents SDK) → **user picks the framework** → 3 (rebuild + evals) → 4 (ship).
- **Doc:** [[Project-Docs/2026-12-01-standup-copilot-week1-design|Week 1 Design]] §5.9. Waiting on the user's approval of the design.

## 2026-12-01 — .gitignore for the vault
- **Done:** Added `.gitignore`. The six original reference notes (Index, FAQ & Contacts, Playbook, Project Plan, SubAPI guide, Saturday template) stay local only. Also ignored: Obsidian workspace state, `.env`, `.venv/`, `data/`, `traces/`, `.claude/settings.local.json`.
- **Why:** Bootcamp rule: no real names or internal info in the repo. Work Log, Project Docs and new notes are committed, so they must stay free of names.
- **Also:** Removed a personal GitHub handle from the design doc.

## 2026-12-01 — Auto-mirror project docs into the vault
- **Done:** Added Claude Code hooks (`.claude/settings.json` → `.claude/hooks/sync_docs_to_obsidian.py`). Every `.md` draft/doc in the repo (outside `notes/`) is mirrored to `Project-Docs/` after each Write/Edit, with a full resync at the end of every turn. [[Project-Docs]] lists them all as wikilinks. Deleted source docs drop out automatically.
- **Why:** Keep every draft and document for this project reachable from Obsidian without copying by hand.
- **Also:** Wrote the Week 1 design draft → [[Project-Docs/2026-12-01-standup-copilot-week1-design|Week 1 Design]]. A reviewer pass found 4 gaps. 2 are settled in the doc: the evals grade reconciliation (status + tracker_id), and tool calling gets checked first with a text fallback. 2 are waiting on the user: whether the vault goes into git, and whether to build in stages with a check-in.
- **Next:** User answers the 2 open questions → approve design → implementation plan.

## 2026-12-01 — Vault connected to Claude Code
- **Done:** Set up `notes/Riseup/` as the project's Obsidian vault for Claude Code. Added `CLAUDE.md` rules so every completed task logs here, creates new notes when warranted, and updates the plan, playbook, and index.
- **Files:** `CLAUDE.md`, `notes/Riseup/Work-Log.md`, `notes/Riseup/Rise-Up-2027-Index.md`
- **Done (cont.):** Registered the `obsidian` MCP server (`@bitbonsai/mcpvault@0.18.5`, stdio, project scope) pointing at this vault, in `.mcp.json`.
- **Verified:** `obsidian` MCP approved and connected; the vault is readable and writable via MCP (7 notes). This entry was written through the MCP.
- **Next:** Start the Week 1 build (see [[Standup-Copilot-Project-Plan|Project Plan]]).
