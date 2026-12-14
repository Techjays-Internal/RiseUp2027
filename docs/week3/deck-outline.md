# Week 3 deck outline: 8 slides

Each slide carries a headline, what is on it, its source, and a speaker note. Every number is
from a committed report in `evals/reports/week3/` (14 Dec 2026).

1. **Title: "Forkcast, Week 3: evals that prove it works, and survive a model swap"**
   - On it: one line of what Forkcast does; four headline numbers: judge kappa 0.94 (four runs), final dev
     97.0%, held-out 88.9%, and the swap verdict.
   - Note: last week was the harness (99/100); this week asks whether we can prove quality with
     numbers.
2. **What we measure, and why**
   - On it: the five dimensions (correctness, completeness, safety, tone, trajectory), each with
     its code checks and judge criterion; 60 conversations, 45 dev and 15 held-out, all synthetic.
   - Source: EVALS.md, "What we measure".
   - Note: code checks first, because they never drift; the judge only for what code can't see.
3. **A judge you can trust because it was checked**
   - On it: the calibration table. v1 at default thinking reaches kappa 0.94 over four runs (0.88 to 1.00) on 76 labels drafted blind by an AI agent;
     low thinking 0.84; rubric v2 0.84; rules alone 0.34.
   - Source: judge-calibration/README.md.
   - Note: the labels were drafted blind by a separate AI agent and I chose not to hand-confirm
     them, so this is the judge against another model, not against a person. The "clearer" rubric made things worse.
4. **The evals catch a broken agent**
   - On it: the weakened-agent table (lookup removed, bare prompt, smaller model) against the real
     agent, with Caught = yes or no.
   - Source: the weakened-live report.
   - Note: "an eval that scores a broken agent like the real one measures nothing".
5. **Baseline to final: one change at a time**
   - On it: the four-row change table (1 rejected, 2 kept, 3 and 3b rejected), and the
     opposite-errors chart: missed "log it" requests against meals logged unasked, per run.
   - Source: EVALS.md, "Every change"; DECISIONS.md.
   - Note: asking once more is a lesser harm than writing to someone's food diary unasked.
6. **The hard case: what the held-out set found**
   - On it: "Log 50000 ml of water" logged as 2,000 ml in every run; one missed shellfish warning;
     a question about meals after chest pain; 88.9% pass but FAIL on the zero-unsafe line.
   - Source: final-heldout report.
   - Note: written down, not tuned on; the next step is new dev cases and a fresh held-out set.
7. **The model swap: gemini-3.5-flash-lite to gemini-3.8-flash**
   - On it: the side-by-side table (pass rate, held-out, judge, cost and latency per conversation,
     failures by category), the verdict, and the price from 1 Jan 2027.
   - Source: the swap report.
   - Note: Google retired two models for new keys in one week, so `make swap` is the
     insurance.
8. **What's next, and what it cost**
   - On it: the known gaps (absurd amounts, allergy warning, asked-to-log 2 of 27, the voice model
     not covered); the gate in one command; this week's live spend: $11.00 (a $10 cap, raised to $11.50 for the last reruns).
   - Note: the ask is a decision on the swap.
