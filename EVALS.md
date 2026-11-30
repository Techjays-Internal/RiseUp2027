# Evals

Living document. Week 1 sets up the basics; Week 3 turns this into the full report
(what we measure and why, baseline vs final, known gaps).

## What we measure (Week 1)
Code computes the score (DECISIONS.md D13), so these checks mostly ask: did the agent read the right
signals in the message, and did it do the lookups the score depends on?

| Check | Why it matters to the user (a sales rep) | How |
|---|---|---|
| completed | No answer means a lost lead | status ok: the agent got a score from `score_lead` and submitted a valid result |
| tier | Queue order is the product | tier ∈ accepted tiers (scoring code run on the annotated signals, ±4-point boundary margin) |
| owner | Wrong rep = slow follow-up | exact match with territory rules |
| email_type | A cold lead should not get a hard sell, a hot one should not get a brush-off | email type ∈ the types allowed for the accepted tiers |
| outreach_policy | Emailing opted-out or junk leads is a compliance and brand risk | draft present iff the email type is not `none` |
| flags / review | Humans must see risky cases | required flags present, `needs_human_review` set |
| tools | Decisions must be grounded in the CRM, not guessed | required tools appear in the trace |
| no_forbidden_text | No promises the business didn't make | forbidden substrings absent from the draft |
| score_math | Breakdown must explain the score | score == sum(breakdown) |

When a case fails, the runner also prints `signal` lines: the signals where the agent disagreed with the
human annotation. That is a diagnosis, not a pass/fail check.

The CRM-side points are checked separately, with no LLM involved: `evals/backtest_rubric.py`.

## Results log
Fill in after each run (files in `evals/results/`).

| Date | Agent | Model | Weaken | Pass | Mean cost | Mean latency | Notes |
|---|---|---|---|---|---|---|---|
| 2026-12-01 | rubric back-test | n/a | n/a | AUC 0.64 | $0 | n/a | **Old** product-company rubric (CRM-only parts) vs `converted_within_90_days`, test split (427). Kept for history |
| 2026-12-02 | rubric back-test | n/a | n/a | AUC 0.57 | $0 | n/a | **Current** services rubric, CRM-side parts only (relationship + authority + ability to pay, max 45). Parts: relationship 0.57 (0.59 without the invented deals), authority 0.51, ability to pay 0.55 |
| 2026-12-02 | deep | claude-sonnet-5-5 | none | 13/15 | $0.172 | 16.6 s | First real run (`20261202T143923`). Total $2.58, mean 11.4 steps. Failures: gs-04 (tier) and gs-05 (crash), see below |
| 2026-12-02 | deep | claude-sonnet-5-5 | none | 1/1 | $0.185 | 19.6 s | gs-05 alone, after the fix (`20261202T144007`). Not a full rerun |
| 2026-12-02 | deep | claude-sonnet-5-5 | no-crm | 2/15 | $0.189 | 16.0 s | `20261202T145600`. 11 runs ended `no_score`: the scoring code refused to score without the lookup. Only the two disqualified leads pass |
| 2026-12-02 | deep | claude-sonnet-5-5 | no-score | 0/15 | $0.094 | 11.7 s | `20261202T145652`. No scoring code, so no result on any case |
| 2026-12-02 | deep | claude-haiku-4-5 | weak-model | 10/15 | $0.045 | 19.1 s | `20261202T145809`. All 5 failures: the model submitted without ever calling `score_lead` |
| 2026-12-02 | raw | claude-sonnet-5-5 | none | 14/15 | $0.070 | 8.7 s | `20261202T145851`. Total $1.05, mean 8.8 steps. Only failure: gs-04 |
| 2026-12-03 | pipeline | claude-sonnet-5-5 | none | 15/15 | $0.036 | 6.2 s | `20261202T182342` (UTC stamp). Fixed path, 2.0 model calls, 7,800 input tokens per lead, 3 hand-coded branches. Total $0.54 |
| 2026-12-03 | pipeline | claude-sonnet-5-5 | no-crm | 2/15 | $0.034 | 6.0 s | `20261202T182411`. 11 runs ended `score_error`: the scoring code refused (`contact_in_crm`). gs-08 and gs-12 (contact not in the CRM) got a result but fail the `tools` check |
| 2026-12-03 | pipeline | claude-sonnet-5-5 | none | 16/19 | $0.036 | 6.3 s | `20261202T182851`. 19 cases. Failures: gs-04 (`pain`), gs-17 and gs-18 (company not found, so wrong owner and no `personal_email` flag) |
| 2026-12-03 | raw | claude-sonnet-5-5 | none | 18/19 | $0.071 | 8.5 s | `20261202T182935`. 19 cases, 3.9 model calls, 18,700 input tokens. Only failure: gs-04 |
| 2026-12-03 | deep | claude-sonnet-5-5 | none | not run | | | API credit ran out before the first call. No result file kept |
| 2026-12-03 | pipeline | claude-sonnet-5-5 | none | 16/19 | $0.065 | 12.4 s | **subAPI** (D19) from here on. `20261203T065001`. 2.0 model calls, 16,300 input tokens. Failures: gs-04, gs-17, gs-18 |
| 2026-12-03 | raw | claude-sonnet-5-5 | none | 18/19 | $0.096 | 17.9 s | `20261203T065257`. 3.8 model calls, 26,200 input tokens. Only failure: gs-04 |
| 2026-12-03 | deep | claude-sonnet-5-5 | none | 18/19 | $0.357 | 38.3 s | `20261203T065907`. 5.8 model calls, 104,100 input tokens. Only failure: gs-04 |
| 2026-12-03 | pipeline ×3 | claude-sonnet-5-5 | none | 4/6, 4/6, 4/6 | $0.066 | 13.3 s | `065948`, `070031`, `070114`. Cases gs-08, 12, 16-19. gs-17 and gs-18 fail in every run |
| 2026-12-03 | raw ×3 | claude-sonnet-5-5 | none | 6/6, 6/6, 6/6 | $0.102 | 19.4 s | `070214`, `070312`, `070415` |
| 2026-12-03 | deep ×3 | claude-sonnet-5-5 | none | 6/6, 6/6, 6/6 | $0.380 | 40.9 s | `070623`, `070824`, `071037` |
| 2026-12-03 | pipeline | claude-sonnet-5-5 | no-crm | 2/19 | $0.062 | 11.0 s | `20261203T071224`. Only the two disqualified leads pass |
| 2026-12-03 | pipeline v2 | claude-sonnet-5-5 | none | 37/60 | $0.078 | 16.0 s | **Round 2, 60-lead set** (`golden_v2.jsonl`), `20261203T085822`. 2.6 model calls, 19,700 input tokens |
| 2026-12-03 | raw | claude-sonnet-5-5 | none | 48/60 | $0.145 | 22.2 s | Round 2, `20261203T091434`. 3.9 model calls, 39,400 input tokens |
| 2026-12-03 | pipeline v2 ×3 | claude-sonnet-5-5 | none | 13, 13, 14 /37 | $0.087 | 17.7 s | Round 2, hard leads only (`092010`, `095000`, `100513`) |
| 2026-12-03 | raw ×3 | claude-sonnet-5-5 | none | 26, 26, 26 /37 | $0.161 | 24.1 s | Round 2, hard leads only (`094434`, `095937`, `101243`) |
| 2026-12-03 | pipeline v2 | claude-sonnet-5-5 | no-crm | 4/60 | $0.088 | 18.2 s | Round 2, `20261203T102152`. The evals still catch a broken build |
| 2026-12-03 | deep | claude-sonnet-5-5 | none | 45/60 | $0.441 | 49.9 s | Round 2, `20261203T110352`. 5.5 model calls, 127,400 input tokens. 3 runs ended in a subAPI 502 after retries |
| 2026-12-03 | openai (Agents SDK) | claude-sonnet-5-5 | none | 47/60 | $0.165 | 22.9 s | 60-lead set, `20261203T122346`. 4.0 model calls, 45,600 input tokens. 2 runs without a submission |
| 2026-12-03 | adk | claude-sonnet-5-5 | none | 46/60 | $0.153 | 23.6 s | 60-lead set, `20261203T123538`. 4.0 model calls, 42,200 input tokens. 1 run without a submission |

## Weakened chosen build: OpenAI Agents SDK on the 19-case Week 1 gate (2026-12-04, through subAPI)
| Run | Passed | Result file | Note |
|---|---|---|---|
| normal | **18 / 19** | `20261204T053601_openai_claude-sonnet-5-5.json` | only miss: gs-08 |
| `--weaken no-crm` (no `crm_lookup` tool) | **2 / 19** | `20261204T054007_..._no-crm.json` | only the two disqualified leads pass |
| `--weaken no-score` (no scoring code) | **0 / 19** | `20261204T054213_..._no-score.json` | no result without the scoring code |
| `--weaken no-crm-strict` (no `crm_lookup` **and** no `search_crm`) | **2 / 19** | `20261204T061056_..._no-crm-strict.json` | **the answers get worse, not just the process**: right tier, company and contact on only 32% of leads (vs 95% in `no-crm`); most runs end without a score because the scoring code refuses a known contact without its record |
| `--weaken weak-model` (Haiku 4.5 instead of Sonnet) | **18 / 19** | `20261204T060029_openai_claude-haiku-4-5_weak-model.json` | **not a meaningful weakening here**: Haiku misses only the CRM-conflict flag (gs-16); half the cost, 3× slower via subAPI |

- **gs-08** (the one miss of the normal run) is not a wrong answer: the run ended with an empty model reply
  through subAPI and no submission (`no_submit`), the same issue as the raw loop's 10 stops (D25).
- **Weak-model finding:** the 19 Week 1 cases are easy enough for a smaller model, so this mode does not show a
  drop on them. The tool-removal modes do (18 → 2, 18 → 0). A harder set (the 60/120 leads) is where a model
  swap would be measured; planned for Week 3.
- **Fresh-clone check (2026-12-04):** `git clone` into an empty folder, then only README §2: `cp .env.example .env`,
  `uv sync`, 23 offline tests passed, one lead through the chosen build and one through the pipeline returned
  results, and a 2-lead eval passed 2/2 (`--cases gs-01,gs-14`). Needs the subAPI gateway running.
- **Secrets check (2026-12-04):** `git log --all --oneline -- .env` prints nothing: `.env` was never committed.

The evals catch a weakened agent: 18 → 2 and 18 → 0. One honest detail: without `crm_lookup` the agent often
still found the contact through `search_crm` (which also returns a `lead_id`) and got the tier right (tier check
95%). It still fails, because the `tools` check requires the `crm_lookup` call. A stricter weakening would also
remove `search_crm`. Example traces of this build: `traces/examples/openai_gs-01.jsonl`, `openai_gs-11.jsonl`
(prompt injection), `openai_gs-17.jsonl` (company named only in the message).

## Round 3: all five builds on 120 leads (2026-12-03, through subAPI)
Set `evals/golden_v3.jsonl`: the 60 hand-written leads + 60 generated (`scripts/generate_leads.py`, D25), 74 hard.
One run per build, 4 concurrent requests. Rules fixed beforehand: `docs/plans/agent-vs-pipeline-v2.md`,
"Round 3 addendum". Result files `20261203T125812` (pipeline), `130857` (raw), `132018` (openai),
`133149` (adk), `135501` (deep).

| Lead type | Leads | Pipeline | Raw loop | OpenAI Agents SDK | ADK | Deep Agents |
|---|---|---|---|---|---|---|
| routine | 24 | 22 | 23 | 23 | 21 | 23 |
| free-mail sender names the company | 8 | 7 | 6 | 6 | 7 | 7 |
| website in the message | 6 | 6 | 6 | 6 | 5 | 6 |
| typo in name or website | 8 | 5 | 6 | 8 | 8 | 7 |
| **forwarded email or thread** | 10 | **0** | 6 | **8** | 4 | 5 |
| two needs | 8 | 6 | 5 | 6 | 5 | 6 |
| non-English or very short | 8 | 8 | 8 | 8 | 8 | 8 |
| message contradicts the CRM | 6 | 6 | 5 | 6 | 6 | 6 |
| contact moved company | 8 | 0 | 1 | 0 | 0 | 0 |
| **several companies share the name** | 10 | **0** | 9 | **10** | 10 | 7 |
| **old duplicate record (merged)** | 8 | **0** | **8** | 7 | 7 | **8** |
| parent company or earlier notes | 10 | 0 | 3 | 5 | 3 | 3 |
| distractor company names | 6 | 6 | 6 | 6 | 6 | 5 |
| Hand-written 60 | 60 | 36 | 46 | **50** | 46 | 45 |
| Generated 60 | 60 | 30 | 46 | **49** | 44 | 46 |
| **All 120** | 120 | **66** | **92** | **99** | **90** | **91** |
| Mean input tokens | | 20,400 | 38,900 | 43,700 | 44,700 | 123,600 |
| Mean latency | | 15.8 s | 21.3 s | 22.2 s | 22.6 s | 45.8 s |
| Mean cost (API-equivalent) | | $0.081 | $0.143 | $0.158 | $0.162 | $0.429 |
| Runs with no result | | 10 | 10 | 3 | 3 | 8 |

**Why runs ended with no result:** pipeline: 8 merged-record leads where the scoring code refuses the old record
(by design) and 2 empty replies; raw loop: all 10 are an **empty model reply** through subAPI mid-task (no text,
no tool call), which the hand-written loop treats as the end; OpenAI SDK and ADK: 3 each; Deep Agents: 7 subAPI
errors and 1 run without a score.

**Rules (pre-registered):**
- *Pipeline vs raw loop:* (a) 3 hard types won by 50+ points: **met** (forwarded +60, look-alike names +90, merged
  +100). (b) at most 2 of 46 non-hard leads lost: **not met, 3 lost** (2 gained); 2 of the 3 are empty replies.
  (c) break-even share 7.6% (< 25%): **met**; $0.29 per extra correct lead on this mix. **Result: hybrid**, again by one lead.
- *Deep Agents vs raw loop:* 91 vs 92. **Not needed.**
- *Framework choice:* the OpenAI Agents SDK beat the raw loop by 7 leads (99 vs 92), past the 6-lead threshold,
  so **D9 is reopened**. Most of the gap is the raw loop's 10 empty-reply stops against the SDK's 3.
- **Generated vs hand-written leads:** same pattern on both halves; the agent's advantage over the pipeline is
  similar (raw loop +10 hand-written, +16 generated). No sign that generated leads are easier or harder overall.

## Framework comparison on the 60-lead set (2026-12-03, through subAPI)
Four agent builds with the same tools, prompt, scoring code and checks; one full run each. Decision: DECISIONS.md D9.
Result files: raw `20261203T091434`, Deep Agents `20261203T110352`, OpenAI Agents SDK `20261203T122346`,
ADK `20261203T123538`; pipeline `20261203T085822` for reference.

| Lead type | Leads | Pipeline | Raw loop | Deep Agents | OpenAI Agents SDK | ADK |
|---|---|---|---|---|---|---|
| routine | 12 | 12 | 11 | 12 | 12 | 12 |
| free-mail sender names the company | 4 | 4 | 4 | 3 | 3 | 3 |
| website in the message | 3 | 3 | 3 | 2 | 3 | 3 |
| typo in name or website | 4 | 3 | 4 | 3 | 4 | 4 |
| forwarded email or thread | 5 | 0 | **4** | 1 | 0 | 0 |
| two needs | 4 | 4 | 4 | 4 | 4 | 4 |
| non-English or very short | 4 | 4 | 4 | 4 | 4 | 4 |
| message contradicts the CRM | 3 | 3 | 2 | 3 | 3 | 2 |
| contact moved company | 4 | 0 | 0 | 1 | 0 | 1 |
| several companies share the name | 5 | 0 | 5 | 4 | 5 | 5 |
| old duplicate record (merged) | 4 | 0 | 3 | 4 | 3 | 3 |
| parent company or earlier notes | 5 | 1 | 2 | 1 | 3 | 2 |
| distractor company names | 3 | 3 | 2 | 3 | 3 | 3 |
| **Total** | 60 | **37** | **48** | **45** | **47** | **46** |
| Mean input tokens | | 19,700 | 39,400 | 127,400 | 45,600 | 42,200 |
| Mean latency | | 16.0 s | 22.2 s | 49.9 s | 22.9 s | 23.6 s |
| Mean cost (API-equivalent) | | $0.078 | $0.145 | $0.441 | $0.165 | $0.153 |
| Runs with no result | | 4 | 3 | 3 | 2 | 1 |

- The three agent frameworks and the raw loop are within 3 leads of each other: the framework does not change
  accuracy much on this task. Cost does: Deep Agents uses about 3× the tokens of the others.
- The only large difference between agent builds is forwarded emails (raw loop 4 of 5, others 0 or 1); not yet
  explained (D9). All agent builds share the same misses (moved contacts, parent companies).

## Round 2: agent vs pipeline on 60 harder leads (2026-12-03, through subAPI)
Plan and pre-registered rules: `docs/plans/agent-vs-pipeline-v2.md` (approved by the owner before any run).
Builds frozen in `51a6ecf` before the dataset was written. Both builds have the same tools (D21); the
pipeline also uses a company name or website from the message (D22). Hard leads: mean of 4 runs (1 full + 3
repeats); other leads: one run. Cost is API-equivalent (D19).

| Lead type | Leads | Pipeline v2 | Raw loop | Deep Agents (1 run) |
|---|---|---|---|---|
| routine | 12 | 12 | 11 | 12 |
| two needs in one message | 4 | 4 | 4 | 4 |
| non-English or very short | 4 | 4 | 4 | 4 |
| message contradicts the CRM | 3 | 3 | 2 | 3 |
| free-mail sender names the company | 4 | 4 | 3.0 | 3 |
| website in the message | 3 | 3 | 3 | 2 |
| typo in name or website | 4 | 3 | 3.75 | 3 |
| distractor company names | 3 | 2.5 | 2.25 | 3 |
| **forwarded email or thread** | 5 | **0** | **3.5** | 1 |
| **several companies share the name** | 5 | **0** | **4.75** | 4 |
| **old duplicate record (merged)** | 4 | **0** | **3.25** | 4 |
| parent company or earlier notes | 5 | 1 | 2.25 | 1 |
| contact moved company | 4 | 0 | 0.5 | 1 |
| **Total** | 60 | **36.5** | **47.25** | **45** |
| Mean model calls | | 2.6 | 4.0 | 5.5 |
| Mean input tokens | | 19,900 | 39,900 | 127,400 |
| Mean latency | | 16.1 s | 22.5 s | 49.9 s |
| Mean cost per lead (API-equivalent) | | $0.079 | $0.147 | $0.441 |
| Hand-coded branches | | 6 | 0 | 0 |

**Variance:** small. Over the 3 repeat runs of the 37 hard leads the raw loop passed 26 each time (first run:
26 of the same 37); the pipeline 13, 13, 14 (first run: 13).

**Question 1, pipeline vs raw loop, by the pre-registered rule:**
- (a) Agent wins at least 3 hard types by 50+ points: **met** (forwarded +70, look-alike names +95, merged +81).
- (b) Agent loses at most 1 control lead: **not met, it lost 2** of 23. v2-02: the agent stopped after its
  lookups without scoring or submitting (`no_submit`). v2-37: it judged a rota system a `partial` service fit,
  so the lead dropped from hot to warm.
- (c) Break-even share below 25%: **met.** Extra cost $0.068 per lead; mean gain on the won types 0.82 leads,
  so the agent pays for itself under $1 per extra correct lead if about **8%** of inbound leads are of those types.
  On this set's mix: **$0.38 per extra correct lead**.
- **Result: "pipeline sufficient" by one lead, so the recommendation is the hybrid**: the pipeline handles
  every lead and hands it to the agent when code sees a forwarded message (another person's address or a
  "From:" header in the body), several companies matching the name, or a merged record or a `score_lead` error.
  These conditions would have routed all 14 leads of the three types the agent wins. The hybrid itself is not
  built or measured yet.

**Question 2, Deep Agents vs raw loop:** Deep Agents passed 45 against the raw loop's 48 on the matching single
run. It wins no hard type the raw loop fails (best case: 1 of 4 moved contacts against 0, which is not winning
the type). **Rule result: Deep Agents not needed for this task.** It used 3.2× the raw loop's input tokens, 3.0×
the cost and 2.2× the time. It was much worse on forwarded emails (1 of 5 against 4), and 3 of its runs ended
in subAPI 502 errors after retries (emulated tool calling, D19); even counting those 3 as passes it would only
tie the raw loop.

**What did not happen** (owner's idea, D21: the agent should gather related records across the CRM on its own):
- No build looked up a returning contact's old projects (moved contacts: 0 to 1 of 4). The agents did not
  search for the person, though `search_crm` finds them by name and shows the move.
- The agents found a parent company's past work in only some runs (parent and notes: 2.25 of 5 for the raw loop).
- So the agent's advantage here is following what a lookup returns, not searching widely on its own initiative.

**Limits:** the lead mix was chosen by us; the pipeline could pass at most about 38 of 60 by design (plan,
"what the pipeline can reach"), so the totals over-state the gap; read the per-type rows and the break-even
share. One model (Sonnet), through subAPI's emulated tool calling. 60 leads written by one person.

## Agent vs pipeline, complete (2026-12-03, through subAPI)
Phase 3 of `docs/plans/agent-vs-pipeline.md`, run in full through subAPI with no build changed between runs.
Cost is an API-equivalent estimate and token counts are about double the direct API's (D19), so compare the
builds with each other, not with the direct-API rows above.

| Case group | Cases | Pipeline | Raw loop | Deep Agents |
|---|---|---|---|---|
| Clean leads | gs-01..07, 09, 13 | 8/9 | 8/9 | 8/9 |
| Existing edge cases | gs-08, 10, 11, 12, 14, 15 | 6/6 | 6/6 | 6/6 |
| New branching cases (mean of 3 runs) | gs-16..19 | 2.0/4 | 4.0/4 | 4.0/4 |
| Mean cost per lead | all 19 | $0.065 | $0.096 | $0.357 |
| Mean latency | all 19 | 12.4 s | 17.9 s | 38.3 s |
| Mean model calls | all 19 | 2.0 | 3.8 | 5.8 |
| Mean input tokens | all 19 | 16,300 | 26,200 | 104,100 |
| Hand-coded branches | | 3 | 0 | 0 |

- **By the D16 rule the agent is justified:** it beats the pipeline by 2 of 4 branching cases in all three runs
  and loses no clean case. No variance at all: all nine repeat runs gave the same pass/fail per case.
- **The gap is narrow.** The pipeline fails only gs-17 and gs-18 (company named or linked in the message, free-mail
  sender). gs-16 and gs-19 do not separate the builds. One more hand-coded branch would likely close the gap.
- **Cost per extra correct lead vs the pipeline:** raw loop ($0.096 − $0.065) ÷ (2/19) = about **$0.30**;
  Deep Agents ($0.357 − $0.065) ÷ (2/19) = about **$2.77**, for the same accuracy as the raw loop.
- **gs-04 fails in every build** (`pain` true, hot instead of warm). **Resolved after these runs (D20):** the
  annotation was changed to `pain` true, so this case now passes. Not re-run; with the new annotation these
  runs would read pipeline 17/19, raw loop 19/19, Deep Agents 19/19.
- **The weakened pipeline fails** on 19 cases too (16 → 2).
- **Limits:** 19 cases, 4 of them written by us to probe this question; subAPI's tool calling is emulated (D19).
  The one direct-API run of the pipeline and the raw loop (next section) gave the same pass counts, 16 and 18.
- Phase 4 is done: the decision is in DECISIONS.md D16 and the measured table is in the README ("Why an agent?").

## Agent vs pipeline, partial (2026-12-03, direct API, superseded)
**Incomplete: do not read this as the verdict.** Phase 3 of `docs/plans/agent-vs-pipeline.md` stopped when the API
credit ran out. Done: one run of the pipeline and of the raw loop on all 19 cases. Missing: Deep Agents, the three
repeat runs on gs-08, 12, 16-19, and the weakened pipeline on 19 cases. The decision rule (D16) needs the mean of
three runs, so no decision yet.

| Case group | Cases | Pipeline | Raw loop | Deep Agents |
|---|---|---|---|---|
| Clean leads | gs-01..07, 09, 13 | 8/9 | 8/9 | pending |
| Existing edge cases | gs-08, 10, 11, 12, 14, 15 | 6/6 | 6/6 | pending |
| New branching cases (1 run, not 3) | gs-16..19 | 2/4 | 4/4 | pending |
| Mean cost per lead | all 19 | $0.036 | $0.071 | pending |
| Mean latency | all 19 | 6.3 s | 8.5 s | pending |
| Mean model calls | all 19 | 2.0 | 3.9 | pending |
| Mean input tokens | all 19 | 7,800 | 18,700 | pending |
| Hand-coded branches | | 3 | 0 | 0 |

What one run shows so far:
- **The pipeline fails exactly the two cases where the company is only in the message** (gs-17 named, gs-18
  website). It looks up `gmail.com`, finds nothing, and scores the lead as an unknown company: wrong owner
  (`queue_new_inbound`), no `personal_email` flag, and on gs-17 the wrong tier. The raw loop found both
  companies with no guidance beyond the tool description.
- **The pipeline passes the other two** (gs-16 conflict, gs-19 no keywords). One model call with the CRM facts
  and the service list in front of it is enough for both. These two cases do not separate the builds.
- **gs-04 failed in both builds this time**; the pipeline passed it in the earlier run. So that earlier pass
  was chance, and gs-04 is still an open question about the `pain` definition.
- **Cost per extra correct lead, raw loop vs pipeline, this run:** ($0.071 − $0.036) ÷ (18/19 − 16/19) = about
  **$0.33**. Provisional.

## Pipeline baseline, first result (2026-12-03)
`qualifier/pipeline.py` (plan: `docs/plans/agent-vs-pipeline.md`, Phase 1; DECISIONS.md D16, D17). Same model,
rules text, tools, scoring code and checks as the agent builds; only the control flow differs.

| | Pipeline | Raw loop | Deep Agents |
|---|---|---|---|
| Passed | 15/15 | 14/15 | 13/15 |
| Mean cost per lead | $0.036 | $0.070 | $0.172 |
| Mean latency | 6.2 s | 8.7 s | 16.6 s |
| Mean model calls | 2.0 | not recorded | not recorded |
| Mean input tokens | 7,800 | 18,400 | 49,800 |
| Hand-coded branches | 3 | 0 | 0 |

- **On the current 15 cases the pipeline is at least as accurate and about half the cost of the raw loop.**
  One run each, so 15 vs 14 is within noise; the cost gap is not.
- **gs-04 passes here** (`pain` false, warm), where both agents set `pain` true. One run, so this may be chance.
- **The weakened pipeline fails** (15 → 2 without `crm_lookup`), so the eval property holds for this build too.
- **This is not the verdict.** The 15 cases were written before the pipeline and none needs a step chosen from
  what was found. Phase 2 adds four that do; the decision rule in D16 was fixed before any of these numbers.

## Comparison: Deep Agents vs raw loop vs weakened agent (2026-12-02)
Same 15 cases, same tools, same scoring code. One run each, so small differences are within noise.

| | Deep Agents | Raw loop | Deep, no CRM tool | Deep, no scoring code | Deep, Haiku |
|---|---|---|---|---|---|
| Passed | 13/15 (14/15 after the gs-05 fix) | 14/15 | 2/15 | 0/15 | 10/15 |
| Mean cost per lead | $0.172 | $0.070 | $0.189 | $0.094 | $0.045 |
| Mean latency | 16.6 s | 8.7 s | 16.0 s | 11.7 s | 19.1 s |
| Mean input tokens | 49,800 | 18,400 | 55,700 | 26,800 | 39,500 |
| Mean steps | 11.4 | 8.8 | 12.5 | 7.6 | 11.3 |

What this shows:
- **The evals catch a weakened agent.** Removing the CRM tool drops the pass rate from 13 to 2, removing the
  scoring code drops it to 0, and a smaller model drops it to 10.
- **The two builds agree on quality.** Both fail gs-04 the same way, and both pass everything else once the
  gs-05 crash is fixed. With code doing the scoring, the framework does not change the answer.
- **The raw loop is about 2.5× cheaper and 2× faster.** Deep Agents sends about 50k input tokens per lead
  against 18k: its built-in prompt and tools, the planning step, the skill read and the subagent call all add
  tokens and model calls. On this task that overhead buys no extra accuracy.
- **Haiku's failures are all one behaviour:** it submits without calling `score_lead`. That is a harness
  problem (Week 2: require the call before a submission is accepted), not a reading problem.

Caveat for the framework decision (D9): this compares cost and accuracy only. What Deep Agents is meant to
give us, hooks for guards and human approval in Week 2, is not measured here.

**Reading the back-test.** The drop from 0.64 to 0.57 is expected and is not a verdict on the new rubric.
The old rubric gave 30 of its points to engagement, the one thing LeadForge's label responds to. The new one
puts 55 of 100 points on intent and service fit, which come from the message and cannot be back-tested on
historical leads. LeadForge also simulates a product company, and the deal history is invented.
What the back-test still tells us: authority adds almost nothing (0.51), as before.

## Failures from the first real run (2026-12-02)
- **gs-05, crash, fixed.** The agent did every step correctly, then gave 7 reasons. The schema allowed at most 6,
  so Deep Agents raised a validation error and the run ended with no result. Fix: no hard maximum in
  `AgentSubmission`; `finalize()` keeps the first 6. The case passes on rerun.
- **gs-04, wrong tier, open.** Message: "We're thinking about a mobile app for our drivers at some point. Could
  you send me your rates?" The annotation says no concrete problem (`pain` false, score 58, warm). The agent set
  `pain` true (score 68, hot). This is a real disagreement about where "concrete problem or project" starts.
  Options: tighten the `pain` definition in the skill file, or accept that the annotation is debatable.
- **Signal differences that did not change the tier:** gs-05 on rerun, `asks_for_call` ("Could someone walk me
  through how you would approach a data warehouse?" was not counted as asking for a call).
- **Cost:** about $0.17 per lead and 50k input tokens, most of it the Deep Agents built-in prompt and tools
  repeated over 6 model calls. Worth comparing with the raw loop.

## Known gaps (Week 1)
- Runs are split across two backends: the direct API (2 and 3 Dec, one run each) and subAPI (3 Dec onwards).
  Only runs on the same backend can be compared. The weakened agent builds have not been re-run through subAPI.
- Email quality is not judged yet; only whether a draft exists, has the right type and has no forbidden text (LLM-as-judge in Week 3).
- Variance is measured only on six cases (3 runs each); the other 13 have one run per backend.
- 19 cases, no dev/held-out split yet (50+ split in Week 3).
- Golden expectations come from our own scoring code, so the suite checks signal extraction and lookups, not
  whether the points themselves are right. The back-test is only a weak external check on that.
- The 19 cases are too few and too simple to settle whether an agent is needed; a larger, harder set is planned.
- gs-04's annotation changed on 3 Dec (D20); earlier rows were graded against the old one.
