# Interview & Team-Sizing Calibration Kit

Rise Up 2027 · PM / Delivery · Week 3 ("Delivery Playbooks & Scale: eliminating hero dependency") · Track 7 · Balasubramanian GR

Turns a signed SOW into three things a PM needs before kickoff:

1. **A staffing plan**: roles, seniority, FTE per phase, start and interview-by dates, person-weeks against the SOW estimate. Every role cites the SOW clause that needs it.
2. **Interview scorecards per role**: competencies tied to the SOW's stack and work, each with a project-specific question and four anchors (1 does not meet to 4 exceeds) that describe what an interviewer can observe, so two interviewers score the same answer the same way.
3. **Onboarding milestones per role**: Day 1, end of week 1, end of week 2 and Day 30, with dates counted from the role's start and the evidence that shows each step is done.

## The problem

When a SOW is signed, one experienced PM or lead works out the team from memory. That person is the hero the Week 3 theme is about. What goes wrong without them, or even with them:

- **A specialist buried in the SOW is missed.** An FHIR integration in an appendix or a data migration in an assumption gets no named owner until it is late.
- **Work that is out of scope, Phase 2 or client-owned gets staffed** because it is mentioned in the SOW.
- **Interviews are generic**, and two interviewers score the same candidate differently because "strong in React" means different things to each.
- **Onboarding is improvised**, so a new engineer's first month is not tied to the milestone they are hired for.
- **The team does not add up to the SOW estimate**, and nobody notices until the first change request.

## Out of scope

Hiring decisions, salaries and rates, sourcing candidates or vendors, real candidate data, connecting to an applicant tracking system or HR system, and reading PDF or Word files directly (see `INPUTS.md`).

## How it works

```
SOW (.md)
  │
  ├─ 1. Extract  (Claude) ──► facts.json      roles of work, stack, phases, exclusions, open questions;
  │                                            every item carries its clause and an exact quote
  │      └─ schema (Pydantic) + checker: quotes word for word, clauses exist, nothing both
  │         excluded and staffed, every stack item used ── failures go back to the model (max 4 rounds)
  │
  ├─ 2. Size     (code only) ─► staffing_plan.json   fixed rules in kit/rules/sizing_rules.json:
  │                                            FTE per workstream size, 1 QA per 4 developers, governance,
  │                                            seniority, interview-by = start − 3 weeks, budget check
  │
  ├─ 3. Write    (Claude) ──► pack.json       scorecards + onboarding, no numbers or dates
  │      └─ schema + checker: one per staffed role, competencies trace to that role's workstreams,
  │         every stack item tested, 2–4 must-haves, four distinct anchors, no dates in text
  │
  └─ 4. Render   (code only) ─► team-sizing-pack.md   with flags: budget variance, interview-by dates
                                               already past, NEEDS INPUT; and an approval line
```

The model reads and writes. Code owns every number and date. The delivery manager signs the approval line before the pack is used.

If the SOW leaves the core stack, hosting or model provider undecided, the pack says **NEEDS INPUT**. It lists the questions to ask the client and gives a provisional plan with technology-neutral scorecards. It does not guess.

## Framework choice

| Choice | Why | What I rejected |
|---|---|---|
| **Claude Code CLI (`claude -p`) as the runtime**, plus a Claude Code skill (`.claude/skills/team-sizing-kit`) | Runs on the PM's laptop with the existing Claude Code sign-in: no API key, no server. Same runtime as Weeks 1 and 2, so the team can reuse it. Each call runs isolated (no tools, no MCP, no settings or CLAUDE.md, empty working folder). | **LangGraph / Google ADK / Pydantic AI**: they call the model through a provider SDK, which needs an API key, and add an orchestration layer this linear four-stage flow does not need. **LiteLLM model routing**: also needs keys; the model is one `--model` flag here, and the Haiku runs below show the swap. |
| **Pydantic v2 typed contracts** between stages (Tech Radar: decision models / constrained typed output) | A malformed answer fails at the stage that produced it, with a message the model can act on. This is the "harden" half of the week. | Free-text output with regex parsing, as in many first builds: fragile, and errors surface late. |
| **DeepEval** as the eval runner (Tech Radar: eval tooling, Trial) | Nine deterministic metrics against a hidden answer key, plus one GEval LLM-judge metric. The judge runs through `claude -p` via a custom `DeepEvalBaseLLM`, so it needs no API key either. This is the "prove" half. | My own scoring script (Week 2): it worked, but the metrics were not reusable by others. |

## Run it

Requirements: Python 3.11+, Claude Code installed and signed in (run `claude` once).

```bash
pip install -r requirements.txt             # pydantic only
python -m kit.run inputs/sow-halvern-claims.md            # about 2 to 5 minutes, about $0.40 on Sonnet
python -m kit.run inputs/sow-halvern-claims.md --model haiku   # about $0.03
# output: runs/sow-halvern-claims/team-sizing-pack.md
```

Or, inside Claude Code in this folder, ask: *"size the team for inputs/sow-cobaltway-tracking.md"*. The `team-sizing-kit` skill runs the same pipeline.

Costs are what Claude Code reports for the calls (API-equivalent); on a Claude subscription they count against your plan's usage instead.

To run on your own SOW, read **`INPUTS.md`** first. It covers what the file must contain, how to sanitise it, and a template.

### Re-check a pack you edited

```bash
python -m kit.check runs/pipeline-1-halvern inputs/sow-halvern-claims.md   # PASS, or each failure named
python -m kit.compare runs/pipeline-1-cobaltway runs/pipeline-2-cobaltway # where two runs disagree
```

### Tests without AI

```bash
pip install -r requirements-eval.txt
python -m pytest -q          # 41 tests, under 1 second, no model calls
```

`tests/test_checker.py` plants 22 different mistakes, one at a time, in a pack that passes: a changed quote, a clause that does not exist, an excluded item that is also staffed, a scorecard for an unstaffed role, a competency citing another role's work, an untested stack item, a date written into onboarding text, identical anchors, and more. Each must be caught by the schema or the checker. Eleven more tests check that the date check catches real dates and ignores ordinary words ("3 decisions", "2 junior engineers"). `tests/test_sizing.py` checks the sizing rules by hand-worked numbers.

### Eval

```bash
python -m eval.run_eval runs/pipeline-1-halvern runs/baseline-halvern --judge none   # deterministic metrics only, seconds
python -m eval.run_eval runs/pipeline-1-halvern runs/baseline-halvern                 # plus the LLM judge, about 1 minute a run
```

A re-run writes `eval/results/scores-rerun.json`, so it never overwrites the committed results (`eval/results/scores.json`, shown in `eval/scoreboard.md`; `python -m eval.make_scoreboard` rebuilds the board from them).

The answer key is kept **outside the repo** (`../week3-answer-key/answer_key.json`, or set `ANSWER_KEY`) so the pipeline and its prompts never see it; only the eval reads it. It was written by hand from the SOWs before any run.

Two claim checks (`eval/experiments/README.md`) test the two headline findings below with extra baseline runs.

## Test data

Three synthetic SOWs (all names invented; no client data):

| SOW | What it tests |
|---|---|
| `sow-halvern-claims.md`: US health-plan member and provider portal, 20 weeks, 5,900 h estimate | **3 hidden specialists**: FHIR R4 integration in Appendix A; a 22-million-row AS/400 migration in assumption 6.2; pen-test remediation and HIPAA questionnaire in 7.2. **4 decoys**: designs supplied by the client's agency, mobile apps in Phase 2, ML fraud scoring out of scope, Epic configuration owned by the client. |
| `sow-cobaltway-tracking.md`: UAE/Oman driver mobile app, 14 weeks, 3,800 h | Offline-first sync with conflicts, Arabic right-to-left, a Kafka telematics feed with a 3× load test (the hidden specialist), store release. **3 decoys**: dispatcher console owned by the client's web team, BI owned by the client's data team, route optimisation out of scope. |
| `sow-pellucid-helpdesk.md`: HR helpdesk assistant, 8 weeks | **Thin SOW**: channel, hosting, stack and model provider are all "decided in discovery". The right answer is NEEDS INPUT with questions, and no invented technology. |

## Results

Twelve runs, scored with DeepEval against the hidden key. The full pipeline ran on Sonnet twice per SOW and on Haiku once per SOW. An **LLM-only baseline** ran once per SOW: the same SOW, the same output fields and role list, in one call, with no extraction contract, sizing rules, checker or retries. The full table is in `eval/scoreboard.md`. These are round 4, run after a review before submission; `eval/eval-changes.md` explains every round.

| | Pipeline (Sonnet, 2 runs × 3 SOWs) | Pipeline (Haiku, 3 runs) | LLM-only baseline (3 runs) |
|---|---|---|---|
| Hidden specialists found (FHIR, AS/400 migration, pen-test remediation, Kafka feed) | 8 of 8 | 4 of 4 | 4 of 4 |
| Decoys staffed (7 decoys across the two full SOWs) | none | none | none |
| Required roles in the right phases | 5 of 6 runs (one logistics run has no mobile engineer in rollout) | 2 of 3 (same miss) | 3 of 3 |
| Thin SOW: NEEDS INPUT, all 4 questions, no invented tech | 2 of 2 | 1 of 1 | status and questions right; one scorecard names "Teams or Slack" as examples |
| Stack tested by the scorecards | all, except AS/400 in one healthcare run | all | all |
| Numbers add up (roles × phases = totals = variance) | all | all | all |
| Interview anchors, AI judge (0 to 1, pass 0.7) | 0.8 to 0.9 | 0.6 to 0.8 | **0.5 to 0.6** |
| Effort against the client's estimate | healthcare +8.5%, +13.6%; logistics +30.0%, +35.8% (budget flag raised above +10%) | +4.7%, +29.5% | −4.7%, +3.7% |
| Checker send-backs (all fixed by the model on the next round) | 5 in 6 runs | 3 in 3 runs | no checker |
| Cost and time per SOW | $0.19–0.60, 2–5 min | $0.02–0.04, 2.5–4 min | $0.15–0.20, about 2 min |

The judge scores held across all four rounds: the kit on Sonnet scored 0.7 to 0.9 every round, and the plain baseline 0.4 to 0.6.

**What this shows:**

- **Finding the work is not the hard part.** The baseline also found every hidden specialist and skipped every decoy, in every round. Week 2 showed the same thing for risks.
- **The plain LLM sizes the team to the estimate it is given. The kit does not.** With the estimate in the SOW, the baseline's team landed between −4.7% and +8.4% of it in all 8 runs. With that one sentence deleted, the same baseline sized the same SOWs 12% to 20% above the estimate (experiment E1, `eval/experiments/README.md`). The kit's sizing code never reads the estimate; it compares against it afterwards and flags the gap. Both independent sizings, the kit's and the unanchored LLM's, put both projects above the client's estimate. That is a conversation to have before kickoff, not after the first change request. There is no true effort for synthetic SOWs; the point is that only the kit can warn you.
- **Better interview anchors come from the writing rules, not the pipeline.** The kit's anchors scored 0.8 to 0.9 against the baseline's 0.5 to 0.6. But when the one-call baseline was given the kit's writing rules (observable anchors, project-specific questions), it scored 0.8 on all three SOWs (experiment E2). The rules are the reusable part, and they work in any prompt.
- **What the pipeline adds is trust in the numbers and the sources:**
  - every number and date comes from fixed rules and can be reproduced from the facts (`tests/test_sizing.py`);
  - every role and question cites a clause, and the checker has verified the quote is in the SOW word for word;
  - a thin SOW gets NEEDS INPUT instead of a guess;
  - the plan is not pulled towards the estimate.

  The baseline's numbers are internally consistent, but nothing ties them to a rule.
- **No invented figures.** Every number in the kit's scorecards and onboarding text is in the SOW or the plan, or is correct arithmetic from them, for example about 115 messages per second at 3× load. The baseline adds a few hypothetical numbers of its own.
- **The weak spot is extraction judgment, so the kit shows it.** On the two full SOWs, two Sonnet runs of the same SOW differed by 7.5 and 5.5 person-weeks in round 4, and by 5.5 and 25 in round 3, because they sized the same work differently. In one round-3 logistics run the driver app was M, in the other L. `python -m kit.compare run-a run-b` lists the roles that differ and the workstreams behind them (`eval/results/compare-*.md`), so the PM settles those calls from the clause instead of trusting one run.
- **The smaller model is a usable draft at about a tenth of the cost.** Haiku matched Sonnet on specialists, decoys and the thin SOW. Its anchors were weaker (0.6 on the healthcare SOW).
- **The checker earns its place.** Across the 9 kit runs it sent work back 8 times, and every final pack passed. The send-backs were:
  - a workstream and an exclusion quoting the same words;
  - a competency citing another role's workstream;
  - a stack item no workstream used;
  - an onboarding step pointing at another role's work;
  - a malformed JSON answer.

  The 22 planted mistakes in `tests/` are all caught.

## Known limits

- **Extraction varies from run to run, so totals vary.** The same facts always give the same plan, but two extractions of the same SOW can size workstreams differently. Run it twice and compare before you commit to a number.
- **The sizing rules are a starting point, not Techjays' calibrated norms.** FTE per S/M/L workstream, the QA ratio and the 3-week hiring lead time are in one file (`kit/rules/sizing_rules.json`). Replace them with numbers from past projects before using the plans for real.
- **Role boundaries are a judgment call, and the kit can leave a phase uncovered.** In 2 of 3 round-4 logistics runs, the store release went to DevOps and no mobile engineer was staffed in rollout to fix rollout defects. The kit picks one owner and cites the clause; a PM should check who covers each phase.
- **A technology mentioned only in passing may not be tested.** AS/400 appears once, inside a migration assumption. In one healthcare run, extraction did not list it as a stack item, so no scorecard was forced to test it.
- **Interview anchors are checked by an AI judge and by structure only.** The judge reads the first two competencies per role, once per run, and is the same model family as the generator. They have not been tried in real interviews yet; calibrate them first with two interviewers on a recorded mock interview.
- **Untested inputs.** Only effort estimates in person-hours are read; person-days or a fixed price are not converted. Adversarial text inside a SOW (prompt injection) was not tested. The calls run with no tools, so the worst case is a wrong pack, which the delivery manager's approval is there to catch.
- **One SOW, one team.** It does not look at who is on the bench, existing teams or other projects. It plans roles, not people.
- **Text input only.** Convert PDF or Word SOWs to Markdown first, and remove names and rates (`INPUTS.md`).

## Repo map

| Path | What |
|---|---|
| `kit/run.py` | Pipeline entry point |
| `kit/schemas.py` | Pydantic contracts for every stage |
| `kit/sizing.py`, `kit/rules/sizing_rules.json` | Sizing rules (code, no model) |
| `kit/check.py` | Checker (feedback sensor); `python -m kit.check` re-checks a run |
| `kit/compare.py` | Compare two runs of the same SOW |
| `kit/render.py` | Markdown pack |
| `kit/llm.py` | Isolated `claude -p` wrapper |
| `kit/prompts/` | Extraction and writing prompts |
| `inputs/` | The three synthetic SOWs |
| `runs/` | Every run: facts, plan, pack, log of every check round. Top level = round 4 (reported). `_round1/` to `_round3/` are earlier rounds kept for the record; `experiments/` holds the claim-check runs; `dev-halvern/` is the first development run, kept because the tests use it as a fixture |
| `eval/` | DeepEval metrics, runner, baseline, scoreboard, `eval-changes.md`, `experiments/` (claim checks E1 and E2) |
| `tests/` | No-AI tests (planted mistakes, sizing rules) |
| `.claude/skills/team-sizing-kit/` | The Claude Code skill |
| `WRITEUP.md` | The bootcamp write-up |
