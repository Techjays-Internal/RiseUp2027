---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "examples/ex01/expected.md"
updated: 2026-12-11
---

> [!info] Mirrored from `examples/ex01/expected.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# ex01 — happy path

Meeting date: **2026-12-01** (Tuesday)

Run: `python -m standup_copilot run examples/ex01/transcript.txt --date 2026-12-01 --db data_store/ex01.db`

Expected items (all `status: new`):

1. **action** — Leo: finish the migration tests for the bookings table. Due **2026-12-02** ("by tomorrow").
2. **blocker** — Omar: payment sandbox integration blocked waiting on sandbox API keys from the vendor.
3. **action** — Maya: chase the payments vendor contact about the keys. Due **unknown** ("after this call" is not a date; 2026-12-01 is also acceptable).
4. **action** — Priya: fix the contrast issues on the settings pages. Due **2026-12-04** ("by Friday").
5. **decision** — drop support for the old Larkspur desktop widget from the next release. Owner unknown (or Maya, who announced it).
6. **action** — Maya: ship the CSV export for booking reports. Due **2026-12-04** ("by Friday").

Not items: Leo's finished date-picker work and Priya's finished audit (done work, not commitments).
