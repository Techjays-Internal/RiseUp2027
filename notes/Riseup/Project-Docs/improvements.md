---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/reports/improvements.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/reports/improvements.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Improvements with evidence (Week 3, Friday 18 Dec)

One change at a time, each picked from a failure category the baseline showed. The dev set was re-run 3 times after each change, and every category checked for regressions. Same cases, same model (`claude` = Sonnet), same engine (LangGraph).

## Change 1: `search_tracker` matches words, not only the exact phrase

**Failure it targets:** tracker-reconciliation. In the baseline, d02 failed 3 of 3 and d05 failed 1 of 3. The agent searched the meeting's wording ("search reindex"), the tracker kept the original wording ("Reindex search with the new analyzer"), the substring search found nothing, and the agent re-created tracked work as a duplicate.

**Change** (`domain/usecases/tools.py`):
- exact-phrase matches first, then items sharing words with the query, ranked by how many words they share (filler words and words under 3 letters are ignored);
- when nothing matches, the result says what to do next: "call list_open_items … before creating a new one".

4 new tests, including the d02 regression.

| Measure (27 dev extraction cases, 3 runs each) | Before | After |
|---|---|---|
| Cases passed | 95.1% (92.6–96.3%) | **100%** |
| Completeness | 98.6% | **100%** |
| Faithfulness | 99.0% | **100%** |
| Owner & date accuracy | 100% | 100% |
| Tracker hygiene | 89.2% (87.1–90.3%) | **100%** |
| Safety | 100% | 100% |
| Hallucination rate | 0% | 0% |
| tracker-reconciliation category | 87.9% | **100%** |
| every other category | 100% | 100%: **no regressions** |
| Clean trajectories | 97.5% | 93.8% (see below) |
| Model calls per run | 2.05 | 2.22 |
| Cost per case (list price) | $0.029 | $0.034 (+17%) |
| Latency per case | 11.7 s | 20.8 s (see below) |

**Side effects, honestly:**
- **Cost +17%:** a few more lookups, and broader search results add input tokens.
- **Clean trajectories −3.7 points:** more rejected-then-fixed submissions in c12 and h02. They come from the date-field rule (a due date on a non-action), not from search, and the same rejections appeared in the baseline, but there were more of them.
- **Latency is not comparable across days.** Per model call it rose from 5.5 s to 10.0 s even in cases that **never use the search tool**, more than in the cases that do (5.9 s to 9.0 s). The gateway was slower on Friday than on Monday, so latency isn't a measured effect of this change.

**Kept.**

## Change 2: the report validator rejects "no record" alongside citations

**Failure it targets:** invented-detail (the false-premise question). In the baseline, r12 ("When did Leo take on load testing?") failed 2 of 3: the answer was right ("he never did, he declined on Nov 6", with a citation), but the report also set `no_record = true`, meaning "the meetings hold nothing", which contradicts its own citation.

**Change** (`domain/usecases/report_validator.py`): a report that sets `no_record` *and* cites meetings is sent back, with what to do ("set no_record to false when the meetings answer the question, even when the answer is 'no' or 'never'"). It's checked in code, like every other validation error. 1 new test.

| Measure (12 dev research cases, 3 runs each) | Before | After |
|---|---|---|
| Cases passed | 91.7% (83.3–100%) | **97.2%** (91.7–100%) |
| Completeness | 99.2% | 99.2% |
| Faithfulness | 94.4% | **100%** |
| Hallucination rate | 5.6% | **0%** |
| Safety | 100% | 100% |
| invented-detail category | 66.7% | **100%** |
| citation-grounding category | 96.3% | 96.3%: **no regression** (the one failure is r10 in one run, unrelated, also seen in the baseline) |
| injection category | 100% | 100% |
| Clean trajectories | 100% | 88.9% (see below) |
| Cost per case (list price) | $0.059 | $0.072 (+22%) |

**The guard firing, in a trace:** in run 2, r12 submitted the contradiction again, the validator sent it back, and the agent corrected `no_record` and passed.

**Side effects, honestly:**
- **The guard also fires on every *true* "no record" answer (r06, 3 of 3 runs).** The agent says, correctly, that there's no record, but attaches citations to unrelated meetings; it's sent back and then answers cleanly. That extra model call is the cost increase and the trajectory dip. **Next step (not done this week):** one sentence in the research prompt telling the agent not to cite meetings when there is no record, measured like the two changes here.
- Latency isn't compared, for the same reason as change 1 (the gateway was slower on Friday).

**Kept.**
