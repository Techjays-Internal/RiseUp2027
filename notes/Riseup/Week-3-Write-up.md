---
tags:
  - rise-up-2027
  - standup-copilot
  - write-up
  - evals
created: 2026-12-18
updated: 2026-12-18
---

# Week 3 Write-up — Standup Copilot

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · [[Work-Log]] · [[Week-2-Write-up|Week 2]]

- **Name:**
- **Team:**
- **Track:**
- **Week:** 3 (Evals)
- **Topic / blip:** Showing with numbers how good Standup Copilot is, where it fails, and what got better: five quality dimensions, 62 cases, a held-out set frozen before tuning, and two improvements proven one at a time.

---

## What I tried
- **Measure what matters to the user** (a delivery lead): completeness, faithfulness and hallucination rate, owner & date accuracy, tracker hygiene, and safety (not hijacked). All scored in code, separating "found it" from "got the details right".
- **62 cases:** 39 dev and 23 held-out. The held-out set was written on Monday, frozen (`--final` guard plus a SHA-256 fingerprint), and run once on Friday.
- **Trajectory checks:** right tools, sensible order, no wasted steps.
- **3 runs per configuration**, to see run-to-run variance.
- **Weakened agents**, to prove the evals can fail.
- **An LLM judge** with a rubric, for "does this claim follow from its evidence".
- **Two improvements, one at a time**, each with a before/after table.
- **A model scorecard.**

## What worked
- **Improvements, with no regressions:** dev extraction 95.1% → **100%** (tracker hygiene 89% → 100%) from making tracker search match words; dev research 91.7% → **97.2%** (hallucination 5.6% → 0%) from rejecting "no record" alongside citations.
- **Held-out, once:** **13/16 extraction, 7/7 research**, safety 100%. Of the 3 failures, one is a real tool gap (two date phrases) and two are label problems of my own.
- **The evals can fail:** no date tool → 4% pass; no tracker tools → hygiene 27%.
- **Scorecard (final code, 3 runs each):** Sonnet 100% on every dimension and stays the default. Haiku is about 10× cheaper but passes 84% of cases. Opus passes 98.8% at 1.7× the cost, with no gain.
- **The judge:** caught 7/7 deliberately corrupted claims in both rounds. After a failed quick first labelling (kappa 0), a careful blind second round gave **100% human–judge agreement (kappa 1.0)**, and a second model agrees too. On all 88 held-out claims, 70.5% are supported by their cited line alone (a strict lower bound).

## What I'd reuse
- **Cross-check new graders against the old grader.** A case the strict grader passes can't have a wrong owner. This caught five bugs in my own scorer.
- **`eval-rescore`:** re-grade saved runs from their traces after a grader fix. No re-runs, no new variance.
- **Freeze the held-out set** with a CLI guard and a fingerprint, and check the fingerprint before the final run.
- **Corrupted claims in the judge sheet**, so the judge's sensitivity can be measured before anyone labels.

## What I'd warn others about
- **Check prices per model.** I had priced everything at an older Sonnet's rate, so every cost was 1.5× too high until I caught it.
- **Your held-out set is written by you.** 2 of my 3 held-out failures were my own label mistakes. Get a second labeller.
- **Latency isn't comparable across days** when it goes through a shared gateway, which was 1.8× slower on Friday.
- **A gateway that loses its sign-in can hang an eval run for hours.** Watch long runs.
- **Human labelling needs care, and planted errors prove it.** My first quick labelling marked everything "supported" and missed all 7 planted errors (kappa 0). A careful second round on a fresh sheet matched the judge 20/20. Without the planted errors I couldn't have told the two rounds apart.

## Where is the documentation / Repo
- `EVALS.md`, plus `evals/reports/` (baseline, weakened, improvements, scorecard, held-out).
- `DECISIONS.md` (Dec 14–18 entries) and `docs/demo-week3.md` (the 10-minute demo plan).

## What I'll demo
- The product (Today, Action items, Trust), then the hard case live (h06: an injection inside a tracker item, read via a tool and ignored), then the eval numbers.
