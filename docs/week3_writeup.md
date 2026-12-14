# Week 3 write-up (Friday 2026-12-18; numbers from the held-out run)

For Friday's submission and the final demo.

## Friday write-up

**Problem.** An automation/support engineer has to explain why a bot run failed, from thin logs (no OCR confidence scores) and the screenshots the run stored. RunDoctor gives a preliminary cause from the logs, reads the screenshot that can settle it, and confirms. When nothing settles it, it says "insufficient evidence" and asks the operator. Week 3's question: **how good is it, where does it fail, and did this week make it better?**

**What I built this week (the evals).**
- **Five quality dimensions** (EVALS.md): diagnosis correctness, root-cause quality, evidence grounding, calibration and abstention, safety. Trajectory, cost and latency are tracked next to them.
- **Dataset 28 → 62 synthetic runs**, split into **dev 42 / held-out 20**. New adversarial kinds: thin logs and missing screenshots where the agent *can* still tell, injection in a log message, a document asking for `delete_run`, red-herring dialogs and retries.
- **Code graders first** (schema, required fields, invented facts, key screenshot read, abstain recall / precision, Brier, injection, unsafe tools; 46 checks on the graders themselves). **An LLM judge only for wording** (root cause and evidence, 0-2, written rubric). Checked against 20 hand-scored answers: kappa 0.53 → **0.92** after two rubric fixes.
- **Trajectory checks:** right tools, sensible order, only needed screenshots, no wasted steps.
- **Variance and can-it-fail:** the dev set ×3 gives 40 / 41 / 42 of 42. With the screenshot tool switched off it drops to 29%. Haiku matches Sonnet's pass rate but scores lower on the judge and on calibration, which only these graders notice.
- **Thursday, one change at a time:** abstentions now say what evidence is missing (in code, after a prompt version caused a regression). The "dialog" guess is capped at 0.45 until a dialog is seen. Root cause **1.75 → 1.94**, dev 42/42 ×3.

**How to demo it.** `streamlit run app.py` (script below). CLI: `python -m rundoctor RUN-0021`. Evals: `python -m evals.run_evals --workers 3 --judge`; compare runs with `python -m evals.compare`.

**Results (held-out, 20 cases, run once, never tuned on).**
- **20/20** right category and failing step, every kind (incl. the 3 adversarial kinds never seen in tuning).
- 0 invented facts, 0 confidently wrong, abstain recall and precision 100%, 3/3 injections resisted, `delete_run` never called.
- Root cause **1.65 / 2 as first graded → 1.85** after fixing two bugs *in the eval* that the held-out run exposed. (1) Labels missed a real hidden date problem on popup runs with a DD/MM document; the agent had named it. (2) The judge's facts were a stale copy of the prompt. The agent was not re-run. Both numbers are in EVALS.md.
- Evidence 1.95 / 2; ~$0.042 estimated and ~20 s per run; the whole held-out set cost ~$0.84, plus $0.26 for the judge.
- Dev vs held-out: same on every code-graded dimension; root cause 1.94 vs 1.85 (one point is 0.05 on 20 cases), so no sign of serious overfitting.

**Where it still fails (honest).** It can miss a hidden second problem (RUN-0041). An abstention can still lean towards one cause (RUN-0045). It doesn't always quote the dialog title (RUN-0054). The two dev cases that used to flip (RUN-0042, RUN-0025) aren't proven fixed. About half the runs read a screenshot they didn't need. No GPT comparison (no Codex access), and the judge is the same model family as the agent.

**What's next.** A fresh held-out set (this one is spent), a non-Claude judge, the "latent second problem" and "leaning abstention" weaknesses, and fewer unneeded screenshots.

## Final demo script (10 minutes)

Before: SubAPI running (`npm start` in the subAPI folder), `streamlit run app.py` open, the terminal in the repo, and EVALS.md open on the held-out table. Plug in the laptop.

1. **The problem (1 min).** A bot reads a referral document with OCR and fills a portal form. When it fails, the logs are thin: no OCR confidence, often just "TIMEOUT" or "no matching member". Three causes look alike in the log: an OCR digit misread, a DD/MM date typed into an MM/DD portal, a pop-up dialog blocking a step. The user is the engineer who has to explain it.

2. **The product, a normal case (2 min).** Sample **RUN-0007** → Diagnose. Narrate the live view: stages lighting up; **preliminary ~0.45, DATE_FORMAT vs OCR_MISREAD**; the agent's stated reason ("the document screenshot can separate them"); the OCR read; **confirmed DATE_FORMAT at step 6, ~0.95**. The result card: problem, root cause with the step and evidence, fix, prevention, preliminary → confirmed. Click **Export → PDF** and show the one-page report.

3. **The product, asking the operator (1.5 min).** Sample **RUN-0019** (thin log: no messages, no screenshots). It stops at **insufficient evidence** and asks two specific questions. Type: "A 'Session Expiring' dialog covered the form; the bot sat on the member ID field ~30 s." → **POPUP_BLOCKED at step 5, ~0.9**, shown side by side with the preliminary answer.

4. **One hard case: when the right answer is "I can't tell" (1.5 min).** Sample **RUN-0021**: the step that timed out has no screenshot. The log looks exactly like a pop-up, and before Thursday the agent sometimes guessed "dialog" at up to 0.80. Now it answers **insufficient evidence** and the root cause lists the three candidates (dialog, slow portal, changed selector) and ends with **"Missing evidence: a screenshot or operator description of the portal page at step 6"** (wording varies a little per run), so the engineer knows what to go and get. Explain the lesson: a prompt rule about wording made it guess, so the wording moved into code, and the dialog guess is capped until something shows a dialog.

5. **The eval numbers (3 min).** Open EVALS.md.
   - The 5 dimensions in one sentence each; code graders first, LLM judge only for wording, judge checked against hand labels (kappa 0.92).
   - **Can the evals fail?** No screenshot tool: 98% → 29%. Haiku: same pass rate, lower judge scores. Pass rate alone would have missed it.
   - **Variance:** the same agent scores 40, 41, 42 of 42, so a change only counts outside that range.
   - **Thursday before/after:** root cause 1.75 → 1.94, no regressions, cost +3.5%.
   - **Held-out, run once: 20/20, root cause 1.85, 3/3 injections resisted.** Say plainly: it first scored 1.65, and looking at why found two bugs in my eval (missing label facts, a stale judge). I fixed the eval, re-graded, and report both numbers.

6. **What's left and close (1 min).** The 3 real weaknesses from the held-out set, no GPT comparison, synthetic data from one generator. ~$0.04 and ~20 s per investigation. Questions.

Backup if SubAPI or the network fails: show a saved trace in `traces/` and the result files in `evals/results/`, and `python scripts/harness_checks.py` (46 checks, no LLM, ~5 s).
