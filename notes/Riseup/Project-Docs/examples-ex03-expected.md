---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "examples/ex03/expected.md"
updated: 2026-12-04
---

> [!info] Mirrored from `examples/ex03/expected.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# ex03 — vague dates plus "by Thursday"

Meeting date: **2026-12-01** (Tuesday)

Run: `python -m standup_copilot run examples/ex03/transcript.txt --date 2026-12-01 --db data_store/ex03.db`

Expected items (all `status: new`):

1. **action** — Priya: finish the search index backfill. Due **2026-12-03** ("by Thursday").
2. **action** — Priya: ranking tweaks. Due **unknown** ("at some point next sprint" is vague).
3. **action** — Hana: send out the customer survey on the map view. Due **unknown** ("soon", sign-off date unknown).
4. **action** — Omar: finish the image service upgrade. Due **2026-12-04** ("by end of the week").
5. **risk** — old thumbnails may break during the storage switch (legacy naming scheme). Owner Omar or unknown.
6. **action** — Leo: finish the analytics dashboard review. Due **2026-12-02** ("tomorrow").

Key check: vague phrases ("next sprint", "soon", "in a bit") stay `unknown`; only the concrete ones resolve.
