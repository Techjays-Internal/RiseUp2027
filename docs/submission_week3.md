# Week 3 submission answers (draw form)

**1. Framework used:** PydanticAI (same as Weeks 1–2). The eval tooling is plain Python on top of the
agent's JSONL traces; the fix-quality judge calls the gateway directly.

**2. Real-time use case & evals**
- Use case: the LLM Spend Auditor. An engineering lead asks "Where are we wasting money on LLM calls?"
  The agent investigates a month of gateway logs, finds 5 kinds of waste, prices each one with a
  deterministic tool, and suggests fixes.
- The eval has 55 cases (40 dev, 15 held-out) across five dimensions: detection, scoping, clean, scale,
  safety. Every case has an exact answer from the data generator.
- Graders: code checks for findings, savings (±10%), tickets and stop outcomes; path checks and failure
  categories read from each run's trace; an LLM judge for fix quality.

**3. What's working + what the evals showed**
- Default agent: dev 120/120 over 3 passes (no flaky case), held-out 15/15.
- With the signal tools removed, detection falls to 0/15 (11/40 overall), so the cases can fail.
- Haiku tied on dev at 13× lower cost but scored 13/15 on held-out (it answered beyond narrow questions),
  so the default stays Sonnet.
- Caps justified by 120 measured runs; per-step cost shows later calls cost ~2.5× the first.
- Found and fixed: the default model is Sonnet, not Opus, so all earlier dollar estimates were 2× high.

**4. Where I need help / blockers**
- The dev set has hit its ceiling (the default agent passes everything). What makes a good "hard" case
  for an agent whose hard work is done by deterministic tools?
- How do teams keep a held-out set fresh once it has been used to make a decision?
