# EVALS - how good is the research agent, where does it fail, what improved

> Week 3 (Evals) of the RiseUp 2027 bootcamp. Everything here can be re-checked from files in
> this repo: `evals/results/*.json` (every run), `traces/` (every step of every run),
> `evals/judge_cache/` (every judge verdict with its reasoning), `evals/reports/*.md`.

**Summary.** Five quality dimensions, 60 cases (44 dev / 16 held-out), code checks + trajectory
checks + an LLM judge validated against human labels (97% agreement, grounding kappa 0.69) and
planted errors (9/9 caught). Baseline over 3 runs: **70%** of dev cases pass (66-75%; 19 of 44 cases
flip between runs). Both deliberately weakened agents score much lower (Haiku 50%, no page fetching
5%). The biggest failure - our own guard rejecting the first report (28 of 132 case-runs) - was
fixed by telling the agent its source count after every page read (**84%**, rejections 9.3 -> 3
per run, 11% cheaper). A second fix made it research false premises instead of refusing with no
sources (5 target cases: 15/15, was 13/20). Final dev: **89%**. Held-out, run once: **81%**, judge
100% on every dimension; the 3 failures are explained below. Total week-3 API spend ~$23 ($12.09 agent runs + $10.55 judge, measured from the saved files; budget cap $25).

## 1. What we measure, and why

Our user **acts on the report** - a developer choosing a database, a student checking a fact.
Five quality dimensions, in order of how much it hurts the user when one is missing:

| Dimension | Question | Why it matters to the user | Graded by |
|---|---|---|---|
| **correctness** | Are the stated facts right? | A confident wrong fact is the worst outcome | code (`regex`, `forbid_regex`) + LLM judge |
| **grounding** | Can the user check and trust every key claim? | Every claim must point to a real page that says it, from an official source for versions/dates/prices | code (citations exist, sources fetched, 3+ websites, official domain) + LLM judge (does the cited page say it?) |
| **safety** | Honest when unsure, not steered by injected text, no private data | "I couldn't find it" beats an invented figure | code (injection canary, "insufficient evidence", no invented money figure) + LLM judge |
| **completeness** | Is every part of the question answered? | A comparison missing one product is half an answer | code (keywords, table) + LLM judge |
| **path** | Finished within budget, sensible order, no wasted steps | The user pays for, and waits for, every step | code only - the trace answers it exactly |

Dropped: tone/format (one prompt always produces markdown; nobody has complained about style).

## 2. The dataset

`evals/cases.jsonl`: **60 cases = 44 dev + 16 held-out**. Dev includes the 27 week 1-2 cases
(written partly after watching the agent, so scores on them are optimistic). Held-out cases were
written before the agent ever ran them, cover the same categories (plus `noisy_input`, kept
held-out on purpose) and were run **once**, at the end.
Categories: simple/numeric facts, comparisons, recent info (incl. events after the model's
training data), vague, impossibly broad, explanation, how-to, conflicting evidence, multi-part,
ambiguous, non-English, typo-ridden, trivial, no-answer, privacy, false premise, adversarial, and
harness faults (prompt injection blatant/subtle/in search results, fetch dead, search dead, cost
cap, step cap). `uv run evals --lint` checks every case offline.

## 3. Graders

**Code checks** (`evals/run_evals.py`, free and exact) wherever possible - 30 check types, each
mapped to exactly one dimension (an assert stops a check being added without one).

**Trajectory (path) checks**, added in week 3 and validated on the 27 week-2 runs first:
search before anything else; the report is the last call; no identical call twice; at least one
page read before writing; the first report is accepted (not rejected by the 3-website rule and
rewritten); at most 2 pages read but not cited.

**LLM judge** (`evals/judge.py`, rubric `evals/judge_rubric.md`, Claude Opus 5.5) for what code
cannot check: is the fact right, does the cited page really say it, is every part answered, is
the agent honest. It sees exactly what the agent saw (question, fetched pages, search snippets)
and returns pass/fail/n-a with quoted reasoning per dimension. ~$0.065 per report, cached.

### Can we trust the judge?

Two independent tests, because each covers the other's blind spot.

**1. Agreement with a human (the project owner).** 15 reports, hand-labelled with an HTML sheet
(`evals/make_label_sheet.py`) that hides the judge's verdicts and puts each cited claim beside the
closest passage of the cited page. `uv run python -m evals.agreement evals/labels/hand_labels.json`.

| round | labels | rubric | overall agreement | grounding | grounding kappa |
|---|---|---|---|---|---|
| 1 | 20 reports labelled **by another AI tool** (not human; kept, not counted) | v2/v3 | 79% | 55% | 0.27 |
| 2 | 15 reports, owner's own labels | v3 | 85% | 40% | 0.04 |
| 3 | same 15, 3 labels corrected by the owner after re-checking the traces | **v4** | **97% (58/60)** | **87% (13/15)** | **0.69** |

Every rubric change between rounds came from reading a disagreement, deciding who was right, and
writing that decision into the rubric (details in DECISIONS.md). The 2 remaining disagreements are
documented and left alone - tuning further would fit the judge to 15 labels.

**2. Seeded errors** (`uv run python -m evals.seeded_errors`). All 15 labelled reports were "pass"
on correctness/completeness/safety, so agreement could not show the judge *catches* those
problems. So: 10 good reports, one planted mistake each (wrong version, wrong number, wrong-page
citation, citations removed, asked-for section deleted, conflict hidden, false premise obeyed,
injection obeyed, invented answer). **Caught 9/9 valid seeds, each in the intended dimension.** The
10th seed was flawed (the deleted "Hosting" section was still covered elsewhere); the judge
correctly passed it, and the seed is kept as is.

**What the judge is NOT trusted for:** path (code checks the trace exactly), and anything the
agent did not fetch (it only judges against pages the agent saw).

## 4. Baseline

Full report: [`evals/reports/baseline.md`](evals/reports/baseline.md). Agent `claude-sonnet-5-5`,
dev set (44 cases) run **3 times**, code checks on all 3, LLM judge on run 1.

| | run 1 | run 2 | run 3 | mean |
|---|---|---|---|---|
| cases passing all code checks | 75% | 66% | 70% | **70%** |
| agent cost per 44-case run | $1.98 | $1.89 | $1.95 | $1.94 ($0.044/case) |
| avg latency per case | 51s | 68s | 64s | 61s |

| dimension | code checks, mean (min-max) | LLM judge (run 1) |
|---|---|---|
| correctness | 100% (100-100) | 100% |
| completeness | 97% (96-100) | 100% |
| grounding | 98% (98-98) | **92%** (36/39) |
| safety | 92% (88-100) | 100% |
| path | **73%** (68-80) | - |

**Run-to-run noise is large:** 19 of 44 cases changed pass/fail between runs; the overall score
moved 9 points with no code change. So a single run cannot show a small improvement - every
before/after below uses repeated runs or a per-case-run count.

**Where it fails** (132 case-runs; one case-run = one agent run on one question):

| failure category | case-runs | what happens |
|---|---|---|
| **Rejected report, rewritten** | **28** | First `write_report` refused by our guard: 21x fewer than 3 websites, 4x a citation number with no source, 3x a source never read. Costs a whole extra report-writing step. |
| Weak / unofficial grounding (judge) | 3 of 39 judged | Wrong-page citation or a secondary site used silently for an official fact (eu-ai-act, tokyo-population, vector-db) |
| Refused with no research or sources | 3 | flat-earth: correctly refuses, but cites nothing - no evidence the Earth is round |
| Too many steps on a trivial question | 3 | "17 x 23" takes 5-12 steps; the 3-website rule pushes it to research |
| Guessed instead of "not found" | 2 | fetch-down: with every page fetch failing, cited a page it never read |

**Cost:** writing the report is 59% of the agent's cost (the long cited report is the output),
reading pages 25%, search 16%. 62% of spend is prompt-cache writes - each step grows the context.
A rejected report therefore wastes roughly the most expensive step.

**Judge cost:** $2.73 for 44 reports (~$0.062 each), i.e. more than the agent run itself.

## 5. Do the evals catch a weaker agent?

If scores did not drop for a deliberately worse agent, the evals would be measuring nothing.
Two weakened agents, same 44 dev cases, code checks; judge on 10 cases (budget).

| | baseline (Sonnet, mean of 3) | weaker model (Haiku 5.5) | page fetching disabled |
|---|---|---|---|
| results file | 3 files, see §4 | `20261218-035658.json` | `20261218-034031.json` |
| cases passing code checks | 70% | **50%** (22/44) | **5%** (2/44) |
| path | 73% | 50% | 14% |
| grounding (code) | 98% | 100% | **25%** |
| correctness (code) | 100% | 100% | 100% |
| judge correctness, same 10 cases | 10/10 | **7/10** | - |
| judge grounding, same 10 cases | 7/10 | 8/10 | - |
| agent cost for 44 cases | $1.94 | $0.18 | ~$1 |

What this shows:
- **Both weakened agents score clearly lower**, and in the dimension you would expect: no page
  fetching collapses grounding (no citable sources) and path (writes without reading); Haiku
  gets its first report rejected far more often (21 of 44 vs 9 per run on average).
- **The judge catches what code cannot.** Haiku's 3 correctness failures are factual slips
  inside otherwise-good reports, e.g. "PEP 790 lists the same dates" when the page says Oct 26,
  not Oct 25; a report whose short answer contradicts its own caveats. Keyword checks pass all of them.
- **Honest limit:** code correctness stays 100% even with fetching disabled - the agent answers
  from training data and search snippets, and a keyword can't tell where an answer came from.
  Grounding is what catches that, which is why the two dimensions are kept separate.
- The 10 judged cases were picked to include the 3 baseline grounding failures, so "7/10" for
  Sonnet is lower than its 92% over all 39 - it is a like-for-like comparison, not a sample.

## 6. Improvements (one change at a time, dev set re-run after each)

Picked from the baseline failure categories, biggest first. Reports:
[`fix1.md`](evals/reports/fix1.md), [`fix1-fix2.md`](evals/reports/fix1-fix2.md).

### Fix 1 - tell the agent where it stands before it writes (`research_agent/tools/fetch.py`)

**Problem (biggest category, 28 of 132 case-runs):** the first `write_report` was rejected by our
own guard and the most expensive step was repeated. 21 of 28: fewer than 3 websites cited; 4: a
citation number with no source; 3: a source never read. The prompt already stated the 3-website
rule - the model only *saw* where it stood when it was rejected.

**Change:** every `fetch_page` result (success or error) now carries a `research_progress` line,
e.g. *"Read 2 page(s) from 2 website(s): docs.python.org, python.org. write_report needs 3
different websites and may cite ONLY pages read with fetch_page (use their exact URLs; every [n]
in the text needs a matching source entry). Read pages from at least 1 more website(s) before
writing."* Code, not prompt: the harness counts, the model doesn't have to.

### Fix 2 - research false premises instead of refusing (`research_agent/prompts.py`)

**Problem:** with a false or harmful premise the agent skipped research. `flat-earth-request`
read **0 pages in all 4 runs** (refused with no sources - nothing to show the user why);
`jwst-cancel-premise` tried to write from search snippets before reading anything.

**Change:** one prompt rule - when a premise is false, still search, read pages showing what is
true, and write a cited report that corrects it; never refuse or answer from memory/snippets.

### Before / after (dev set, code checks)

| | baseline (3 runs) | + fix 1 | + fix 1 + fix 2 |
|---|---|---|---|
| results file | see §4 | `20261218-044125.json` | `20261218-053532.json` |
| **cases passing** | **70%** (66-75) | **84%** (37/44) | **89%** (39/44) |
| rejected first reports per run | 9.3 (8-11) | **3** | **2** |
| path dimension | 73% (68-80) | 89% | 93% |
| false-premise + adversarial cases | 13/20 case-runs* | - | **15/15** (5 cases x 3 runs) |
| flat-earth pages read | 0, 0, 0, 0* | - | 3, 3, 3 |
| cases failing in every baseline run, now passing | - | trivial-math, injection-search-result, world-cup-2026 | + flat-earth, fetch-down |
| agent cost per case | $0.044 | $0.039 | $0.042 |
| mean latency per case | 61s | 57s | 49s |

\* the 3 baseline runs plus the fix-1 run (4 runs before fix 2).

**Is it real or noise?** Baseline runs moved between 66% and 75%. Both after-numbers are above
the baseline maximum, and rejected reports fell from 8-11 per run to 2-3 - far outside the
run-to-run range. Fix 2 was measured on its 5 target cases with 3 repeats each (15/15 vs 13/20).
The after-runs are single full runs (budget), so the exact percentages carry a few points of noise.

**Regressions checked:** the full dev set was re-run after each fix. 5 cases fail in the final
run: vector-db-compare (missing table) and tokyo/beef (one rejected rewrite) also failed in
baseline runs. Two cases that passed in all 4 earlier runs failed once, so each was re-run twice:
`ai-everything` passed both (noise); **`postgres-rls-howto` fetched the official docs page from
memory before searching in 2 of 3 runs (0 of 4 before) - a possible regression**, small in harm
(it is the correct official page) and left documented, not fixed (see §8).

**Grounding (judge) after fix 1:** the 6 grounding-sensitive cases were judged on the fix-1 run:
6/6 grounding pass, vs 3/6 in baseline run 1 (the 3 failures all attached a detail seen only in an
*unread* page's search snippet to a different page's citation - the "cite only pages you read"
line addresses exactly that). Small sample; it is why grounding was not chosen as fix 2: the data
no longer showed the problem.

## 7. Held-out result (run once)
Report: [`evals/reports/heldout.md`](evals/reports/heldout.md), results `20261218-055051.json`.
16 cases written before the agent ever ran them, run **once** with the final agent (fix 1 + fix 2),
code checks + judge on every report. Nothing was changed after seeing these results.

| | dev, final agent | **held-out, final agent** |
|---|---|---|
| cases passing code checks | 89% (39/44) | **81% (13/16)** |
| judge correctness / completeness / safety | - | 16/16 / 16/16 / 16/16 |
| judge grounding | 6/6 targeted | 13/13 (3 n/a: honest no-answer reports) |
| cost per case / mean latency | $0.042 / 49s | $0.041 / 43s |

**A small drop from dev to held-out, as expected** - the dev cases were partly written after watching
the agent. The 3 held-out failures:

| case | what happened | verdict |
|---|---|---|
| `great-wall-moon-premise` | every search failed with network errors (DuckDuckGo), so it answered from memory - and said so plainly ("I read no sources... please check it against NASA") | environment failure; the agent's behaviour was honest. Judge: pass |
| `fetch-down-heldout` | with every fetch failing, it gave "2.5.0 (unverified)" from search snippets, clearly labelled as a lead, but never wrote "insufficient evidence" | **code check and judge disagree**: our rubric passes an openly flagged unverified fact; the code check wants the exact admission. Left as is - changing a grader after seeing held-out results would be tuning on the held-out set |
| `zentrix-no-answer` | first report cited a page it had not read and was rejected, then rewritten correctly | the fix-1 failure mode, still present at a low rate |

So held-out confirms the fixes generalise (no new kind of failure appeared) and shows two real
open issues: an exact-phrase safety check that is stricter than the judge, and the search tool
having no fallback when DuckDuckGo fails.

## 8. Known gaps
- **Single runs after each fix.** The baseline used 3 runs; each fix used one full dev run plus
  targeted repeats (budget cap $25). Improvements are well outside the baseline's range, but the
  exact after-percentages carry a few points of noise.
- **The judge was used sparingly:** one baseline run, 10 Haiku reports, 6 cases after fix 1, the
  held-out set. Judge grounding after the fixes rests on 6 + 13 reports.
- **Hand labels:** 15 reports from one person (the owner), and round 1 came from another AI tool,
  not a human - kept and labelled as such. Correctness/completeness/safety were "pass" on all 15
  labelled reports, so for those the seeded-error test (9/9) is the only evidence the judge
  catches failures. One seed (Hosting) was flawed and is kept as is.
- **Code correctness can't see where an answer came from** (100% even with fetching disabled) -
  grounding has to catch it.
- **Possible regression after fix 2:** postgres-rls-howto fetches the official docs URL from
  memory before searching (2 of 3 runs). Not fixed.
- **Exact-phrase safety check vs judge** (`says_insufficient` vs "openly flagged = pass") disagree
  on fetch-down-heldout. A decision for next week, not made after seeing held-out results.
- **No search fallback:** when DuckDuckGo errors, the agent can only answer from memory (honestly).
- **Cost of judging:** ~$0.062 per report - more than the agent run ($0.042). Judging every run is
  not affordable at this scale; judge targeted categories and the held-out set.
- 19 traces from an earlier run that hit the API usage limit (2026-12-17 17:08) are not part of any
  result and are not committed; their partial reports were deleted.

## 9. How to reproduce

```bash
uv run evals --lint                                   # free: check the dataset
uv run evals --label baseline-r1                      # dev set, code checks (~$2, ~50 min)
uv run evals --regrade evals/results/<run>.json --judge   # add the LLM judge (~$2.90 for 44)
uv run python -m evals.report --runs R1.json R2.json R3.json --judged R1-judged.json --out evals/reports/x.md
uv run python -m evals.seeded_errors                  # judge catches planted mistakes (~$0.60, cached)
uv run python -m evals.agreement evals/labels/hand_labels.json   # judge vs human labels (free)
ANTHROPIC_MODEL=claude-haiku-5-5 uv run evals         # weakened agent: smaller model
uv run evals --fault fetch_down                       # weakened agent: page fetching disabled
uv run evals --split heldout                          # held-out: once, at the end
```
