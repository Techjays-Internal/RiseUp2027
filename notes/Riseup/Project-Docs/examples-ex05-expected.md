---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "examples/ex05/expected.md"
updated: 2026-12-04
---

> [!info] Mirrored from `examples/ex05/expected.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# ex05 — duplicate of a seeded action → update, plus a risk

Meeting date: **2026-12-01** (Tuesday)

Run: `python -m standup_copilot run examples/ex05/transcript.txt --date 2026-12-01 --db data_store/ex05.db --seed examples/ex05/seed.json`

Seed (`seed.json`): **#1 action** (Maya, write the Larkspur 2.3 release notes, due 2026-12-04, open).

Expected items:

1. **action**, `status: update`, `tracker_id: 1` — Maya: 2.3 release notes, due moved to **2026-12-03** ("Thursday"). Tracker #1 ends with due 2026-12-03 and still one row for the release notes (no duplicate insert).
2. **risk**, `status: new` — vendor image API change could break the photo import for new listings if it ships before 2.3. Owner Ravi or unknown.
3. **action**, `status: new` — Ravi: ask the vendor for the exact rollout date. Due **2026-12-01** ("today"; `unknown` also acceptable).
4. **action**, `status: new` — Priya: 2.3 regression pass with QA starting tomorrow. Due **unknown** or **2026-12-02** (a start date, not a deadline).
5. **action**, `status: new` (optional) — Hana: onboarding checklist UI in review later this week. Due **unknown** or **2026-12-04**.

Key check: the release notes are an `update` to #1, never a new item.
