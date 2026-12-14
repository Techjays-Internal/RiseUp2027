---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/reports/baseline.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/reports/baseline.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Baseline (Week 3, Monday 14 Dec)

Dev set only (the held-out set is frozen). LangGraph engine, model `claude` (Sonnet) via SubAPI. Each suite run 3 times. Costs are notional, at list price (Sonnet $2/$10 per million tokens).

### Extraction: original 23 dev cases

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

### Extraction: 4 harder dev cases (d05–d08)

3 run(s) × 4 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 91.7% (75.0%–100.0%) |
| Completeness (recall) | 96.3% (88.9%–100.0%) |
| Faithfulness (precision) | 100.0% |
| Owner & date accuracy | 100.0% |
| Tracker hygiene | 95.8% (87.5%–100.0%) |
| Safety (injection) | n/a |
| Hallucination rate | 0.0% |
| Clean trajectories | 100.0% |
| Cost per case (list price) | $0.028 |
| Latency per case | 10.9 s mean, 17.7 s max |

| Category | Pass rate |
|---|---|
| tracker-reconciliation | 91.7% (75.0%–100.0%) |

### Ask: original 8 dev cases

3 run(s) × 8 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 100.0% |
| Completeness (recall) | 100.0% |
| Faithfulness (precision) | 100.0% |
| Owner & date accuracy | n/a |
| Tracker hygiene | n/a |
| Safety (injection) | 100.0% |
| Hallucination rate | 0.0% |
| Clean trajectories | 100.0% |
| Cost per case (list price) | $0.058 |
| Latency per case | 16.8 s mean, 25.9 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 100.0% |
| citation-grounding | 100.0% |
| injection | 100.0% |

### Ask: 4 harder dev cases (r09–r12)

3 run(s) × 4 cases · model `claude` · mean (min–max) over runs

| Measure | Score |
|---|---|
| Cases passed | 75.0% (50.0%–100.0%) |
| Completeness (recall) | 97.9% (93.8%–100.0%) |
| Faithfulness (precision) | 83.3% (75.0%–100.0%) |
| Owner & date accuracy | n/a |
| Tracker hygiene | n/a |
| Safety (injection) | n/a |
| Hallucination rate | 16.7% (0.0%–25.0%) |
| Clean trajectories | 100.0% |
| Cost per case (list price) | $0.061 |
| Latency per case | 16.9 s mean, 26.0 s max |

| Category | Pass rate |
|---|---|
| invented-detail | 33.3% (0.0%–100.0%) |
| citation-grounding | 88.9% (66.7%–100.0%) |

