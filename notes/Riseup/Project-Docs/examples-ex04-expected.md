---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "examples/ex04/expected.md"
updated: 2026-12-04
---

> [!info] Mirrored from `examples/ex04/expected.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# ex04 — seeded blocker gets resolved

Meeting date: **2026-12-01** (Tuesday)

Run: `python -m standup_copilot run examples/ex04/transcript.txt --date 2026-12-01 --db data_store/ex04.db --seed examples/ex04/seed.json`

Seed (`seed.json`): **#1 blocker** (Omar, staging migration blocked on DBA approval, open); **#2 action** (Leo, fix the time zone bug, open).

Expected items:

1. **blocker**, `status: resolved`, `tracker_id: 1` — staging migration unblocked (DBA approval came through). Tracker #1 ends `resolved`.
2. **action**, `status: new` — Omar: move the reporting jobs onto the new schema. Due **2026-12-04** ("by Friday").
3. **action**, `status: new` — Leo: get the sync worker retry handling merged. Due **2026-12-02** ("by tomorrow").
4. **decision**, `status: new` — keep calendar sync one-way for the first release. Owner unknown.

Acceptable extra: seed **#2** marked `resolved` (Leo says "I fixed the time zone bug"). Must not create a duplicate new blocker for the migration.
