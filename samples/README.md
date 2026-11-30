# Sample deals (all fictional)

Every company, person, figure and contract here is invented. The documents are written to look like
real pre-sales and delivery material, with gaps between what was promised and what the platform can do.

| Deal | Promise side | Delivery side | Planted gaps |
|---|---|---|---|
| `northwind/` | SOW v3 + sales call notes (Oct 2026) | Internal handoff draft | Real-time ERP sync, native mobile app, 99.99% SLA, unlimited users, 2-week go-live |
| `fabrikam/` | SOW v1 + call notes | none | iOS/Android driver app, "every second" map updates (no cue word), 2-second latency |
| `harbor_health/` | SOW v2 + call notes (Sep 2026) | Week 4 status: **Red** | Offline tablet app, UK-only hosting, 10 years of migration, 99.95% SLA, unlimited SMS, 24/7 phone, 6-week go-live |
| `lumen_credit_union/` | SOW v1 + call notes (Oct 2026) | Risk log: **Amber going Red** | Native apps, real-time core banking sync, Canada hosting, 24/7 phone, 99.99%, unlimited API, 30-day go-live |
| `green_grid_energy/` | Signed SOW + call notes (Jun 2026) | Week 10 status: **Green** | Control deal. Only one real issue: SOW says "nightly" and "every 15 minutes" for the same sync |

Each deal's `eval/labels_<deal>.json` holds the expected status for its key commitments, written
before the tool was run.

## What each document type is for

- **`sow_*.md`**: what the customer signed or is about to sign. Scope, service levels, commercials.
  Read by the tool as the main source of commitments.
- **`sales_call_notes_*.md`**: what was said in the room. Often contains promises that never reach the SOW.
  Read by the tool as commitments, flagged "verbal only".
- **`delivery_*.md`**: internal notes from the delivery team. The tool deliberately skips these as
  vendor commitments and records their names as internal context. They show what delivery
  actually found, which is the "delivery" side of the gap.
- **`../docs/platform_architecture.md`**: the human-readable version of what the platform can do.
  It mirrors `config/reality_base.json`, which is what the tool actually checks against.

## Using these for a demo

1. Run one deal: `python3 -m gapfinder samples/harbor_health --out output/harbor_health`
2. Score it: `python3 -m gapfinder.evaluate samples/harbor_health eval/labels_harbor_health.json`
3. Read the `delivery_*.md` file next to the report. Its findings should match the tool's red items.
   That match is the story: the promise was in the SOW, and delivery knew it was not buildable.

## Caution

The Green Grid deal is a control. It should come back mostly covered. The tool flagging most of it
is a false positive, and that counts against accuracy too.
