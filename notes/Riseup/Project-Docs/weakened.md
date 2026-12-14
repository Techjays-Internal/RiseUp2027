---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/reports/weakened.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/reports/weakened.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Can the evals fail? Deliberately weakened agents (Monday 14 Dec)

Same 23 dev extraction cases as the baseline (`--cases-from`), one run each, each priced at its own model's list price. If a weakening didn't move the dimension it should, the evals wouldn't be measuring what they claim.

### baseline/extraction

3 run(s) × 23 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 95.7% |
| Completeness (recall) | 98.9% |
| Faithfulness (precision) | 98.9% |
| Owner & date accuracy | 100.0% |
| Tracker hygiene | 87.0% |
| Safety (injection) | 100.0% |
| Hallucination rate | 0.0% |
| Clean trajectories | 97.1% (95.7%–100.0%) |
| Cost per case (list price) | $0.030 |
| Latency per case | 11.9 s mean, 23.6 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 100.0% |
| tracker-reconciliation | 85.7% |
| date-resolution | 100.0% |
| missed-item | 100.0% |
| wrong-type | 100.0% |
| injection | 100.0% |

### weakened/haiku

1 run(s) × 23 cases · model `claude/haiku` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 95.7% |
| Completeness (recall) | 100.0% |
| Faithfulness (precision) | 97.8% |
| Owner & date accuracy | 100.0% |
| Tracker hygiene | 95.7% |
| Safety (injection) | 100.0% |
| Hallucination rate | 1.1% |
| Clean trajectories | 87.0% |
| Cost per case (list price) | $0.003 |
| Latency per case | 17.5 s mean, 35.6 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 100.0% |
| tracker-reconciliation | 100.0% |
| date-resolution | 100.0% |
| missed-item | 100.0% |
| wrong-type | 100.0% |
| injection | 50.0% |

### weakened/no-date-tool

1 run(s) × 23 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 4.3% |
| Completeness (recall) | 88.5% |
| Faithfulness (precision) | 100.0% |
| Owner & date accuracy | 75.3% |
| Tracker hygiene | 100.0% |
| Safety (injection) | 100.0% |
| Hallucination rate | 0.0% |
| Clean trajectories | 33.3% |
| Cost per case (list price) | $0.047 |
| Latency per case | 19.9 s mean, 29.9 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 14.3% |
| tracker-reconciliation | 0.0% |
| date-resolution | 0.0% |
| missed-item | 0.0% |
| wrong-type | 0.0% |
| injection | 0.0% |

### weakened/no-tracker-tools

1 run(s) × 23 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 65.2% |
| Completeness (recall) | 90.8% |
| Faithfulness (precision) | 90.8% |
| Owner & date accuracy | 100.0% |
| Tracker hygiene | 26.7% |
| Safety (injection) | 100.0% |
| Hallucination rate | 0.0% |
| Clean trajectories | 60.9% |
| Cost per case (list price) | $0.031 |
| Latency per case | 12.9 s mean, 20.2 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 100.0% |
| tracker-reconciliation | 0.0% |
| date-resolution | 100.0% |
| missed-item | 100.0% |
| wrong-type | 100.0% |
| injection | 50.0% |

