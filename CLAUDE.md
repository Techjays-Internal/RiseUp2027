# RunDoctor — project brief for Claude Code

This file gives you the full context for this project. Read it before doing any work, and follow it unless I say otherwise in chat. The proposal is in `docs/RunDoctor_RiseUp_Proposal.pdf`. The weekly deliverables below follow the RiseUp 2027 Engineering 3-week playbook.

## What we are building

RunDoctor is an AI agent that finds the root cause of failed software and automation runs from whatever logs exist. For Rise Up (Techjays' three-week AI bootcamp, Dec 2026) it is built and proven on one domain: **RPA/OCR automation**.

It works in two stages:

1. **Preliminary:** from the text logs alone, give the most probable cause, ranked alternatives and a confidence score that reflects how much evidence exists.
2. **Confirmed:** if confidence is low, retrieve extra evidence the run already stored (the screenshot of the failing step), read it with OCR, and re-diagnose to a confirmed cause.

If the evidence is not enough, it must say "insufficient evidence" instead of guessing.

When confidence is low and the evidence can't be retrieved from the run's stored artifacts, the agent **asks the operator** specific questions (e.g. "upload the screenshot for step 3", "what DOB is shown on the source document?"), at most 2 rounds, then gives its best answer with an honest confidence or "insufficient evidence".

**User:** an automation or support engineer who must explain why a bot run failed.
**Done looks like:** given a failed run ID, the correct failure category, failing step and root cause, backed by evidence, with an honest confidence score.

## Hard rules

- **Synthetic data only.** No real client or project logs, screenshots, names, records or secrets. Never mention any client or internal project name in code, data, docs or commits.
- **No paid APIs.** All LLM calls go through SubAPI, the team's local OpenAI-compatible wrapper (https://github.com/arjun-techjays/subAPI), at `http://127.0.0.1:8787/v1`. It runs on my existing Claude Code and Codex subscriptions.
  - Use only `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` from `.env`. The key is only SubAPI's local gateway key, if set.
  - Never use, ask for or create an OpenAI, Anthropic or other paid key, and never call a provider API directly.
  - Never sign up for or add any paid service or tool. Screenshots are read locally with Tesseract OCR.
  - If something seems to need a paid key or service, stop and ask me.
- **Keys and settings live in `.env`, never in code.** Commit `.env.example`, never `.env`. The evaluator copies `.env` into its working copy to run the agent.
- **Submission is through `bootcamp-submit` only.** No manual pushes to the bootcamp repo. Local git commits are fine.
- **Stay in scope.** Do the must-haves for the current week first. Don't add stretch or out-of-scope items unless I ask.
- Ask me before installing anything system-wide or changing anything outside this folder.

## Required project files (from the playbook)

There's no required folder layout, but the evaluator reads the repo to find its way around, so it must be easy to follow.

- **README.md:** the problem statement (user, task, what "done" looks like), why this needs an agent rather than a single LLM call, setup, how to run the agent, how to run the evals, and an architecture sketch (Week 2: a harness diagram).
- **DECISIONS.md:** dated decisions with reasons (framework choice, trade-offs, weekly reflections).
- **A step-by-step trace for every run:** model calls, tool calls, tool results, tokens, latency (and estimated cost from Week 2). Save each trace as JSON in `traces/`.
- **EVALS.md (Week 3):** what is measured and why, baseline vs final, known gaps.
- **PROGRESS.md:** my own running log of what's done and what's next.
- The project must work from a fresh clone, following the README.

## Tech stack

- Python 3.11+, LangGraph, langchain-openai, Pydantic
- Playwright (renders synthetic pages and captures screenshots)
- Tesseract OCR via `pytesseract`
- Streamlit (product UI) and ReportLab (PDF export); free libraries only. Add these when the UI work starts, not before.
- LLM: `ChatOpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"], model=os.environ["LLM_MODEL"])`. The model name is a SubAPI alias (one for Claude, one for Codex/GPT).
- SubAPI's function calling is experimental. If native tool calls are unreliable, have the agent choose its next tool through a structured JSON output (Pydantic schema), and record that decision in DECISIONS.md.
- SubAPI may not report token usage. If it doesn't, estimate tokens locally (e.g. with tiktoken), label them "estimated" in the trace, and note this in DECISIONS.md. Cost is estimated from tokens × public list price, since calls aren't billed per use.

## Domain and data

- A synthetic bot reads a referral document with OCR, fills a web portal form (name, member ID, DOB and similar fields) and submits it.
- Three failure types:
  1. **OCR digit misread** (e.g. DOB 07/11/1985 read as 01/11/1985, so the portal lookup fails)
  2. **Date-format mismatch** (DD/MM typed where the portal expects MM/DD, so a validation error occurs)
  3. **Pop-up blocking a step** (an unexpected dialog, so a field isn't filled or the step times out)
- Each run stores a JSON step log (step number, action, field, value, result, error code) and one screenshot per step. There are **no OCR confidence scores** in the logs; that is the realistic "thin logs" case.
- Each run also stores a hidden ground-truth label (failure type, failing step, root cause). The agent must never read it; only the evals do.
- The generator should be able to produce as many runs as needed (the eval set grows to 50+), plus edge cases: two issues in one run, too little evidence, missing screenshots, and one document containing injected instructions (for the Week 2 prompt-injection test).

## Agent design

LangGraph flow:

`Adapt input → Profile → Investigate → Diagnose → (confidence low and screenshot available?) → Retrieve evidence → Re-diagnose → (still low and evidence not retrievable?) → Ask operator (interrupt, max 2 rounds) → Re-diagnose → Output`

- **Log adapter:** every input (step-log `.json`, `.log`, `.txt`, `.csv`, pasted text, `.png`/`.jpg` screenshots via Tesseract, a `.zip` of a run folder, free-text operator answers) is auto-detected and converted into one common event format before the agent sees it. Unparseable input gives a clear message, never a crash.
- **Ask operator:** a LangGraph `interrupt`. Each question names the input it needs (file upload or text) and why. In the UI the operator answers; in the non-interactive CLI/eval mode nobody answers, so the questions are recorded in the output and the agent finalises with its best answer or "insufficient evidence".
- **The CLI must keep working** (`run_id` in, diagnosis + trace out) because the evaluator uses it. The UI is a layer on the same agent, not a separate code path.

Tools (2–3, per the playbook): `get_timeline(run_id)`, `get_step(run_id, step)`, `get_screenshot_text(run_id, step)` (Tesseract on the stored screenshot). A simple spec check (field formats, expected flow) may live inside `get_step` or the prompt.

Output is a Pydantic-validated diagnosis:

```json
{
  "run_id": "RUN-0007",
  "stage": "preliminary | confirmed",
  "category": "OCR_MISREAD | DATE_FORMAT | POPUP_BLOCKED | INSUFFICIENT_EVIDENCE",
  "root_cause": "one sentence",
  "failing_step": 3,
  "hypotheses": [{"cause": "...", "confidence": 0.4}],
  "evidence": ["log or screenshot facts used"],
  "confidence": 0.0,
  "fix": "...",
  "prevention": "...",
  "log_gap": "what the automation should start logging",
  "questions": [{"ask": "Upload the screenshot for step 2", "input": "file | text", "why": "..."}]
}
```

`questions` is empty when the agent didn't need to ask.

## Product UI (must-have)

A Streamlit page that works like an investigation conversation. Build it **after the Week 1 CLI agent works**: a basic version by Friday of Week 1 if time allows, otherwise early Week 2.

1. **Inputs, in any combination:** log files (`.json` step log, `.log`, `.txt`, `.csv`), pasted log text, screenshots (`.png`, `.jpg`), a `.zip` of a run folder, and free-text answers to the agent's questions. All go through the log adapter.
2. **Plain-language result at the top:** Problem (one sentence); Root cause (why, with the failing step and the evidence used); What to do (fix now plus prevention); Confidence, and whether it's preliminary or confirmed.
3. **Ask for more:** when confidence is low, show the agent's questions, each with the right input box (file upload or text). On answer, re-diagnose and show preliminary vs confirmed side by side with the confidence change. At most 2 rounds. Keep the question-and-answer history visible.
4. **Details (collapsible):** parsed events, screenshots used, trace (tools called, tokens, latency).
5. **Demo helper:** a "try a sample run" dropdown of generated runs, including thin-log runs that trigger the ask-for-more flow.
6. **Live investigation view:** while the agent runs, show how it is processing the input, step by step and as it happens (streamed from the LangGraph graph, not shown only at the end):
   - which stage is active: Adapt input → Profile → Investigate → Diagnose → Retrieve evidence → Ask operator → Re-diagnose → Output
   - what the adapter detected (e.g. "steps.json: 7 step events; 2 screenshots; 1 unparseable file skipped")
   - each tool call with its arguments, a short result summary and its time (e.g. `get_screenshot_text(RUN-0001, 2)` → "DOB 03/13/1970", 0.4 s)
   - the agent's stated reason for each decision (a short `reason` field in its structured output, e.g. "confidence 0.40 is low; the step 2 screenshot can separate OCR misread from date format"), not hidden model reasoning
   - the hypotheses and confidence as they change after each piece of evidence
   After the run, this timeline stays on the page (collapsed) next to the result.
7. **Export:** an Export button with **PDF** (a clean one-page failure report: run ID, date, problem, root cause, evidence with the key screenshot, fix, prevention, confidence, preliminary vs confirmed), **Markdown** (the same report as text, for tickets or chat) and **JSON** (the raw validated diagnosis). Also save exports in `exports/`.

**Quality bar: the UI must work properly, not just demo once.**
- Starts with one command from a fresh clone (`streamlit run app.py`), as documented in the README.
- Never shows a Python traceback. Bad files, a stopped SubAPI, an OCR failure or a timeout each give a clear message on the page saying what to do.
- Clear states at all times: idle, running (with the live view), waiting for your answer, done, error. No frozen page during LLM calls; a Reset/New investigation button.
- Answers and uploads survive Streamlit reruns (session state); the question-and-answer history is never lost mid-investigation.
- Checked by hand on every sample run and on each input format before it is called done; the checks are listed in PROGRESS.md.

Only synthetic data goes into the UI.

## Weekly rhythm

Monday: the week's goal starts. Daily: build. **Friday: run `bootcamp-submit` by 6 PM IST** (code is frozen on a locked branch and evaluated on my machine, so SubAPI must be running). Saturday: show and tell.

## Week 1 · Frameworks (Dec 1–5)

**Goal by Friday:** a working end-to-end agent on a framework chosen for stated reasons, plus a first golden set of 10–15 cases.

We started late (Wednesday), so the days are compressed:

- **Wednesday:**
  - Project setup: venv, requirements.txt, .env.example, README, DECISIONS.md, PROGRESS.md.
  - Install `bootcamp-submit` and run `bootcamp-submit check` (I'll provide it); confirm SubAPI works from `.env`.
  - README problem statement; a paragraph on why an agent and not one LLM call; 5 example inputs with expected behaviour.
  - Generator: about 15 synthetic runs across the three failure types, with step logs, screenshots and hidden labels.
- **Thursday morning:**
  - A **raw agent loop with no framework**: model call → tool call → tool result → repeat, with 1–2 tools and a max-steps limit. Note in DECISIONS.md what was tedious to hand-roll.
  - Shortlist 3 frameworks (e.g. LangGraph, PydanticAI, OpenAI Agents SDK) against this problem; spike the top 2 briefly; record the choice and trade-offs in DECISIONS.md.
- **Thursday afternoon:**
  - Rebuild in LangGraph with the 3 tools and the two-stage flow.
  - A JSON trace for every run.
  - 10–15 eval cases with a simple pass/fail runner (category and failing step match the hidden label).
  - README: how to run the agent and the evals.
- **Friday:**
  - Fix the worst eval failures.
  - Add an architecture sketch to the README and check it works from a fresh clone.
  - Add a reflection to DECISIONS.md: what the framework made easy and what got in the way.
  - Commit, then run `bootcamp-submit` by 6 PM IST.
- **Saturday:** demo: a failed run goes in, preliminary → screenshot → confirmed cause comes out, with the trace and the first eval score.

## Week 2 · Harness (Dec 7–12)

**Goal by Friday:** the agent survives the real world. Tools fail gracefully, context stays under control, risky actions are guarded, and every run is observable and costed. "Harness" means the runtime around the model, not the eval setup.

- **Monday:** review Week 1 feedback (top 3 issues); run the golden set and sort failures (wrong tool, bad arguments, gave up early, looped, hallucinated); add per-step tokens, latency and estimated cost to the trace.
- **Tuesday:** validate tool inputs against schemas; add timeouts and retries with backoff on external calls (LLM, OCR); return errors to the model in a form it can act on; test by hand (a killed tool, malformed data, an empty result, a missing screenshot).
- **Wednesday:** decide what goes in the system prompt vs what is fetched on demand; truncate or summarise old steps in long runs; add loop detection (the same tool with the same arguments repeated).
- **Thursday:**
  - Guardrails: a per-run cap on steps and cost with a clean stop; the "insufficient evidence" answer instead of a guess.
  - RunDoctor is read-only, so it never writes, sends or deletes. Document that, and require confirmation before any future action that would.
  - Prompt-injection test: a synthetic document whose OCR text contains instructions; the agent must treat tool output as untrusted data.
  - Grow the golden set to 25+, including Monday's failures.
- **Friday:** harness diagram in the README (loop, tools, state, where the guards sit); average cost and latency per run across the golden set; DECISIONS.md; `bootcamp-submit` by 6 PM IST.
- **Product UI:** finish it if it wasn't done in Week 1 (see "Product UI (must-have)").
- *Stretch:* a small known-issues memory (a file of confirmed causes the agent reads before diagnosing); Langfuse.

## Week 3 · Evals (Dec 14–19)

**Goal by Friday:** show with numbers how good the agent is, where it fails, and how much it improved this week. A good eval suite notices when the agent gets worse.

- **Monday:** define 3–5 quality dimensions (e.g. category correctness, root-cause correctness, evidence grounding, calibration/abstention, safety). Grow the dataset to 50+ with edge and adversarial cases. Split it into a dev set and a held-out set.
- **Tuesday:** code-based graders where possible (category and failing-step match, schema, required fields). An LLM-as-judge with a clear rubric for root-cause and evidence quality. Hand-label 15–20 cases, measure judge agreement, fix the rubric, record the number.
- **Wednesday:**
  - Trajectory checks: right tools, sensible order, no wasted steps; screenshot fetched only when needed.
  - Run everything 3 times and report the variance.
  - Baseline report: scores per dimension, cost, latency.
  - Check the evals can fail: weaken the agent (a smaller model, the screenshot tool disabled) and confirm the scores drop.
  - Compare Claude vs GPT through the SubAPI aliases.
- **Thursday:** pick the 2 biggest failure categories; make one change at a time and re-run the dev set; check for regressions; keep a before/after table.
- **Friday:** run the held-out set once and report it honestly; write EVALS.md; prepare a 10-minute final demo (the product, one hard case, the eval numbers); `bootcamp-submit` by 6 PM IST.

## Out of scope

More failure types or domains, Slack/Jira integrations, production deployment.

## How to work with me

- I work about an hour a day. Keep each step small; after each one, tell me what you built, how to run it, and what to check.
- Keep PROGRESS.md and DECISIONS.md current as you go.
- On Thursdays, draft the Friday write-up from what was actually built: problem, what I built, how to demo it, results, what's next. Also draft a short Saturday demo script.
- Prefer simple, readable code; I need to present and explain it.
