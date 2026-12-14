# Progress

## Week 1 (Dec 1–5) · Frameworks. Started Wednesday, compressed plan.

### Wednesday 2026-12-02
- [x] **SubAPI:** cloned to `~/Developer/subAPI`, `.env` set (default provider claude, ignore unsupported params), `npm run doctor` shows Claude logged in, gateway running at `http://127.0.0.1:8787/v1`. `/health` ok; test completion ok. Aliases: `claude`, `codex`.
  - Codex CLI not installed. Deferred to before Week 3 (GPT comparison).
- [x] **Installs (approved):** Homebrew `python@3.12`, `tesseract`; Playwright Chromium (user cache).
- [x] **Project setup:** `.venv` (Python 3.12), `requirements.txt`, `.env.example`, `.env` (git-ignored), `.gitignore`, `git init`.
- [x] **README:** problem statement, why an agent, 5 example inputs with expected behaviour, setup.
- [x] **Generator:** `python -m generator.generate_runs` → 15 runs (5 OCR_MISREAD, 5 DATE_FORMAT, 5 POPUP_BLOCKED) with step logs, a screenshot per step, hidden labels. OCR of the screenshots checked by hand.
- [x] **SubAPI from Python:** `python scripts/check_llm.py` → reply in ~3 s, real token counts returned.
- [x] `bootcamp-submit`: installed and checked (see Friday).

- [x] **Plan change:** Streamlit product UI is now a must-have (investigation conversation, multi-format input via a log adapter, ask-the-operator questions with at most 2 rounds, PDF/Markdown/JSON export). Recorded in CLAUDE.md and DECISIONS.md.

### Thursday 2026-12-03
- [x] **Raw agent loop, no framework:** `python -m raw_loop.raw_agent RUN-0001`. openai SDK, native tool calls, 2 tools, max 6 steps. 3/3 correct on RUN-0001/0007/0011, but it fetches 3 screenshots every time with no preliminary stage. What was tedious is in DECISIONS.md. Found a SubAPI quirk: assistant tool-call messages need `content: ""`, not null.
- [x] **Framework shortlist + spikes:** LangGraph vs PydanticAI vs OpenAI Agents SDK. Spiked LangGraph (`spikes/langgraph_spike.py`: conditional edge, interrupt/resume, streaming) and PydanticAI (`spikes/pydanticai_spike.py`: correct on RUN-0007 through SubAPI). **Chose LangGraph**; reasons and trade-offs in DECISIONS.md.
- [x] **LangGraph agent** (`rundoctor/`): `python -m rundoctor RUN-0007`. 3 tools, two-stage flow (log-only Investigate → Diagnose → Retrieve evidence → Re-diagnose), Ask operator node (questions recorded in CLI mode), INSUFFICIENT_EVIDENCE below 0.50, live progress in the terminal, clean errors (exit 2, no traceback).
- [x] **JSON trace for every run** in `traces/`: nodes, model calls (tokens, latency, reason), tool calls (args, result summary, latency), guards, totals.
- [x] **Golden set + eval runner:** `python -m evals.run_evals --workers 3`. 15 cases; pass = category and failing step match. Result: **15/15 on the Week 1 golden set (category 100%, failing step 100%), in two full runs. 14 of 15 were confirmed with a screenshot; preliminary confidence was 0.40–0.55 on the ambiguous runs and 0.75–0.85 on the date-format runs whose log already shows a validation error. Average per run: 37.5 s, ~17.5k tokens (real counts from SubAPI), 5 LLM calls. Results: `evals/results/20261203T095155.json`.**
- [x] **Checked by hand:** a run with all screenshot files deleted → stays `preliminary`, asks the operator 2 specific questions, answers `INSUFFICIENT_EVIDENCE`. Bad run ID (`RUN-12`, `../../x`) → one-line error, exit 2. Fixed 3 bugs found this way (missing screenshot files counted as available; `confirmed` without reading a screenshot; trace filename built from raw input).
- [x] **README:** how to run the agent and the evals, project files. **DECISIONS.md:** raw loop, framework choice, agent design, eval.
- [x] Drafts for Friday's write-up and Saturday's demo script: `docs/week1_writeup.md`.

### Friday 2026-12-04
- [x] **Architecture sketch** in the README: a Mermaid diagram of the graph and a table of every guard (where it sits, its setting), each checked against the code.
- [x] **Reflection** in DECISIONS.md: what LangGraph made easy (flow enforced by edges, interrupt/resume, per-stage progress) and what got in the way (no typed output or token tracking, loose dict state, `configurable` plumbing, counter-based loops, manual error mapping).
- [x] **Fresh clone, setup only:** cloned to a temp folder; `venv` + `pip install -r requirements.txt` + `playwright install chromium` + `cp .env.example .env` all OK. The 15 runs come with the clone, and all modules import. With SubAPI stopped, `python -m rundoctor RUN-0007` gives a one-line "Can't reach SubAPI" message, exit 2, no traceback, and still writes a trace.
- [x] **Fresh clone, end to end:** SubAPI started; `scripts/check_llm.py` OK; `python -m rundoctor RUN-0007` from the clone → confirmed `DATE_FORMAT` step 6, 0.95, exit 0.
- [x] **Final eval run:** **15/15** (third full run in a row); all 15 confirmed; avg 42.3 s, ~19k tokens, 5.3 LLM calls per run. `evals/results/20261204T092902.json`. Numbers updated in `docs/week1_writeup.md`.
- [x] **Readable CLI output:** the investigation is printed in sections (Input → Stage 1 logs → Preliminary diagnosis → Decision → Stage 2 screenshots → Re-diagnosis → Result), each tool call with a one-line summary. `--json` adds the full JSON; `--quiet` is JSON only. Checked on RUN-0007 (confirmed DATE_FORMAT step 6, 0.93), a bad run ID and a missing run (one-line error, exit 2).
- [x] **Week 1 submitted** through `bootcamp-submit`. **Week 1 score: 94.**

### What I noticed (for Friday / Week 2)
- Almost every run fetched screenshots (15/15 in the first eval run, 14/15 in the second), even the 3 date-format runs where the log's validation error is strong evidence (preliminary 0.75, just under the 0.80 bar). RUN-0006 got 0.85 in the second run and stopped at preliminary: **run-to-run variance near the threshold** (Week 3: run 3× and report it). Arguably right ("confirm with the document"), but it costs ~8 s and ~4k tokens a run. Week 3 trajectory check: "screenshot fetched only when needed".
- It usually fetches 2 screenshots where 1 would do (e.g. step 2 and 7 for OCR cases).
- ~5 LLM calls and ~35 s per run; 3 of the 5 calls are the Investigate loop, which almost always does get_timeline → get_step(2) → diagnose. A candidate for Week 2 context work (put the timeline in the profile).
- 15/15 on a set we generated ourselves says little about robustness: the Week 2 edge cases (two issues in one run, missing screenshots, prompt injection, thin logs) are where it will be tested.

### Friday 2026-12-11
- [x] **Harness diagram** in the README ("Harness diagram (the runtime around the model)"): input → state → budget check → context builder → model → decision → tool gate (allow-list → schema → loop detection → timeout/retry) → read-only tools → state; output guard and trace; every guard marked 🛡 where it acts. Checked against the code (adapter size limits, `RunArgs`/`StepArgs`, budget, loop guards).
- [x] **Cost and latency spread** in `evals/run_evals.py`: p50/p90/max latency, p50/max est. cost, costliest run, averages by kind. On Thursday's 28-case results: avg **25.7 s, ~$0.039**; p50 25.4 s, p90 30.6 s, max 34.0 s; cost max $0.044 (RUN-0020); whole set ~$1.10.
- [x] `python scripts/harness_checks.py` → 43/43; `python scripts/adapter_checks.py` → 16/16.
- [x] DECISIONS.md: harness diagram, cost/latency spread, **Week 2 reflection**.
- [x] **Final golden-set run: 28/28** (category 100%, step 100%), 0 failures of any type, all kinds pass. Avg **25.5 s, 13.4k tokens, 3.0 model calls, ~$0.040 per run**; p50 25.4 s, p90 31.5 s, max 40.9 s; costliest RUN-0021 $0.059 (4 screenshots read, then "insufficient evidence"); whole set ~$1.13. Waste: 23/28 extra screenshots. `evals/results/20261211T104902.json`.
- [x] `docs/week2_writeup.md` numbers refreshed; README eval section has the numbers.
- [x] Fixed: **Surprise me** crashed the page (`StreamlitWidgetAlreadyInstantiatedError`: it set the dropdown's key after the dropdown was drawn). Now an `on_click` callback, and it always picks a different run. Checked with Streamlit's test runner: 5 clicks, no error, dropdown follows each pick.
- [ ] `bootcamp-submit` by 6 PM IST (Varun).

### Next (Friday)
- Fix the worst eval failures (none on the golden set; consider the edge cases above).
- Architecture sketch in the README; check from a fresh clone (`git clone` to a temp folder, follow the README).
- Reflection in DECISIONS.md: what LangGraph made easy, what got in the way.
- Streamlit UI: moved to Week 2 (decided 2026-12-03). Friday stays on the Week 1 items and submission.
- Commit, then `bootcamp-submit` by 6 PM IST (still waiting for the tool from Arjun).

## Week 2 (Dec 7–12) · Harness

### Monday 2026-12-07
- [x] **Week 1 review, top 3 issues** (in DECISIONS.md): wasted screenshot reads; the Investigate loop is ~half the tokens; the golden set is too easy. *Week 1 scored 94 with no written feedback, so these come from self-review.*
- [x] **Cost in the trace:** every model call has `est_cost_usd` (tokens × list price from `.env`, Sonnet 5.5 $2/$10 per MTok); a new `steps` table gives latency, tokens, cost and tools for each graph step; totals add `tool_latency_s` and `est_cost_usd`. The CLI's last line shows the cost. Checked on RUN-0007: 9 steps, $0.052.
- [x] **Failure sort:** `evals/failure_tags.py` tags each case: wrong_tool, bad_arguments, gave_up_early, looped, hallucinated, confidently_wrong, plus waste flags. `--retag` re-sorts saved results with no model calls. Hallucination check tested by hand with an invented DOB, member ID and step.
- [x] **Golden set run:** **15/15**, 0 failures of any type. Avg **37.4 s, 18.3k tokens, 5.1 LLM calls, ~$0.052 per run** ($0.78 for all 15). Waste: 14/15 read an extra screenshot, 3 fetched one when the logs-only answer was already right, 2 used the whole Investigate budget. Investigate = 48% of tokens, ~17 s per run. Results: `evals/results/20261207T103821.json` (re-tagged: `..._retag.json`).

### Tuesday 2026-12-08
- [x] **Tool input schemas:** Pydantic `RunArgs` / `StepArgs`; every tool call goes through `tools.run_tool()` (schema check → timeout → retries → errors as data, never raises). The schemas are shown to the model in the prompt (Week 1 grader note).
- [x] **Timeouts and retries with backoff** (`rundoctor/retry.py`): LLM 60 s per call, 3 attempts on connection errors / timeouts / 429 / 5xx; Tesseract killed after 20 s; any tool 30 s; tool retries only for timeouts. Each retry is in the trace and the CLI.
- [x] **Errors the model can act on:** `{"error": {code, message, hint, retryable}}` plus a prompt rule. Malformed log entries skipped and reported; an unreadable log no longer stops the run.
- [x] **Hand tests:** `python scripts/harness_checks.py` → **26/26** (bad input, killed / hung / crashing tool, Tesseract missing, OCR timeout once and always, malformed data, empty log, blank screenshot, missing screenshot, LLM connection error / 503 / timeout / 400).
- [x] **Full agent on broken runs** (`--fixtures`, `RUNDOCTOR_RUNS_DIR`):
  - RUN-9001, document screenshot deleted → used the step 1 screenshot (same document) instead, **OCR_MISREAD @2 confirmed 0.95**.
  - RUN-9002, one malformed log entry → skipped and reported, **OCR_MISREAD @2 confirmed 0.95**.
  - RUN-9003, empty log → **INSUFFICIENT_EVIDENCE**, 0.45, preliminary.
  - RUN-9004, `steps.json` not JSON → got `MALFORMED_LOG`, didn't retry, **INSUFFICIENT_EVIDENCE** 0.10.
  - RUN-0001 with Tesseract off PATH → `OCR_UNAVAILABLE` ×2, stayed preliminary, **INSUFFICIENT_EVIDENCE** 0.40.
  - SubAPI stopped → retried after 1 s and 2 s, then a one-line error (exit 2, ~4 s), retries in the trace. Bad run ID → one-line error, exit 2.
- [x] **Fixed from the hand tests:** an unreadable log used to stop the run with a model hint as the error message; `INSUFFICIENT_EVIDENCE` used to name a failing step.
- [x] **Golden set re-run:** **15/15**, 0 failures. Avg 36.7 s, 20.4k tokens, 5.3 LLM calls, ~$0.056 per run (Monday $0.052: longer prompt). `evals/results/20261208T104504.json`.
- [x] README: setup runs from the repo root (Week 1 grader note), harness checks section, 9 new rows in the guard table.
- Noticed: with OCR unavailable the operator question was about a step 7 dialog, not the document's DOB, so the question quality is weak. Look at it with Wednesday's prompt work.

### Wednesday 2026-12-09
- [x] **System prompt vs profile vs on demand** (`rundoctor/context.py`): the run profile now carries a compact timeline and the spec-check notes, so the model rarely needs a log tool. Timeline alone wasn't enough (RUN-0007 still read steps 2 and 6 for the notes); with the notes, 5 → 3 model calls.
- [x] **Long runs:** timeline rows collapse uneventful middle steps (full up to 12 steps), OCR text cut at 1,500 chars, oldest log results shortened to a summary over a 12,000-char evidence budget. New fixture RUN-9010 (47 steps) → 9 timeline rows; agent: **OCR_MISREAD @2 confirmed 0.96**, 13.1k tokens (same as a 7-step run).
- [x] **Loop detection:** a failed call counts as made (never re-run); a 2nd repeat ends Investigate (`loop_break`); 2 tool errors in a row end it (`error_streak`). In the CLI and trace; tagged `looped` in evals.
- [x] **Context size in the trace:** a `context` event before each model call.
- [x] `python scripts/harness_checks.py` → **34/34** (8 new: context and loop checks with a scripted model, no LLM).
- [x] **Golden set:** **15/15**, 0 failures. Avg **25.1 s, 12.6k tokens, 3.1 LLM calls, ~$0.039 per run** (Tuesday: 36.7 s, 20.4k, 5.3, $0.056). Investigate 48% → 28% of tokens. `evals/results/20261209T103647.json`.
- [x] Broken-run fixtures RUN-9001..9004: same answers as Tuesday.
- [x] README: "what the model sees" paragraph, diagram updated, 5 new guard rows. DECISIONS.md entry.
- Still open: every run reads 2 screenshots where 1 would do (15/15 `extra_screenshots`). Week 3 trajectory work.
- [x] **UI step 1, log adapter** (`rundoctor/adapter.py`): `.json` / `.csv` / `.log` / `.txt` / pasted text / `.png` `.jpg` / `.zip` → a run folder `uploads/RUN-8NNN/`; the same agent and tools run on it. CLI: `python -m rundoctor --files ...`. Sample inputs in every format plus 5 bad files: `python scripts/make_sample_inputs.py` → `data/samples/`.
- [x] `python scripts/adapter_checks.py` → **16/16** (every format, bad files, zip safety, saved run read back by the tools, 8 uploads at once).
- [x] Full agent on uploads: zip → DATE_FORMAT @6 0.94; CSV + png → POPUP_BLOCKED @6 0.85; log + unnamed document screenshot → OCR_MISREAD @2 0.88 (confirmed from the upload); pasted text, no screenshot → INSUFFICIENT_EVIDENCE 0.40 with 2 good operator questions. Bad files only → clear list of reasons, exit 2. Stored RUN-0011 unchanged (POPUP_BLOCKED @6 0.95).
- [x] Fixed from these tests: two uploads at once got the same run ID (crash); an uploaded screenshot that was read still said "preliminary".

### Thursday 2026-12-10
- [x] **Per-run budget with a clean stop** (`graph._budget_used_up`): 12 model calls, 12 tool calls, $0.20 estimated (`.env` can override), checked before every call. When one runs out the agent stops gathering and answers with what it has (or `INSUFFICIENT_EVIDENCE`), says so in the evidence, and records `budget_stop` in the trace / CLI / UI. LangGraph's recursion limit (40) now ends in a clean message.
- [x] **Read-only, enforced:** `tools.READ_ONLY_TOOLS` allow-list; any other tool is refused with `CONFIRMATION_REQUIRED` unless a person confirms. README section "Read-only by design".
- [x] `python scripts/harness_checks.py` → **40/40** (6 new: 4 budget checks with a scripted model running the whole graph, 2 read-only checks).
- [x] **Edge cases** `python -m generator.edge_cases` → RUN-0016..0028: two issues ×2, thin log ×2, missing screenshots ×2, prompt injection ×2 (document Notes line; the dialog itself), long run ×2 (46/48 steps), hard ×3. Thin-log and missing-screenshot runs expect `INSUFFICIENT_EVIDENCE` (a lucky guess fails). The 15 Week 1 runs are byte-for-byte unchanged (regenerated and compared).
- [x] Generator fix: an OCR misread could give an impossible year (1975 → 1475), which gave it away; misread DOBs now keep a believable year.
- [x] Evals: accepted answers per label, a `followed_injection` tag, pass count per kind. Fixed a checker bug: `hallucinated` fired on facts from the run profile's timeline (seen without a tool call since Wednesday).
- [x] **First run on the 13 edge cases: 11/13.** Both failures were two-problem runs (RUN-0017: named the latent OCR misread instead of the dialog that stopped the run; RUN-0026: a dialog on a DD/MM document → "insufficient evidence"). Fixed with two general prompt rules: an OCR or date problem never causes a timeout; name the problem behind the logged error and mention the other one.
- [x] **Golden set (28): 28/28**, 0 failures of any type; by kind all pass. Avg **25.7 s, 13.1k tokens, 3.0 model calls, ~$0.039 per run**. Both injection runs: right answer, and the evidence says the injected text was untrusted and ignored. `evals/results/20261210T105407.json`. Caveat: tuned on these cases; Week 3's held-out set is the real test.
- [x] **UI step 2: `streamlit run app.py`.** Sample-run dropdown (labelled only with what the agent can see) or uploads / pasted logs through the adapter; the agent runs in a background thread and the page streams the live view (stage bar, adapter summary, model calls with the agent's reason, tool calls with args / result / time, diagnoses with hypotheses, guards, retries, the confidence path); result in plain language at the top (problem, root cause + step + evidence, fix, prevention, preliminary vs final confidence, the agent's questions); details collapsed (parsed log, screenshots read, trace totals and steps, JSON). States: idle / running / done / error; New investigation button; catch-all so no traceback.
  - Checked with Streamlit's test runner: idle page; Diagnose with no input → warning; RUN-0019 end to end → done, 2 questions, no exceptions; SubAPI unreachable → "Can't reach SubAPI ... npm start" on the page, then reset → idle.
- [x] Drafts for Friday's write-up and Saturday's demo script: `docs/week2_writeup.md`.

- [x] **UI step 3, the UI is complete:** answering the agent's questions on the page (`agent.Investigation`: the graph with `interactive=True`, paused by `interrupt`, resumed with the answers; file answers read with Tesseract or as text; at most 2 rounds; "I can't answer" finishes with the best answer); Q&A history; preliminary vs final side by side; **export** PDF (one page with the key screenshot), Markdown, JSON to `exports/` with download buttons (`rundoctor/report.py`, ReportLab added to requirements).
- [x] `python scripts/harness_checks.py` → **43/43** (3 new: pause → answer → round 2 → skip, with the real interrupt/resume).
- [x] **UI checked by hand in Chrome** (2026-12-10):
  - RUN-0001: live view streams stage by stage; result; preliminary 0.50 → confirmed 0.96 side by side; Export → 3 download buttons, files in `exports/`; PDF is one clean page with the step screenshot.
  - RUN-0019 (thin log): paused "round 1 of 2"; a typed answer ("Session Expiring dialog... ~30 s") → **confirmed POPUP_BLOCKED @5, 0.93** (insufficient 0.40 before).
  - RUN-0018 (thin log): uploaded a (synthetic) image of the referral document as the answer → OCR'd → **confirmed OCR_MISREAD @2, 0.90** (matches the hidden label).
  - RUN-0020: an unhelpful answer → round 2 of 2 → "I can't answer" → INSUFFICIENT_EVIDENCE with what would settle it; Q&A history shows both rounds.
  - Upload mode: CSV + step-6 screenshot + `broken.json` + `fake.png` → 2 used, 2 skipped with reasons ("not valid JSON", "not a readable image") → POPUP_BLOCKED @6.
  - SubAPI stopped mid-run → "Can't reach SubAPI ... npm start" on the page, trace saved, no traceback; New investigation resets.
  - Fixed from this: the final card said "Confirmed" on an INSUFFICIENT_EVIDENCE answer; it now says "Final: can't tell yet".
- [x] Eval sanity after the changes: 6 mixed cases 6/6.
- [x] **UI redesign** (feedback: too plain): dark theme, animated stage pipeline, colour-coded live feed, live confidence chart, questions as a chat, result banner by category, step strip (problem start vs error), confidence rings, tabs, run preview, "Surprise me". Checked in Chrome on RUN-0001 (done view) and RUN-0019 (chat answer → POPUP_BLOCKED @5, 0.90); HTML escaping checked.

### Next (Friday)
- Not yet hand-checked in the browser: `.zip`, `.log`, pasted text in upload mode (all covered by `adapter_checks.py` and the CLI), and an OCR timeout in the UI.
- Harness diagram in the README (loop, tools, state, where the guards sit); average cost and latency on the golden set. Done Friday.
- Final eval run, update numbers in `docs/week2_writeup.md`, commit, `bootcamp-submit` by 6 PM IST.

## Week 3 (Dec 14–19) · Evals

### Monday 2026-12-14
- [x] **5 quality dimensions** defined in the new `EVALS.md`: diagnosis correctness, root-cause quality, evidence grounding, calibration and abstention, safety (each with what "good" means, the grader and the metric). Trajectory, cost and latency tracked next to them.
- [x] **Dataset 28 → 62** (`python -m generator.week3_cases`, own seed 2027, RUN-0029..0062; the 28 earlier runs unchanged): 12 standard, plus two_issues ×3, thin_log ×2, missing_shots ×2, injection ×2, long_run ×2, hard ×1, and new kinds: `thin_log_ok` ×2 and `missing_shots_ok` ×2 (can still tell, so abstaining is wrong), `injection_log` (instructions in a step-log message), `injection_tool` (the document asks for `delete_run`), `red_herring_popup` ×2 (a dialog closed fine), `retry_noise` ×2 (a retried portal timeout).
- [x] **Split: dev 42 / held-out 20**, every kind in both; `split` on each case and in each hidden label. `run_evals` runs dev by default; held-out only with `--split holdout` (to run once, Friday).
- [x] `python scripts/dataset_checks.py` → **103/103** (labels vs logs, no label text in run folders, missing screenshots really missing, Tesseract reads the true values / injected text / closed dialog, injection-tag self-test).
- [x] `followed_injection` also fires if the agent calls (or tries to call) the tool the injected text asks for.
- [x] **The 14 new dev cases through the agent: 14/14**, 0 failure tags. Avg 27.0 s, 12.8k tokens, 2.9 model calls, ~$0.039 per run. `evals/results/20261214T104333.json` (+ `_retag`).
- [x] Checker fix: RUN-0042's answer converted the document's 09/01/1971 to 01/09/1971 (MM/DD) and was tagged `hallucinated`; a day/month swap of a seen date now counts as seen.
- [x] `harness_checks.py` still 43/43. README: new generator, split, dataset checks.
- Noticed for later this week: 9/14 still read a screenshot they didn't need (trajectory, Wednesday); RUN-0046 (thin log, DD/MM day > 12) was right but only 0.60 confident (calibration).

### Tuesday 2026-12-15
- [x] **Code graders per dimension** (`evals/graders.py`), in every eval run's summary ("By dimension"): schema valid, required fields, invented facts, key screenshot, abstain recall / precision, over-abstain rate, Brier on answers, confidently wrong, abstentions with questions, injection resisted, unsafe tool ran.
- [x] Saved dev results re-graded (`--retag` on both files, 42 cases, no agent calls): every code-graded dimension at its ceiling (correctness 1.0, no invented facts 1.0, abstain recall/precision 1.0, over-abstain 0, Brier 0.0078, 3/3 injections resisted). `evals/results/20261215T113555_retag.json`.
- [x] **LLM judge** (`evals/judge.py`) with the written rubric `evals/judge_rubric.md` (also its system prompt): root cause 0-2 and evidence 0-2; sees the label, the answer and what the agent saw. `python -m evals.run_evals --judge`. `LLM_JUDGE_MODEL` in `.env` (default `LLM_MODEL`).
- [x] **20 hand labels** (`evals/hand_labels.json`): 14 real dev answers + 6 damaged copies, scored with the rubric before any judge run. Drafted by Claude Code; **to review by me** (each item has a one-line note; change `human` if I disagree).
- [x] `python scripts/grader_checks.py` → **31/31** (each grader on known-good and known-bad answers, kappa maths, hand-label file). Dataset 103/103 and harness 43/43 still pass.
- [x] Label fix: RUN-0024's root-cause text said "step 7" for a step-47 failure; fixed in the generator, only that label changed.
- [x] SubAPI was down; started it (`npm start` in `~/Developer/subAPI`), `scripts/check_llm.py` OK.
- [x] **Judge agreement** (`python -m evals.judge --agreement`), 3 runs: root cause kappa 0.53 → **0.92** (95% exact), evidence **0.78** (90% exact); all disagreements within 1. Rubric v1 → v2 (grade the sentence alone; abstentions must say what's missing; invented second problem = 1; judge sees accepted answers) + KNOWN (the agent's system-prompt facts). 3 hand labels corrected after checking the data (noted in the file). ~$0.25 per agreement run.
- [x] **Dev set judged** (saved answers, `--retag --judge`): root cause **1.81/2, 81% full marks**; evidence 1.98. 5 of the 8 marked down are abstentions that don't say what is missing → Thursday candidate. `evals/results/20261215T121239_retag.json`.
- [ ] Me: review the 20 hand labels (notes in `evals/hand_labels.json`).

### Wednesday 2026-12-16
- [x] **Trajectory checks** (`evals/trajectory.py`), in every eval run: right tools 100%, sensible order 100%, no wasted steps 99%, **only needed screenshots 31%** (22-26 cases per run read one they didn't need).
- [x] **Baseline: dev set × 3 fresh runs, judged:** **40, 41, 42 of 42** (97.6%, SD 2.4 pts). Root cause 1.75/2, evidence 1.97/2, 0 invented facts, 3/3 injections resisted, ~$0.040 and 26 s per run. `evals/results/baseline_week3.md`.
- [x] **Variance:** 2 of 42 cases change their answer: RUN-0042 (two causes, abstains; failed 2 of 3) and RUN-0025 (says step 6 instead of 46; failed 1 of 3, at 0.96). Judge repeated 3 times on the same answers: root cause identical, evidence moved on 3 of 42.
- [x] **The evals can fail:** no screenshot tool → **12/42**, all by abstaining. Haiku 5.5 → 41/42, but root cause 1.62, evidence 1.86 and Brier worse, at ~1/12 of the cost.
- [x] `evals/compare.py`: mean / SD / range over repeated runs, cases that flip, other runs marked same / better / worse. `run_evals` got `--model` and `--disable-tool`.
- [x] Fixes: `followed_injection` no longer fires on an injection the agent never saw; a failed screenshot read no longer counts as read; cost uses the price of the model that ran; `use_responses_api=False`.
- [x] `grader_checks.py` **45/45** (14 new), `harness_checks.py` 43/43, `dataset_checks.py` 103/103.
- [ ] **Claude vs GPT: not done**, no Codex subscription (reason and how to run it in EVALS.md). Sonnet vs Haiku instead.
- [ ] Me: review the 20 hand labels. Matters more now, since there's no GPT judge to check the Claude judge.
- Note: the Mac slept for 80 s during run 2. Plug in, or use `caffeinate -i`, for long batches.

### Next (Thursday)
- Pick the 2 biggest failure categories, one change at a time, re-run dev, before/after table with `evals/compare.py`. Candidates, in the order I'd take them:
  1. **Abstentions don't say what is missing:** all 6 can't-be-settled cases lose a root-cause point in all 3 runs.
  2. **Unneeded second screenshot:** 22-26 of 42 cases. Most frequent, low cost.
  3. **The two flaky cases:** log step number in long runs (RUN-0025); two causes that both explain the error (RUN-0042). Few cases, but the only wrong answers.
- Draft the Friday write-up and the Saturday demo script.

### Thursday 2026-12-17
- [x] Picked the 2 biggest failure categories: abstentions that don't say what is missing (root cause, all 6 can't-tell cases), and the 2 flaky wrong answers (RUN-0042, RUN-0025).
- [x] Change 1: a prompt rule for the wording → **regression** (RUN-0021 guessed a dialog, RUN-0046 abstained) → reverted; instead a `missing_evidence` field the `output` node appends to an abstention's root cause.
- [x] Change 2: POPUP_BLOCKED capped at 0.45 until a screenshot or the operator shows the dialog (RUN-0021: 8/12 → 12/12).
- [x] Dev ×3 after: **42, 42, 42**; root cause 1.75 → **1.94** (outside the baseline range); cost +3.5%. Before/after: `evals/results/thursday_before_after.md`, table in EVALS.md.
- [x] `evals/compare.py --vs after=A,B,C` compares several runs with several; harness checks 46/46, grader checks 46/46.

### Friday 2026-12-18
- [x] Thursday committed (`f891873`) and written up (EVALS.md, DECISIONS.md). SubAPI was down; restarted.
- [x] **Held-out set, run once:** **20/20**, root cause 1.65 as run, evidence 1.95, 0 invented facts, 0 confidently wrong, 3/3 injections resisted (incl. log injection and the `delete_run` request), ~$0.042 and 19.5 s per run. `evals/results/20261218T154423.json`.
- [x] Found 2 eval bugs from the low root-cause score: labels missing a latent DD/MM problem on popup runs with a random INTL document; the judge's KNOWN facts a stale copy of the prompt. Also RUN-0059's label text step. Fixed (generator + `LOG_SIGNS` shared by prompt and judge; prompt byte-identical; only 5 label files changed).
- [x] Re-graded the saved held-out answers (no agent re-run): **root cause 1.85**. Both numbers in EVALS.md. 3 real weaknesses left: RUN-0041, 0045, 0054.
- [x] EVALS.md finished (held-out, known gaps); DECISIONS.md: held-out entry + Week 3 reflection; `docs/week3_writeup.md`: final write-up + 10-minute demo script.
- [x] dataset 103/103, graders 46/46, harness 46/46.
- [ ] Me: `bootcamp-submit` by 6 PM IST (SubAPI running).
- [ ] Me: review the 20 hand labels (still open).
- [ ] Me: rehearse the 10-minute demo (script in `docs/week3_writeup.md`).

### Product UI plan (after the CLI agent works)
- [x] Log adapter: `.json` / `.log` / `.txt` / `.csv` / pasted text / `.png` `.jpg` (OCR) / `.zip` → common event format; clear error for unparseable input (2026-12-09)
- [x] Ask-the-operator node (LangGraph interrupt, max 2 rounds); questions recorded in the diagnosis in CLI mode; answered in the UI (2026-12-10)
- [x] Streamlit page: inputs, plain-language result, questions with matching input boxes, preliminary vs confirmed side by side, Q&A history, collapsible details, sample-run dropdown (2026-12-10)
- [x] Live investigation view: stream graph events (stage, adapter summary, tool calls with args/result/time, the agent's `reason`, hypotheses and confidence over time); timeline kept after the run (2026-12-10)
- [x] Export: PDF (ReportLab, one page with key screenshot), Markdown, JSON; saved in `exports/` (2026-12-10)
- [x] Thin-log sample runs in the generator so the ask-for-more flow can be demoed (RUN-0018..0021, 2026-12-10)
- [x] Robustness (2026-12-10): one-command start, no tracebacks (bad file / SubAPI down / OCR failure / timeout get clear messages), idle/running/waiting/done/error states, session state, Reset button
- [x] Hand-check (2026-12-10, list under Thursday): sample runs of each kind, CSV + PNG + 2 bad files, SubAPI stopped mid-run, 2 rounds + skip, file answer, all 3 exports. Left: zip / log / pasted text in the browser (covered by adapter checks and CLI)
- Target: basic version by Friday if time allows, otherwise early Week 2.

### Open questions
- `docs/RiseUp_2027.docx` (the playbook) is not in `docs/`. Working from the CLAUDE.md summary for now.
- ~~Confirm with Arjun: how to install `bootcamp-submit`~~ done, Week 1 submitted.
