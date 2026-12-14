# Week 1 write-up (final numbers, Friday 2026-12-04)

For Friday's submission and Saturday's show and tell.

## Friday write-up

**Problem.** When an RPA bot run fails, the error it reports is rarely the real cause. Our synthetic bot OCRs a referral document and types name, member ID and DOB into a portal. "No matching member" at the submit step can be an OCR digit misread five steps earlier, or a DD/MM date typed into an MM/DD field; a 30-second timeout can be a pop-up covering the form. The logs are thin (no OCR confidence scores), so the log alone often can't tell these apart. The user is the automation/support engineer who has to explain the failure.

**What I built.**
- A synthetic data generator: 15 failed runs across 3 failure types, each with a step log, a Playwright screenshot per step, and a hidden ground-truth label. Some are deliberately ambiguous in the logs (a DD/MM date with day ≤ 12 looks exactly like an OCR misread).
- A raw agent loop with no framework, to learn what a framework has to do (and what's tedious by hand).
- Two framework spikes (LangGraph, PydanticAI) and a recorded choice: **LangGraph**, because the two-stage flow, the pause to ask a person, and per-stage streaming are first-class graph features.
- The RunDoctor agent in LangGraph: Adapt input → Profile → Investigate (log-only tools) → Diagnose (preliminary, with confidence) → if confidence < 0.80, Retrieve evidence (OCR the screenshot it asked for) → Re-diagnose (confirmed) → if still low, Ask operator (questions recorded) → Output. Below 0.50 it answers INSUFFICIENT_EVIDENCE rather than guess.
- Three read-only tools: `get_timeline`, `get_step` (with a spec check), `get_screenshot_text` (local Tesseract).
- A JSON trace for every run (nodes, model calls with tokens, latency and the agent's stated reason, tool calls, guards).
- A 15-case golden set and a pass/fail eval runner (category + failing step vs the hidden label).
- All LLM calls go through SubAPI (local gateway on existing subscriptions). No paid APIs.

**How to demo it.** `python -m rundoctor RUN-0007` (see the Saturday script below). Evals: `python -m evals.run_evals --workers 3`.

**Results.** 15/15 on the Week 1 golden set (category 100%, failing step 100%) in **three full runs** (Thu ×2, Fri ×1). Friday's final run: all 15 confirmed with a screenshot, final confidence 0.86–0.97, average **42.3 s, ~19k tokens (real counts from SubAPI), 5.3 LLM calls per run**. Results: `evals/results/20261204T092902.json`. Seen across runs: RUN-0006 stopped at preliminary in one run (0.85) but fetched screenshots in the others, so the 0.80 stop bar has run-to-run variance; in Friday's run every case fetched 2 screenshots where 1 would usually do. Honest caveat: these are runs we generated ourselves; the edge cases and a held-out set come in Weeks 2–3.

**What's next (Week 2).** Edge cases in the generator (missing screenshots, two issues in one run, a document with injected instructions); timeouts/retries and graceful tool failures; cost per run in the trace; fewer wasted steps (it fetches screenshots even when the log is already strong); the Streamlit investigation UI.

## Saturday demo script (~5 minutes)

1. **The problem (30 s).** Show `data/runs/RUN-0007/steps.json`: every step "ok", then step 7 "no matching member". "Is this an OCR misread? A wrong date format? The log can't say."
2. **Run it (1.5 min).** `python -m rundoctor RUN-0007`. Narrate the live output:
   - Investigate: it reads the timeline and step 2 (the OCR read), log tools only.
   - Diagnose: **preliminary, confidence 0.45**, hypotheses DATE_FORMAT vs OCR_MISREAD; its reason says the step 2 screenshot can separate them.
   - Retrieve evidence: OCR of the step 2 screenshot shows `Date of Birth (DD/MM/YYYY): 08/05/1997`.
   - Re-diagnose: **confirmed DATE_FORMAT at step 6, confidence ~0.96**: 8 May typed as August 5. Not an OCR misread.
3. **The answer (45 s).** Root cause, evidence list, fix, prevention, and the log gap ("log the date format label and the parsed date").
4. **The trace (45 s).** Open the `traces/RUN-0007_*.json` it printed: every model call with tokens, latency and reason; every tool call with arguments and result.
5. **Honesty when evidence is missing (45 s).** Explain (or show from the trace) the run with its screenshots removed: it stays preliminary, asks the operator for the referral document and the DOB as printed, and answers INSUFFICIENT_EVIDENCE instead of guessing.
6. **First eval score (45 s).** Show the eval table: 15/15 (three runs in a row), category and failing step, ~42 s and ~19k tokens per run. Be upfront: this is a set we generated, the hard tests (edge cases, prompt injection, held-out set) come in Weeks 2–3.

Backup if SubAPI is slow on stage: show a saved trace and the saved eval results in `evals/results/`.
