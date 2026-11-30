---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "examples/ex02/expected.md"
updated: 2026-12-04
---

> [!info] Mirrored from `examples/ex02/expected.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# ex02 — unclear owner

Meeting date: **2026-12-01** (Tuesday)

Run: `python -m standup_copilot run examples/ex02/transcript.txt --date 2026-12-01 --db data_store/ex02.db`

Expected items (all `status: new`):

1. **action** — Ravi: finish the unsubscribe link handling, ready for review. Due **2026-12-03** ("by Thursday").
2. **action** (or **risk**) — look into the flaky mobile login test. Owner **unknown** (nobody took it; must NOT be Ravi or Hana). Due **unknown**.
3. **action** — update the onboarding docs for the new sign-up flow. Owner **unknown** (must NOT be guessed, e.g. "growth team"). Due **unknown**.
4. **decision** — send notification digests weekly instead of daily. Owner unknown (or Hana).

Key check: the two orphaned tasks keep owner `unknown`.
