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
- [ ] `bootcamp-submit`: waiting for the tool and instructions from Arjun; then run `bootcamp-submit check`.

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
- [ ] `bootcamp-submit check`, then `bootcamp-submit` by 6 PM IST (tool not installed yet).

### What I noticed (for Friday / Week 2)
- Almost every run fetched screenshots (15/15 in the first eval run, 14/15 in the second), even the 3 date-format runs where the log's validation error is strong evidence (preliminary 0.75, just under the 0.80 bar). RUN-0006 got 0.85 in the second run and stopped at preliminary: **run-to-run variance near the threshold** (Week 3: run 3× and report it). Arguably right ("confirm with the document"), but it costs ~8 s and ~4k tokens a run. Week 3 trajectory check: "screenshot fetched only when needed".
- It usually fetches 2 screenshots where 1 would do (e.g. step 2 and 7 for OCR cases).
- ~5 LLM calls and ~35 s per run; 3 of the 5 calls are the Investigate loop, which almost always does get_timeline → get_step(2) → diagnose. A candidate for Week 2 context work (put the timeline in the profile).
- 15/15 on a set we generated ourselves says little about robustness: the Week 2 edge cases (two issues in one run, missing screenshots, prompt injection, thin logs) are where it will be tested.

### Next (Friday)
- Fix the worst eval failures (none on the golden set; consider the edge cases above).
- Architecture sketch in the README; check from a fresh clone (`git clone` to a temp folder, follow the README).
- Reflection in DECISIONS.md: what LangGraph made easy, what got in the way.
- Streamlit UI: moved to Week 2 (decided 2026-12-03). Friday stays on the Week 1 items and submission.
- Commit, then `bootcamp-submit` by 6 PM IST (still waiting for the tool from Arjun).

### Product UI plan (after the CLI agent works)
- [ ] Log adapter: `.json` / `.log` / `.txt` / `.csv` / pasted text / `.png` `.jpg` (OCR) / `.zip` → common event format; clear error for unparseable input
- [ ] Ask-the-operator node (LangGraph interrupt, max 2 rounds); questions recorded in the diagnosis in CLI mode
- [ ] Streamlit page: inputs, plain-language result, questions with matching input boxes, preliminary vs confirmed side by side, Q&A history, collapsible details, sample-run dropdown
- [ ] Live investigation view: stream graph events (stage, adapter summary, tool calls with args/result/time, the agent's `reason`, hypotheses and confidence over time); timeline kept after the run
- [ ] Export: PDF (ReportLab, one page with key screenshot), Markdown, JSON; saved in `exports/`
- [ ] Thin-log sample runs in the generator so the ask-for-more flow can be demoed
- [ ] Robustness: one-command start, no tracebacks (bad file / SubAPI down / OCR failure / timeout get clear messages), idle/running/waiting/done/error states, session state, Reset button
- [ ] Hand-check before "done": every sample run, each input format, an unparseable file, SubAPI stopped mid-run, 2 rounds of questions, all 3 exports
- Target: basic version by Friday if time allows, otherwise early Week 2.

### Open questions
- `docs/RiseUp_2027.docx` (the playbook) is not in `docs/`. Working from the CLAUDE.md summary for now.
- Confirm with Arjun: how to install `bootcamp-submit`, and that SubAPI can be used for evaluation runs.
