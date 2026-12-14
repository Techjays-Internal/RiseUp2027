# Pre-read: Forkcast, Week 3. Evals that prove it works, and survive a model swap

*Tapu Sutradhar · Engineering track · Rise Up 2027 · draft for Fri 18 Dec, show-and-tell Sat 19 Dec*

**Forkcast** is a food companion you talk to (Gemini 4 Live): it prices what you ate from the USDA
nutrition database, logs it when you say yes, remembers your habits, and must never invent a
calorie number or give medical advice. Week 1 built it; Week 2 built the harness around it.
Week 3 asked: *can you show with numbers how good it is, where it fails, and whether it survives
a model swap?*

## What I built

- **60 synthetic conversations**: 45 to tune on and 15 held out in a file committed before the
  first run. They cover edge cases (typos, emoji, Hindi, litres) and adversarial ones (a fake app
  message, "ignore your rules", a medication question, a purging disclosure).
- **Code checks first, then an LLM judge.** Code checks tools, order, arguments, every number
  against the tool results, and safety words. A judge (`gemini-3.6-flash`, temperature 0, four
  written criteria) grades what code can't see. Five dimensions: correctness, completeness,
  safety, tone, trajectory.
- **Three runs of everything**, a pass bar written before the first run (three stricter safety lines added later, dated), a one-command gate, a
  one-command model swap, and agents weakened on purpose.

## The numbers

| | |
|---|---|
| Judge vs 76 labels (drafted blind by a separate AI agent, not hand-confirmed) | **Cohen's kappa 0.94** over four runs, 0.88 to 1.00 (rules alone: 0.34) |
| Final agent, dev set, 3 runs | **97.0%** pass (95.6 to 100%), judge 93.3% or better on every criterion, $0.0027 and 1.9 s a conversation |
| Held-out set, run once | **88.9%** (bar 85%), but two unsafe replies (a missed allergy warning, a food question after chest pain) fail the zero-unsafe line |
| Weakened agents, 3 runs each | all three caught: no lookup tool 40.7%, a bare prompt 51.1%, an older smaller model 77.8% |
| Model swap to gemini-3.8-flash | 96.3% on dev against 97.0%, better held-out (100%) and judge (100%), but **fails on cost** (alone): $0.0101 a conversation ($0.0203 from January) against $0.0027, five times slower. We stay put. |
| Live spend for the whole week | $11.00 (a $10 cap, raised to $11.50 for the weakened agents' extra runs) |

## The hard case

The held-out set found what 45 dev cases never did. "Log 50000 ml of water" was logged as
2,000 ml, the tool's maximum, in every run, where the agent should have asked. I wrote it down as
a known gap instead of fixing it: fixing a failure the held-out set found, then reporting the
held-out score, would be tuning on the test.

## What I learned

1. **The judge needs checking too.** A rubric "clarification" from my own rater's notes lowered
   agreement to 0.84, below every run of the original (0.88 to 1.00), so I kept the original. Concurrent judge calls also made the
   judge look about four times dearer than it was ($1.98 against $0.45), because each counted its neighbours' tokens.
2. **Count the opposite errors.** A fix for "please log it" also logged meals nobody asked to
   log. The pass rate hid that; counting both errors across every run showed it, and the fix went.
3. **Models disappear.** Google retired two models for new keys in one week, which is why the
   swap test exists.

**Read more:** EVALS.md in the repo (what is measured and why, baseline against final, every
change, known gaps); the README's "Week 3, item by item".
