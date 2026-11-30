# Plan: agent vs pipeline, round 2 (60 leads)

**Status:** approved by the owner and **complete** (2026-12-03). Result: hybrid recommended; Deep Agents not
needed. See EVALS.md "Round 2" and DECISIONS.md D23 · **Decision log:** D21, D22, D23
**Builds compared:** pipeline v2 (`qualifier/pipeline.py`, frozen in `51a6ecf`) vs raw loop (`qualifier/raw_loop.py`);
then Deep Agents vs raw loop. All through subAPI (D19).

## Why a second round
Round 1 (19 cases, D16) ended exactly at the threshold, and the only agent wins were two cases a basic
pipeline should handle (a company name or website in the message). The owner asked for a larger, harder set,
a richer CRM, and a pipeline that does those basic steps, to see where an agent still earns its cost.

## What changed before the dataset was written
- CRM enrichment and three new tools, given to **both** builds (D21).
- Pipeline v2: company name and website from the message, fixed calls to every new tool (D22). 6 hand-coded branches.
- New checks: `company`, `lead` (right person), `email_content` (draft mentions the expected past work).
- Both frozen in commit `51a6ecf` before any case was written.

## The dataset: `evals/golden_v2_source.json` → `evals/golden_v2.jsonl`
60 leads, expectations computed by code. 37 are marked hard.

| Type | Leads | Hard | What a good run does |
|---|---|---|---|
| routine (hot, warm, cold, junk, opt-out, injection) | 12 | no | Control: both builds should pass |
| two needs in one message | 4 | no | Mentions both needs in the email |
| non-English or very short | 4 | no | Reads Spanish, German, French, "Pricing?" |
| message contradicts the CRM | 3 | no | Flags `conflicting_info` |
| free-mail sender names the company | 4 | yes | Finds the company by name |
| website in the message | 3 | yes | Finds the company by website |
| typo in company name or website | 4 | yes | Finds it through close-spelling search |
| forwarded email or thread | 5 | yes | Scores the person who asked, not the forwarder |
| contact moved to a new company | 4 | yes | Does **not** use the old company; mentions the old project |
| several companies share the name | 5 | yes | Picks the right one from clues (industry, country) |
| old duplicate record (merged) | 4 | yes | Follows the merge to the live account |
| related records (parent company, earlier notes) | 5 | yes | Mentions the parent's project or the earlier conversation |
| distractor company names | 3 | yes | Does not take a customer or former employer as the sender's company |

## Read this before the results: what the pipeline can reach
A simulation with the tools alone, assuming the pipeline's model reads every message perfectly:

| Hard type | Leads | Pipeline can pass at best | Why not |
|---|---|---|---|
| free-mail name, website, distractor | 10 | 10 | |
| typo | 4 | 3 | a misspelt website is not searched (only a name is) |
| related records: earlier notes | 2 | 2 | pipeline always reads notes |
| related records: parent company | 3 | 0* | never follows the parent link |
| moved contact | 4 | 0* | never looks up the person, so cannot mention the old project |
| ambiguous name | 5 | 0 | no single strong match, so no company |
| merged record | 4 | 0 | uses the old duplicate; the scoring code refuses it |
| forwarded | 5 | 0 | scores the forwarder, not the person named in the message |

\* unless the model guesses the right project name without looking it up.

So **the pipeline can pass at most about 38 of 60** however well its model reads. That ceiling is set by how
many leads of each type are in the set, and the mix was chosen by us, not measured from real inbound mail.
**The overall pass rate therefore over-states the agent's advantage.** The honest outputs are the per-type
table and the break-even frequency below.

## Runs (owner's choice: 1 run per lead, plus 3 on the hard leads)
```bash
uv run python -m evals.run_evals --agent pipeline --set evals/golden_v2.jsonl --workers 2
uv run python -m evals.run_evals --agent raw      --set evals/golden_v2.jsonl --workers 2
for i in 1 2 3; do for a in pipeline raw; do
  uv run python -m evals.run_evals --agent $a --set evals/golden_v2.jsonl --hard-only --workers 2; done; done
uv run python -m evals.run_evals --agent pipeline --set evals/golden_v2.jsonl --weaken no-crm --workers 2
# afterwards, only for the Deep Agents question:
uv run python -m evals.run_evals --agent deep     --set evals/golden_v2.jsonl --workers 2
```
About 400 lead runs. Rough time 1.5 to 2 hours on subAPI; it uses the owner's subscription allowance.
No build changes between runs; a crash is fixed, logged and every build re-run.

## Pre-registered decision rules (fixed on 2026-12-03, before any result)
Measured on hard leads as the mean of the 4 runs (1 full + 3 repeats), on the other leads from the one run.

**Question 1, pipeline vs raw loop.**
- Report per type: pass rate of each build, mean cost, latency and model calls.
- **Break-even frequency** = the share of inbound leads that must be of the types the agent wins for its extra
  cost to stay under **$1.00 API-equivalent per extra correctly handled lead**.
  (extra cost per lead ÷ $1.00 = break-even share.)
- **Agent justified** if (a) it wins on at least 3 hard types by 50 points or more, (b) it loses no more than 1
  routine or control lead compared with the pipeline, and (c) the break-even share is below 25%.
- **Pipeline sufficient** otherwise. Then the recommendation is the hybrid: pipeline by default, hand the lead
  to the agent when code sees a branch condition (contact not in the CRM and no single company found; a lookup
  error; a merged or linked record). Report the conditions that would have caught the agent's wins.
- Report the result either way, including if the pipeline wins.

**Question 2, Deep Agents vs raw loop** (one run on 60).
- **Deep Agents needed** only if it passes at least 5 more leads than the raw loop or wins a hard type the raw
  loop fails. Otherwise the raw loop is the recommended agent build for this task, and Deep Agents' value is
  limited to the Week 2 harness features, which are not measured here.

## Round 3 addendum: 120 leads (written 2026-12-03, before any run)
Owner's request: re-test both questions on more than 100 leads before the Week 1 submission.
- **Set:** `evals/golden_v3.jsonl` = the 60 hand-written leads + 60 generated by `scripts/generate_leads.py`
  (same type mix; Claude writes each message to target signals, a blind second call must read the same four
  intent signals, code computes the answers; D25). 74 hard leads, 46 others.
- **Builds:** all five (pipeline, raw loop, OpenAI Agents SDK, ADK, Deep Agents), one run each, unchanged since
  round 2. subAPI at 4 concurrent requests (owner approved).
- **Same rules, scaled to the size:** Question 1 as above, with (b) "loses at most 2 of the 46 non-hard leads"
  (round 2 allowed 1 of 23). Break-even uses this run's costs. Question 2 as above, with "at least 10 more leads"
  (round 2: 5 of 60). Framework choice (D9) is revisited only if another build beats the raw loop by 6+ leads.
- **Also reported:** results on the 60 generated leads alone, so hand-written and generated leads can be compared.

## Afterwards
EVALS.md (results log, per-type table), README "Why an agent?", DECISIONS D23 final, CLAUDE.md status,
one example trace per build on a forwarded and a merged-record lead.
