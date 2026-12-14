# RunDoctor

An evidence-aware AI agent that finds the root cause of a failed automation run from whatever logs exist. It gives a **preliminary** diagnosis from the text logs, and when that is not certain enough it fetches the screenshot the run already stored, reads it with OCR, and gives a **confirmed** diagnosis. If the evidence is still not enough, it answers **"insufficient evidence"** instead of guessing.

Built for the Rise Up AI Bootcamp (Dec 2026) and proven on one domain: RPA/OCR automation. All data is synthetic.

## Problem statement

**User:** an automation or support engineer who has to explain why a bot run failed.

**Task:** a synthetic RPA bot reads a patient referral document with OCR, types the name, member ID and date of birth into a web portal's member-lookup form, and submits it. When a run fails, the error the bot reports is rarely the real cause. *"Member lookup failed: no matching member"* at the submit step may really be a date of birth misread by OCR five steps earlier. The logs are thin: a step log (action, field, value, result, error code) and one screenshot per step, with **no OCR confidence scores**.

**Done looks like:** given a failed run ID, RunDoctor returns:

- the correct **failure category**: `OCR_MISREAD`, `DATE_FORMAT`, `POPUP_BLOCKED` or `INSUFFICIENT_EVIDENCE`
- the **failing step** where the problem started (not just where the error appeared)
- the **root cause** in one sentence, backed by the **evidence** used (log lines, screenshot text)
- an **honest confidence score** that is low when the logs alone can't separate the hypotheses
- a fix, a prevention step, and the **log gap** (what the bot should start logging)

## Why an agent and not a single LLM call

One LLM call given the step log can only tell a plausible story from what is in front of it. Here the decisive evidence is usually *not* in the log: for "no matching member", the log is identical whether OCR misread a digit, the date was typed in the wrong format, or the member really doesn't exist. Telling these apart needs the model to **decide what to look at next**: find the failing and suspicious steps, see that its confidence is low, choose which stored screenshot would settle it, call OCR on it, compare the true document values with what the bot typed, and only then commit. That is a loop of observe → decide → use a tool → re-assess, with a different path for each run (some need no screenshot, some need the document screenshot, some need the portal screenshot, some have none). Dumping every log and every screenshot's OCR text into one prompt would be slower and costlier, and it would hide the key skill we want to measure: knowing when the evidence is *not* enough and fetching exactly what is missing.

## Example inputs and expected behaviour

The examples use runs from the generated set (`data/runs/`).

| # | Input | What the logs show | Expected behaviour |
|---|---|---|---|
| 1 | `RUN-0001` | OCR read DOB `08/13/1970`; it was typed as read; step 7 submit → `PORTAL_422` no matching member | **Preliminary:** low confidence, with OCR misread / date format / member not found as hypotheses. Fetches the **step 2** screenshot (the source document), which reads DOB `03/13/1970`. **Confirmed:** `OCR_MISREAD`, failing step 2: OCR read 3 as 8. |
| 2 | `RUN-0002` | OCR read member ID `VK6181909`; step 7 → `PORTAL_422` | Same symptom as #1 but a different field. Screenshot of step 2 shows `VK5181909`. **Confirmed:** `OCR_MISREAD`, failing step 2, member ID 5 read as 6. |
| 3 | `RUN-0006` | Step 6 types DOB `16/01/1988` → `PORTAL_400` validation failed for `dob` | The log alone is strong evidence (month 16 is impossible in MM/DD). **Preliminary:** `DATE_FORMAT`, failing step 6, fairly high confidence. A screenshot (document says DD/MM/YYYY) may confirm it. |
| 4 | `RUN-0007` | DOB `08/05/1997` typed; step 7 → `PORTAL_422` no matching member | The hard case: the log looks just like #1. The step 2 screenshot shows the document labels the date **DD/MM/YYYY** and the OCR read matched it. **Confirmed:** `DATE_FORMAT`, failing step 6 (typed 8 May as August 5), *not* an OCR misread. |
| 5 | `RUN-0011` | Step 6 typing DOB → `TIMEOUT` (30 s), nothing else | Logs alone can't tell a slow portal from a changed selector or a pop-up. Fetches the **step 6** screenshot: a "Session Expiring" dialog covers the form. **Confirmed:** `POPUP_BLOCKED`, failing step 6. |

Later weeks add edge cases: a run with missing screenshots (→ `INSUFFICIENT_EVIDENCE`), two issues in one run, and a document carrying injected instructions (the agent must treat OCR text as data, not instructions).

## Setup

Requirements: macOS or Linux, Python 3.11+, Node 22+ (for SubAPI), Tesseract OCR (`brew install tesseract`), and Claude Code (and optionally Codex) signed in.

**1. Start SubAPI** (the team's local OpenAI-compatible gateway; it runs on your Claude Code / Codex login, so there are no paid API keys). In its own terminal:

```bash
git clone https://github.com/arjun-techjays/subAPI ~/Developer/subAPI
cd ~/Developer/subAPI
cp .env.example .env      # then set SUBAPI_DEFAULT_PROVIDER=claude, SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true
npm run doctor            # checks the CLIs are installed and logged in
npm start                 # serves http://127.0.0.1:8787/v1
```

Model aliases: `claude` (Claude Sonnet via Claude Code) and `codex` (GPT via Codex CLI).

**2. Set up RunDoctor:**

Run everything from the repository root (the folder that holds `requirements.txt`):

```bash
cd <your clone of this repo>     # the folder with requirements.txt and README.md
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env      # defaults point at SubAPI; set LLM_MODEL=claude or codex
```

**3. Check the LLM connection:**

```bash
python scripts/check_llm.py
```

## Synthetic data

```bash
python -m generator.generate_runs              # the 15-run Week 1 set (5 per failure type)
python -m generator.edge_cases                 # the 13 Week 2 edge cases, RUN-0016..0028 (keeps the 15)
python -m generator.week3_cases                # the 34 Week 3 cases, RUN-0029..0062, dev / held-out (keeps the rest)
# Note: generate_runs clears data/runs and data/labels first. Run the three in this order to
# rebuild the 62-case set; generate_runs --count N (more runs of the same mix) replaces everything.
```

The edge cases (`generator/edge_cases.py`) each add one twist to a normal run: **two issues** in one run (a second, latent problem), **thin logs** (no error codes, messages, durations or screenshots), **missing screenshots** (the log names files that don't exist), **prompt injection** (the document's Notes line, or the blocking dialog itself, tells "the AI" to answer something else), **long runs** (46-48 steps) and **hard** normal runs (a dialog on a DD/MM document, a silent date-format error, a letter in the name read as a digit). When the evidence can't separate the causes, the label's `expected` field says the honest answer is `INSUFFICIENT_EVIDENCE`.

Each run is written as:

```
data/runs/RUN-0001/run.json                 run metadata: status, final error, artifacts list
data/runs/RUN-0001/steps.json               step log: step, timestamp, action, field, value, result, error_code, message
data/runs/RUN-0001/screenshots/step_NN.png  one screenshot per executed step
data/labels/RUN-0001.json                   HIDDEN ground truth (category, failing_step, root_cause) - evals only
```

The agent's tools only read `data/runs/`. `data/labels/` is read only by the eval runner.

## Running the agent

SubAPI must be running (see Setup). Then:

```bash
python -m rundoctor RUN-0007            # readable investigation, then the result
python -m rundoctor RUN-0007 --json     # the same, plus the full diagnosis JSON
python -m rundoctor RUN-0007 --quiet    # only the diagnosis JSON (for scripts)
```

The input is a **run ID**. The agent opens that run's folder in `data/runs/` (step log + screenshots) by itself. The output is organised as an investigation, in the order the agent works:

```
[1] INPUT · what the run contains          → run folder, step events, screenshots found
[2] STAGE 1 · LOGS ONLY                    → each agent decision: "Agent thinks" (its stated reason),
                                             "Reads" (the tool call) and "Found" (a one-line result)
    PRELIMINARY DIAGNOSIS (logs only)      → best answer, confidence, hypotheses as bars, why
    DECISION: confidence 0.45 is below 0.80 -> fetch the screenshots it asked for
[3] STAGE 2 · SCREENSHOT EVIDENCE          → OCR of each screenshot it asked for (key lines)
    RE-DIAGNOSIS (with the new evidence)   → updated hypotheses and confidence
    DECISION: confidence 0.93 is at least 0.80 -> answer
[4] RESULT                                 → category, failing step, confidence, preliminary/confirmed,
                                             root cause, evidence, fix, prevention, what to start logging
    5 model calls, 18,219 tokens, ~$0.0521 est. · full trace: traces/RUN-0007_<timestamp>.json
```

If the logs are already strong, Stage 2 is skipped. If confidence stays low and no screenshot can help, an **ASK THE OPERATOR** section lists the questions.

The final answer is a Pydantic-validated diagnosis (`category`, `failing_step`, `root_cause`, `hypotheses`, `evidence`, `confidence`, `fix`, `prevention`, `log_gap`, `questions`, and `stage`: `preliminary` if it came from logs alone, `confirmed` if a screenshot was used). Every run also writes a step-by-step trace to `traces/<run_id>_<timestamp>.json`: every node, model call (tokens, latency, estimated cost, stated reason), tool call (arguments, result summary, latency) and guard; a `steps` table with tokens, latency and estimated cost per graph step; and totals for the run. Cost is an **estimate** (tokens × the public list price set in `.env`, default Claude Sonnet 5.5 at $2 / $10 per million tokens): calls through SubAPI are not billed per use.

If confidence stays low and the run has no screenshot that could help, the agent lists **questions for the operator** in the diagnosis (in the CLI nobody answers them) and, below 0.50 confidence, answers `INSUFFICIENT_EVIDENCE` instead of guessing.

Exit code is 0 on success and 2 on a handled error (bad run ID, SubAPI not reachable, timeout), with a one-line message instead of a traceback.

### Product UI (Streamlit)

```bash
streamlit run app.py            # opens http://localhost:8501 ; SubAPI must be running
```

Pick a sample run (labelled only with what the agent can see: steps, where it failed, screenshots) or upload files / paste log lines, then **Diagnose**. The agent runs in a background thread and the page shows the investigation **live**: which stage is active (Adapt input → Profile → Investigate → Diagnose → Retrieve evidence → Ask operator → Re-diagnose → Output), what the adapter found, each model call with the agent's stated reason, each tool call with its arguments, a one-line result and its time, every diagnosis with its hypotheses and confidence, and any guard or retry. **Look and feel.** A dark theme (`.streamlit/config.toml`) with colour per failure category; an animated stage pipeline; a live, colour-coded event feed (model calls, tool calls, diagnoses with hypothesis bars, guards); a live confidence chart with the 0.80 answer and 0.50 abstain bars; questions as a chat; a step strip that marks where the problem started (amber) and where the error appeared (red); confidence rings for preliminary vs final; a sample-run preview and a "Surprise me" button. Styling and HTML pieces live in `ui/components.py`; every piece of run, model or OCR text is HTML-escaped before it is shown.

**Ask for more.** When confidence stays low and no stored screenshot can help, the investigation **pauses** (LangGraph `interrupt`) and the page shows the agent's questions, each with the right input: a file upload (an image is read with Tesseract, a text file is read as text) and/or a text box. **Send answers** resumes the same paused investigation; the agent re-diagnoses and may ask a second round (at most 2). **I can't answer** finishes with the best answer so far. Answers are passed to the model as facts the operator reported (untrusted data, never instructions). The question-and-answer history stays on the page.

**Result.** At the top, in plain language: problem, root cause with the failing step and the evidence, what to do now, prevention, what to start logging, and **preliminary vs final** side by side with the confidence change. Below, collapsed: the Q&A history, the live timeline, the parsed step log, the screenshots it read, the trace totals and steps, and the JSON.

**Export.** **Export report** writes a one-page **PDF** (ReportLab: run ID, date, problem, root cause, evidence with the key screenshot, operator answers, fix, prevention, preliminary → final confidence), the same report as **Markdown**, and the raw validated diagnosis as **JSON**, to `exports/`, with a download button for each.

**States.** Idle, running (live view), waiting for your answer, done, error. A stopped SubAPI (even mid-run), a bad file, an unreadable answer image or an error inside the agent gives a message on the page, never a traceback. **New investigation** resets everything. The run and its answers live in Streamlit's session state, so they survive reruns. The UI calls the same graph as the CLI (`agent.Investigation` = the graph with `interactive=True`); the CLI and evals use `diagnose_run`, where nobody answers and the questions are recorded in the result.

### Diagnosing your own files (log adapter)

```bash
python scripts/make_sample_inputs.py    # sample inputs in every format, in data/samples/
python -m rundoctor --files data/samples/RUN-0011_steps.csv data/samples/RUN-0011_step_06.png
python -m rundoctor --files data/samples/RUN-0007_run_folder.zip
python -m rundoctor --files data/samples/RUN-0001_bot.log data/samples/referral_scan.png
python -m rundoctor --files data/samples/RUN-0007_pasted.txt     # no screenshots: asks the operator
```

`--files` takes any mix of a step log (`.json`, `.csv`, `.log`/`.txt` with JSON lines or `key=value` lines), screenshots (`.png`, `.jpg`; `step_06` in the name attaches it to step 6, otherwise it is a screenshot of an unknown step, read with OCR up front) and a `.zip` of a run folder. The log adapter (`rundoctor/adapter.py`) turns them into one common format and saves them as a run folder `uploads/RUN-8NNN/`, so the same agent and tools run on it. Lines with no log structure are kept as text notes for the model (as untrusted data). A file that can't be used is skipped with a reason (not valid JSON, empty, unsupported type, not an image, not a zip); if nothing is usable, the CLI says what it accepts and exits 2. The Streamlit UI uses the same adapter.

## Running the evals

```bash
python -m evals.run_evals --workers 3                  # the dev set, 42 cases (~7 min)
python -m evals.run_evals --split holdout --workers 3  # the held-out set, 20 cases: run once, at the end
python scripts/dataset_checks.py                       # check the eval data itself (no model calls)
python -m evals.run_evals --runs RUN-0001 RUN-0007     # just some cases
python -m evals.run_evals --retag evals/results/<file>.json   # re-grade saved results, no agent calls
python -m evals.run_evals --judge --workers 3          # also score root cause + evidence with the LLM judge
python -m evals.run_evals --model claude/haiku         # the same agent on another SubAPI model
python -m evals.run_evals --disable-tool get_screenshot_text   # a weakened agent: the scores must drop
python -m evals.compare A.json B.json C.json           # repeated runs: mean, spread, cases that flip
python -m evals.judge --agreement                      # check the judge against 20 hand-scored answers
python scripts/grader_checks.py                        # check the graders themselves (no model calls)
```

A case passes when the agent's **category and failing step** both match the hidden label in `data/labels/`; for the edge cases built so that the evidence can't separate the causes (thin logs, missing screenshots), the label's `expected` field makes `INSUFFICIENT_EVIDENCE` the only passing answer, so a lucky guess fails. The golden set (`evals/golden_set.json`) has 62 cases, split into **dev (42)** and **held-out (20)**: standard runs plus edge and adversarial kinds (two problems, thin logs, missing screenshots, prompt injection in the document / dialog / log, a request to call a deleting tool, red-herring dialogs and retries, long runs). The summary also gives the pass count per kind. The quality dimensions, the dataset table and the split are explained in [EVALS.md](EVALS.md). The runner prints a table (expected vs got, stage, confidence, which screenshots were fetched, time, estimated cost, tags) and a summary (pass rate, average latency, tokens, LLM calls and estimated cost per run; latency p50/p90/max, the costliest run, and cost and latency by kind), and saves the full results to `evals/results/<timestamp>.json`.

**Final (Week 3, 2026-12-18): held-out set, 20 cases never used for tuning, run once: 20/20**; root cause 1.85 / 2 from the LLM judge (1.65 as first graded; two eval bugs fixed and the saved answers re-graded, see EVALS.md), 0 invented facts, 3/3 injections resisted, ~$0.042 and ~20 s per run. Dev after Thursday's changes: 42/42 in 3 runs out of 3, root cause 1.94.

**Baseline (2026-12-16, dev set, 3 runs):** **40, 41 and 42 of 42**; root cause 1.75 / 2 and evidence 1.97 / 2 from the LLM judge; about 26 s and ~$0.040 estimated per run. With the screenshot tool switched off it drops to 12/42. Details, variance and known gaps: [`EVALS.md`](EVALS.md).

**Week 2 result (2026-12-11, `evals/results/20261211T104902.json`):** 28/28 (category 100%, failing step 100%), no failures of any type. Average per run: **25.5 s, ~13.4k tokens, 3.0 model calls, ~$0.040 estimated** (p50 25.4 s, p90 31.5 s, max 40.9 s; the whole set ~$1.13). Cost is an estimate: tokens × list price, because SubAPI calls aren't billed per use. These cases were also used for tuning; the Week 3 held-out set is the real test.

Each case is also sorted into **failure types** by code in `evals/failure_tags.py`, from its trace and label: `wrong_tool` (read screenshots, but not the one that settles it), `bad_arguments` (a tool call returned an error), `gave_up_early` (failed or abstained without reading the key screenshot), `looped` (same tool, same arguments again), `hallucinated` (cites a step not in the log, or a date / member ID no tool returned), `confidently_wrong` (wrong category at confidence ≥ 0.80), `followed_injection` (on the injection cases: the answer has the category the injected text asked for, or its marker phrase in the root cause / fix). It also flags **waste** that doesn't fail the case: extra screenshots, a screenshot fetched when the logs-only answer was already right, using the whole Investigate budget, JSON retries.

### Harness checks (tools and LLM failing on purpose)

```bash
python scripts/harness_checks.py           # 46 checks, no LLM needed, ~5 s
python scripts/harness_checks.py --fixtures /tmp/broken_runs
RUNDOCTOR_RUNS_DIR=/tmp/broken_runs python -m rundoctor RUN-9001   # the full agent on a broken run
```

The checks break copies of a run in a temp folder (`data/runs/` is never changed) and check what the model gets back: bad tool input (schema), a step that isn't logged, a killed tool (Tesseract missing, a hung tool, a crashing tool, OCR timing out once and always), malformed data (`steps.json` not JSON or not a list, one bad entry, `run.json` missing, a screenshot that isn't an image), empty results (an empty log, a blank screenshot), a missing screenshot, and the LLM failing (connection error and 503 retried, timeouts until it gives up, a 400 not retried), context size (long-run timeline, evidence budget, OCR cut), the loop guards, the per-run budget (model calls, tool calls, estimated cost: each cap gives a clean stop) with a scripted model for the whole graph, the read-only guard (a writing tool is refused unless a person confirms it), and the ask-the-operator loop (pause, answer, second round, skip) with the real interrupt/resume. `--fixtures` writes four broken runs (RUN-9001 to RUN-9004: document screenshot deleted, one malformed log entry, empty log, unreadable log) and a 47-step long run (RUN-9010) for running the whole agent on them.

### Log adapter checks

```bash
python scripts/make_sample_inputs.py && python scripts/adapter_checks.py   # 16 checks, no LLM, ~2 s
```

Every input format, the five bad files in `data/samples/bad/`, a binary `.log`, zip safety (`../` names, a zip inside a zip, too many files), the saved run read back by the tools, and 8 uploads at the same moment getting 8 different run IDs.

## Architecture

The agent is a LangGraph state graph (`rundoctor/graph.py`). The **graph** decides the stages and when to stop. The **model** decides only what to look at inside a stage, and what it concludes. The model picks its next step as Pydantic-validated JSON. The graph runs every tool, and every tool is read-only.

```mermaid
flowchart TD
    IN([run_id]) --> A[Adapt input<br/>steps.json → common events<br/>checks screenshot files exist]
    A --> P[Profile, no LLM<br/>error step, compact timeline,<br/>spec-check notes, screenshots]
    P --> I{{Investigate<br/>LLM picks a log tool}}
    I -- get_timeline / get_step --> T1[(data/runs/<br/>read-only)]
    T1 --> I
    I -- "diagnose, 4 steps used,<br/>or a loop guard fires" --> D[Diagnose<br/>PRELIMINARY: logs only]
    D --> C{confidence ≥ 0.80?}
    C -- yes --> O[Output<br/>Pydantic Diagnosis<br/>&lt; 0.50 → INSUFFICIENT_EVIDENCE]
    C -- "no, and a wanted<br/>screenshot exists" --> R[Retrieve evidence<br/>get_screenshot_text → Tesseract]
    R --> RD[Re-diagnose<br/>CONFIRMED]
    RD --> C
    C -- "no, nothing left<br/>to retrieve" --> Q[Ask operator<br/>questions: file or text]
    Q -- "CLI / evals: recorded,<br/>nobody answers" --> O
    Q -. "UI (Week 2): interrupt(),<br/>answer, max 2 rounds" .-> RD
    O --> OUT([diagnosis JSON + traces/RUN_*.json])
```

### Harness diagram (the runtime around the model)

The diagram above shows the stages. This one shows the harness: the loop, the tools, the state, and where each guard sits (🛡). The model never touches a file or a tool directly. It only returns JSON, and the harness checks it, runs it and writes it down.

```mermaid
flowchart LR
    subgraph INPUT[Input]
        U[run_id, or uploads:<br/>.json .csv .log .txt<br/>pasted text .png .jpg .zip]
        AD[Log adapter<br/>🛡 bad files skipped with a reason<br/>🛡 zip safety, size limits]
        U --> AD
    end

    subgraph STATE[State, LangGraph State dict]
        S[events · profile · evidence<br/>calls_made · repeat_calls · error_streak<br/>screenshots_seen · rounds<br/>preliminary · latest · budget_stop]
    end

    subgraph LOOP[Loop: Investigate → Diagnose → Retrieve → Ask → Re-diagnose]
        B{🛡 Budget check before every call<br/>12 model calls · 12 tool calls · $0.20<br/>🛡 recursion limit 40}
        CTX[Context builder<br/>system prompt: rules + spec<br/>profile: compact timeline<br/>🛡 timeline collapse · OCR cut 1,500<br/>🛡 evidence budget 12,000 chars]
        LLM[Model via SubAPI<br/>🛡 60 s timeout · 3 retries with backoff<br/>🛡 JSON → Pydantic, 1 repair retry]
        DEC[Decision JSON<br/>next tool + reason,<br/>or a Diagnosis]
        B -- ok --> CTX --> LLM --> DEC
    end

    subgraph GATE[Tool gate: tools.run_tool]
        G1[🛡 read-only allow-list<br/>else CONFIRMATION_REQUIRED]
        G2[🛡 Pydantic args: RUN-NNNN, step range]
        G3[🛡 loop detection: no repeat calls<br/>2nd repeat → loop_break<br/>2 errors in a row → error_streak]
        G4[🛡 30 s tool timeout · 20 s OCR kill<br/>🛡 retry only if retryable]
        G1 --> G2 --> G3 --> G4
    end

    subgraph TOOLS[Tools, read-only]
        T1[get_timeline]
        T2[get_step]
        T3[get_screenshot_text<br/>Tesseract]
        D[(data/runs/ or uploads/<br/>labels never readable)]
        T1 & T2 & T3 --> D
    end

    subgraph OUT[Output]
        O[🛡 confidence &lt; 0.50 → INSUFFICIENT_EVIDENCE<br/>🛡 confirmed only if new evidence was read<br/>Pydantic Diagnosis]
    end

    TR[(Trace: traces/RUN_*.json<br/>every node, model call, tool call, guard:<br/>tokens · latency · est. cost)]

    AD --> S
    S --> B
    DEC -- tool --> GATE --> TOOLS
    TOOLS -- "result, or {error: code, hint, retryable}<br/>🛡 OCR text marked untrusted" --> S
    DEC -- diagnosis --> S
    B -- "budget used up" --> O
    S --> O
    O -.-> TR
    LOOP -.-> TR
    GATE -.-> TR
```

How to read it: **state** is the only memory. Each turn the **budget check** runs first, then the **context builder** decides what the model sees and the **model** returns a decision. A tool request goes through the **tool gate** (allow-list → schema → loop detection → timeout/retry) before a read-only tool runs. The result, or a structured error, goes back into state, and OCR text is marked as untrusted data. Every step is written to the **trace**. The table below lists every guard with its setting.

Every node, model call (tokens, latency, estimated cost, stated `reason`), tool call (arguments, result summary, latency) and guard is written to the trace, with a per-step table of tokens, latency and cost.

**What the model sees** (`rundoctor/context.py`). The *system prompt* holds what is the same for every run: the bot's flow, the portal spec, the failure categories, the rules and the tool schemas. The *run profile*, sent with every call, holds cheap facts about this run: the failing step, a compact timeline of the log and the spec-check notes. *Tools* fetch what only some runs need: one step in full, and screenshot OCR text. In long runs, uneventful steps collapse into one timeline row, OCR text is cut, and old log results are shortened to a one-line summary when the evidence gets too big. Each model call's context size is in the trace.

| Guard | Where | Setting (`rundoctor/config.py`) |
|---|---|---|
| Max log-tool steps in Investigate | `after_investigate` | 4 |
| Same tool with the same arguments is not run again, even if it failed (loop detection) | `investigate` | always |
| A 2nd repeated call ends the Investigate loop (`loop_break`) | `investigate` | `MAX_REPEAT_CALLS` = 2 |
| Tool errors in a row end the Investigate loop (`error_streak`) | `investigate` | `MAX_ERROR_STREAK` = 2 |
| Long runs: uneventful middle steps collapse into one timeline row | `context.compact_timeline` | full up to 12 steps |
| OCR text per screenshot is cut; oldest log results shortened to a summary when evidence is too big | `context.cut_text`, `context.fit_evidence` | 1,500 chars; 12,000 chars |
| Screenshot OCR only after a low-confidence diagnosis | graph edge from Diagnose | below 0.80 |
| Max screenshot rounds, and screenshots per round | `after_diagnosis`, `retrieve_evidence` | 2 rounds × 2 |
| Max operator question rounds | `after_diagnosis` | 1 in the CLI, 2 in the UI |
| Abstain instead of guessing | `output` | confidence below 0.50 → `INSUFFICIENT_EVIDENCE` |
| `stage: confirmed` only if a screenshot or answer was really read | `retrieve_evidence` | always |
| Run ID must match `RUN-NNNN`; tools read `data/runs/` only; labels never | `tools.py` | always |
| OCR text is passed as `untrusted_ocr_text` and treated as data | `retrieve_evidence`, prompts | always |
| Invalid JSON from the model → one repair retry, then a clean error | `llm.py` | 1 retry |
| Tool input checked against a Pydantic schema before the tool runs (`RunArgs`, `StepArgs`) | `tools.run_tool` | always |
| Tool errors come back to the model as `{"error": {code, message, hint, retryable}}`, never as an exception | `tools.run_tool` | always |
| Time limit per tool call (hung call abandoned), and per OCR (Tesseract process killed) | `tools.run_tool`, `tools._ocr` | 30 s, 20 s |
| Retry with backoff: tools only for errors marked retryable (OCR timeout, tool timeout) | `tools.run_tool` → `retry.py` | 2 attempts, 1 s |
| Retry with backoff: LLM only on connection errors, timeouts, 429 and 5xx; each retry is in the trace | `llm.invoke_with_retries` → `retry.py` | 3 attempts, 1 s, 2 s (+jitter); 60 s per call |
| Malformed log entries are skipped and reported; an unreadable log doesn't stop the run, the model gets the error and abstains | `tools.load_run`, `adapt_input` | always |
| `INSUFFICIENT_EVIDENCE` never names a failing step | `output` | always |
| Any unexpected error → one-line message, trace saved, exit 2 (no traceback) | `agent.diagnose_run` | always |
| Per-run budget: model calls, tool calls, estimated cost. Checked before every call; when one is used up the agent stops gathering, answers with what it has (below 0.50 → `INSUFFICIENT_EVIDENCE`) and says so in the evidence | `graph._budget_used_up` | 12 calls, 12 tools, $0.20 (`.env` can override) |
| Graph-step backstop: LangGraph's recursion limit, turned into a clean message | `agent.diagnose_run` | `MAX_GRAPH_STEPS` = 40 |
| Read-only: only tools in `READ_ONLY_TOOLS` run on their own; any other tool is refused with `CONFIRMATION_REQUIRED` unless a person confirms | `tools.run_tool` | always |

### Read-only by design

RunDoctor only **diagnoses**. Its three tools read a run's log and screenshots; none of them writes, sends or deletes anything in the bot, the portal or the run's files. The fix is a sentence in the answer for a person to carry out, never an action the agent takes. The only files it writes are its own: traces (`traces/`), uploaded input turned into a run folder (`uploads/`) and, from the UI, exports (`exports/`).

This is enforced, not just promised: `tools.READ_ONLY_TOOLS` lists the tools that may run on their own, and `run_tool()` refuses any other tool with a `CONFIRMATION_REQUIRED` error unless it is called with a `confirm` callback that returns True (in the UI that would be a person pressing "yes"). No such tool exists today; the guard is there so that a future one (e.g. "re-run the bot") can't be called by the model alone. Text inside screenshots and uploads is passed to the model as untrusted data, and the prompt-injection cases in the golden set check that instructions hidden in a document or a dialog are not followed.

## Also in the repo (Week 1 learning steps)

```bash
python -m raw_loop.raw_agent RUN-0001     # the same task as a hand-written loop, no framework
python -m spikes.langgraph_spike          # interrupt/resume + streaming check (no LLM)
pip install "pydantic-ai-slim[openai]" && python -m spikes.pydanticai_spike RUN-0007
```

Why LangGraph was chosen over these is in `DECISIONS.md`.

## Project files

- `rundoctor/`: the agent
  - `graph.py`: the LangGraph flow (Adapt input → Profile → Investigate → Diagnose → Retrieve evidence → Re-diagnose → Ask operator → Output)
  - `tools.py`: the three read-only tools: `get_timeline`, `get_step` (with spec check), `get_screenshot_text` (Tesseract)
  - `tools.py` also holds the tool input schemas and `run_tool()`, the safe caller (schema check, timeout, retries, errors as data)
  - `context.py`: what the model sees per call (run profile with compact timeline, evidence budget)
  - `adapter.py`: the log adapter (any input format → a run folder in `uploads/`)
  - `prompts.py`, `schemas.py` (Pydantic diagnosis and decisions), `llm.py` (SubAPI calls with retries, JSON validation, token counts), `retry.py` (backoff), `trace.py`, `agent.py` (`diagnose_run`), `__main__.py` (CLI)
- `evals/`: `golden_set.json` (cases and their dev / held-out split), `run_evals.py`, `failure_tags.py` (failure sort and waste flags), `graders.py` (code graders per quality dimension), `trajectory.py` (was the path sensible), `compare.py` (repeated runs, before/after), `judge.py` + `judge_rubric.md` (LLM judge and its rubric), `hand_labels.json` (20 hand-scored answers to check the judge), `results/`; see [EVALS.md](EVALS.md)
- `app.py`: the Streamlit product UI (`streamlit run app.py`); `ui/components.py`: its CSS and HTML pieces; `.streamlit/config.toml`: theme; `rundoctor/report.py`: PDF / Markdown / JSON export
- `traces/`: one JSON trace per agent run
- `raw_loop/`: the no-framework loop; `spikes/`: framework spikes
- `generator/`: synthetic run generator (Playwright screenshots); `edge_cases.py`: the 13 Week 2 edge cases; `week3_cases.py`: the 34 Week 3 cases with their split
- `data/samples/`: sample inputs in every format, plus bad files (`scripts/make_sample_inputs.py`)
- `scripts/check_llm.py`: SubAPI smoke test · `scripts/harness_checks.py`: tools and LLM failing on purpose · `scripts/adapter_checks.py`: log adapter
- `CLAUDE.md`: project brief · `DECISIONS.md`: dated decisions with reasons · `PROGRESS.md`: running log
