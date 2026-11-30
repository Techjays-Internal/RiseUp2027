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

```bash
cd rundoctor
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
python -m generator.generate_runs --count 60   # more runs, same mix, deterministic (seed 7)
```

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
    5 model calls, 18,703 tokens · full trace: traces/RUN-0007_<timestamp>.json
```

If the logs are already strong, Stage 2 is skipped. If confidence stays low and no screenshot can help, an **ASK THE OPERATOR** section lists the questions.

The final answer is a Pydantic-validated diagnosis (`category`, `failing_step`, `root_cause`, `hypotheses`, `evidence`, `confidence`, `fix`, `prevention`, `log_gap`, `questions`, and `stage`: `preliminary` if it came from logs alone, `confirmed` if a screenshot was used). Every run also writes a step-by-step trace to `traces/<run_id>_<timestamp>.json`: every node, model call (tokens, latency, stated reason), tool call (arguments, result summary, latency) and guard.

If confidence stays low and the run has no screenshot that could help, the agent lists **questions for the operator** in the diagnosis (in the CLI nobody answers them) and, below 0.50 confidence, answers `INSUFFICIENT_EVIDENCE` instead of guessing.

Exit code is 0 on success and 2 on a handled error (bad run ID, SubAPI not reachable, timeout), with a one-line message instead of a traceback.

## Running the evals

```bash
python -m evals.run_evals --workers 3                  # the 15-case golden set (~3 min)
python -m evals.run_evals --runs RUN-0001 RUN-0007     # just some cases
```

A case passes when the agent's **category and failing step** both match the hidden label in `data/labels/`. The runner prints a table (expected vs got, stage, confidence, which screenshots were fetched, time) and a summary (pass rate, average latency, tokens and LLM calls per run), and saves the full results to `evals/results/<timestamp>.json`.

## Architecture

The agent is a LangGraph state graph (`rundoctor/graph.py`). The **graph** decides the stages and when to stop. The **model** decides only what to look at inside a stage, and what it concludes. The model picks its next step as Pydantic-validated JSON. The graph runs every tool, and every tool is read-only.

```mermaid
flowchart TD
    IN([run_id]) --> A[Adapt input<br/>steps.json → common events<br/>checks screenshot files exist]
    A --> P[Profile<br/>error step, error code,<br/>steps with screenshots; no LLM]
    P --> I{{Investigate<br/>LLM picks a log tool}}
    I -- get_timeline / get_step --> T1[(data/runs/<br/>read-only)]
    T1 --> I
    I -- "diagnose, or 4 steps used" --> D[Diagnose<br/>PRELIMINARY: logs only]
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

Every node, model call (tokens, latency, stated `reason`), tool call (arguments, result summary, latency) and guard is written to the trace.

| Guard | Where | Setting (`rundoctor/config.py`) |
|---|---|---|
| Max log-tool steps in Investigate | `after_investigate` | 4 |
| Same tool with the same arguments is not run again (loop detection) | `investigate` | always |
| Screenshot OCR only after a low-confidence diagnosis | graph edge from Diagnose | below 0.80 |
| Max screenshot rounds, and screenshots per round | `after_diagnosis`, `retrieve_evidence` | 2 rounds × 2 |
| Max operator question rounds | `after_diagnosis` | 1 in the CLI, 2 in the UI |
| Abstain instead of guessing | `output` | confidence below 0.50 → `INSUFFICIENT_EVIDENCE` |
| `stage: confirmed` only if a screenshot or answer was really read | `retrieve_evidence` | always |
| Run ID must match `RUN-NNNN`; tools read `data/runs/` only; labels never | `tools.py` | always |
| OCR text is passed as `untrusted_ocr_text` and treated as data | `retrieve_evidence`, prompts | always |
| Invalid JSON from the model → one repair retry, then a clean error | `llm.py` | 1 retry |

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
  - `prompts.py`, `schemas.py` (Pydantic diagnosis and decisions), `llm.py` (SubAPI calls, JSON validation, token counts), `trace.py`, `agent.py` (`diagnose_run`), `__main__.py` (CLI)
- `evals/`: `golden_set.json`, `run_evals.py`, `results/`
- `traces/`: one JSON trace per agent run
- `raw_loop/`: the no-framework loop; `spikes/`: framework spikes
- `generator/`: synthetic run generator (Playwright screenshots)
- `scripts/check_llm.py`: SubAPI smoke test
- `CLAUDE.md`: project brief · `DECISIONS.md`: dated decisions with reasons · `PROGRESS.md`: running log
