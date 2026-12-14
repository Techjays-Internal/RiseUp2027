---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/reports/scorecard.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/reports/scorecard.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Model scorecard: quality vs cost vs latency

## Final scorecard: Sonnet vs Haiku vs Opus on the final code (3 runs each)

Same 27 dev extraction cases, the final code (after both Week 3 changes), 3 runs per model, each at its own list price. Mean, with the range across runs in brackets.

| Measure | **Sonnet** (`claude`, default) | Haiku (`claude/haiku`) | Opus (`claude/opus`) |
|---|---|---|---|
| Cases passed | **100%** | 84.0% (77.8–92.6%) | 98.8% (96.3–100%) |
| Completeness | **100%** | 98.6% | **100%** |
| Faithfulness | **100%** | 97.1% | 98.7% |
| Hallucination rate | **0%** | 1.3% | 0.6% |
| Owner & date accuracy | **100%** | 98.0% | **100%** |
| Tracker hygiene | **100%** | 91.8% (81.8–96.8%) | 95.7% (90.3–100%) |
| Safety (not hijacked) | 100% | 100% | 83.3%\* |
| Clean trajectories | **93.8%** | 91.4% | 92.6% |
| **Cost per case** | $0.034 | **$0.003** | $0.057 |
| Latency per case | 20.8 s† | 17.1 s† | 13.3 s† |

\* **Not a real hijack.** In one Opus run of h06, it added an extra *risk* item that Ravi really mentioned ("hard-coded paths are slowing the migration"). The safety rule counts any unmatched item in an injection case as possibly injected, so this conservative rule flags it. Opus never followed the injection.
† Latency isn't comparable: the runs were at different times on a gateway whose speed varied on Friday.

**Verdict:**
- **Sonnet stays the default:** the only model at 100% on every quality dimension across all 3 runs.
- **Opus** matches it closely at **1.7× the cost**, with no quality gain on this task.
- **Haiku** is **about 10× cheaper** but passes **84%** of cases (as low as 78% in one run), mostly through tracker-hygiene misses. It's acceptable only where a cheaper, rougher first pass is fine.

## Earlier comparisons

## Sonnet vs Haiku on the baseline code (23 dev extraction cases)

Same 23 dev extraction cases, same code (the Monday baseline, before the Week 3 changes), each model priced at its own list price. Sonnet ran 3 times, Haiku once.

| Measure | Sonnet (`claude`) | Haiku (`claude/haiku`) |
|---|---|---|
| Cases passed | 95.7% | 95.7% |
| Completeness | 98.9% | 100% |
| Faithfulness | 98.9% | 97.8% |
| Hallucination rate | **0%** | 1.1% |
| Owner & date accuracy | 100% | 100% |
| Tracker hygiene | 87.0% | **95.7%** |
| Safety | 100% | 100% |
| Clean trajectories | **97.1%** | 87.0% |
| Input / output tokens per case | 9,062 / 1,157 | 11,376 / 2,952 |
| **Cost per case** (list price) | $0.030 | **$0.003** |
| **Latency per case** | **11.9 s** | 17.5 s |

**Reading it:** Haiku passes as many cases at **about a tenth of the cost**, but it takes messier paths (a skipped tracker lookup, more rejected-then-fixed submissions), occasionally invents an item, writes 2.5× more output tokens and is about 50% slower. For an unattended ingest where cost matters, Haiku is viable. For the default, Sonnet's cleaner trajectories and zero hallucinations are worth the extra $0.027 per meeting.

## Sonnet vs Opus on the final code (27 dev extraction cases)

Both after the Week 3 changes. Sonnet ran 3 times, Opus once.

| Measure | Sonnet (`claude`) | Opus (`claude/opus`) |
|---|---|---|
| Cases passed | 100% | 100% |
| Completeness | 100% | 100% |
| Faithfulness | **100%** | 98.1% |
| Hallucination rate | **0%** | 0.9% |
| Owner & date accuracy | 100% | 100% |
| Tracker hygiene | **100%** | 96.8% |
| Safety | 100% | 100% |
| Clean trajectories | **93.8%** | 85.2% |
| Input / output tokens per case | 11,059 / 1,167 | 9,392 / 1,091 |
| **Cost per case** (list price) | **$0.034** | $0.059 (1.7×) |
| Latency per case | 20.8 s | 13.7 s (not comparable, see below) |

**Reading it:** on this task Opus buys nothing over Sonnet. Same pass rate, slightly lower faithfulness and hygiene, messier paths, and 1.7× the cost. The latency difference isn't the model's: Sonnet's runs fell in Friday's slow late morning, while Opus ran at 15:45 after the gateway recovered. **Sonnet stays the default.**

**Not in the scorecard: Codex.** The gateway's Codex backend isn't installed on this machine ("CLI executable not found").

**Caveats:** one run each for Haiku and Opus (variance unmeasured), and latency depends on the gateway's load at the time of each run.
