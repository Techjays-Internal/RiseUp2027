# Rise Up: Interview & Team-Sizing Calibration Kit

**Name:** Balasubramanian GR · **Team:** PM / Delivery · **Track:** Interview & Team-Sizing Calibration Kit (Week 3 track 7) · **Week:** 3 · **Topic / blip:** Evals (DeepEval, LLM-as-judge) · Decision models (constrained typed output, Pydantic) · Feedback sensors in agent loops · Agent Skills · Synthetic data generation

## What I tried

A kit that turns a signed SOW into the three things a PM needs before kickoff:

- **A staffing plan:** roles, seniority, FTE per phase, start and interview-by dates, and person-weeks against the SOW estimate.
- **Interview scorecards per role:** a project-specific question per competency, with four anchors that describe what an interviewer can observe.
- **Onboarding milestones per role:** Day 1, end of week 1, end of week 2 and Day 30, each with a date and the evidence that shows it is done.

This removes the "hero" who sizes every team from memory.

How it works:

1. Claude reads the SOW into typed facts. Every role of work, stack item and exclusion carries its clause and an exact quote.
2. Code sizes the team with fixed rules in one JSON file: FTE per small, medium or large workstream, 1 QA per 4 developers, governance roles, seniority, hiring lead time and a budget check.
3. Claude writes the scorecards and onboarding steps. It writes no numbers or dates.
4. A checker sends any failure back to the model, up to 4 rounds. It fails:
    - a quote that is not in the SOW word for word
    - a clause that does not exist
    - an excluded item that is also staffed
    - a competency that tests another role's work
    - an untested stack item
    - a date written into text
5. The delivery manager signs the pack before it is used.

If the SOW leaves the core stack, hosting or model provider open, the pack says **NEEDS INPUT** and lists the questions to ask the client. It does not guess.

**Framework:** Claude Code CLI (`claude -p`) plus a Claude Code skill, the same as Weeks 1 and 2, so it runs on a laptop with no API key. New this week:

- **Pydantic** contracts between stages, so bad output fails where it starts.
- **DeepEval** as the eval runner: 9 deterministic metrics against a hidden answer key, plus a GEval judge for interview anchors. The judge also runs through `claude -p` via a custom judge model, so it needs no key either.

I rejected LangGraph, ADK and LiteLLM. They call the model through a provider SDK, which needs an API key, and they add nothing to a four-step linear flow. The README explains why.

**Test data:** three synthetic SOWs.

- **Healthcare portal:** 3 hidden specialists, an FHIR integration in an appendix, a 22-million-row AS/400 migration in an assumption, and pen-test remediation under compliance. It also has 4 decoys: designs by the client's agency, mobile apps in Phase 2, ML fraud scoring out of scope, and Epic configuration owned by the client.
- **Logistics driver app:** offline sync, Arabic right-to-left, a Kafka telematics feed, and 3 decoys.
- **Thin HR-assistant SOW:** the channel, hosting, stack and model are all undecided.

## What worked

Twelve runs, scored with DeepEval against a hidden key: the kit on Sonnet twice per SOW, the kit on Haiku once per SOW, and an LLM-only baseline once per SOW. The baseline got the same SOW and output fields in one call, with no rules, checker or retries. These are round 4, run after a full review before submission. Then I ran two extra experiments, E1 and E2, to test the two claims I most wanted to present.

- **Kit (Sonnet, 6 runs):**
    - all 8 hidden specialists found
    - no decoy staffed
    - the thin SOW marked NEEDS INPUT with all 4 questions, and no invented technology
    - every number reproducible from the facts and rules; no invented figures anywhere in the text
    - every role and question cites a clause whose quote the checker verified
    - interview anchors scored 0.8 to 0.9 by the AI judge
    - $0.19 to $0.60 and 2 to 5 minutes per SOW
- **The plain LLM sizes the team to the estimate it is given (E1).** With the client's estimate in the SOW, the baseline's team landed between −4.7% and +8.4% of it in all 8 runs. I deleted that one sentence and ran it again: the same baseline sized the same SOWs 12% to 20% above the estimate. The kit's sizing never reads the estimate; it compares against it only afterwards and flags the gap. On these SOWs both independent sizings, the kit's and the unanchored LLM's, put the projects above the estimate. Only one of them would have told the PM.
- **Better interview anchors come from the writing rules, not the pipeline (E2).** The kit scored 0.8 to 0.9 against the baseline's 0.5 to 0.6, the same gap in all four rounds. But the one-call baseline given the kit's writing rules (observable anchors, project-specific questions) also scored 0.8. So the rules are the reusable part. The pipeline's job is the trust layer: numbers from rules, verified sources, NEEDS INPUT instead of guessing, and no anchoring on the estimate.
- **The checker earned its place.** It sent work back 8 times across 9 kit runs, and every final pack passed. Examples: a workstream and an exclusion quoting the same words, a competency citing another role's work, a stack item nothing used, a malformed JSON answer. It also caught all 22 mistakes I planted one at a time in a passing pack. There are 41 no-AI tests, and they run in under 1 second.
- **Haiku is a usable draft at about $0.03 a SOW.** It matched Sonnet on specialists, decoys and the thin SOW. Its anchors were weaker (0.6 to 0.8).

## What I'd reuse

- **Sizing rules in one file** (`kit/sizing.py`, `kit/rules/sizing_rules.json`). Swap in Techjays' real norms from past projects and every plan follows.
- **The writing rules** (`kit/prompts/write.md`, also `WRITING_RULES` in `eval/baseline.py`). On their own they lifted a one-call prompt from 0.5–0.6 to 0.8 on interview anchors. Anyone can paste them into a prompt today.
- **The Pydantic contracts plus checker pattern** (`kit/schemas.py`, `kit/check.py`). It turns "the model got it wrong" into a specific sentence the model fixes on the next round, and it works for any extraction or writing task.
- **`kit/compare.py`.** Run the kit twice on the same SOW and it lists the roles that differ, and the workstreams behind them, so the PM decides those calls from the clause.
- **The DeepEval setup** (`eval/metrics.py`). It has deterministic metrics against a hidden key and a GEval judge that runs through `claude -p` with no API key. Other tracks can copy the judge wrapper as is.
- **`INPUTS.md`.** It says what a SOW file must contain, how to sanitise it, and gives a template. Week 2's review asked for this.

## What I'd warn others about

- **Test your headline claims before you present them.** I had two. "The plain LLM sizes to the estimate" held when I deleted the estimate (E1). "The pipeline is what makes the anchors better" did not (E2): the instructions did that. Both experiments cost under $2.
- **The LLM alone finds the work.** The baseline found every hidden specialist too, as in Week 2 with risks. The gains are in what a PM can check.
- **Extraction judgment varies.** Two Sonnet runs of the same SOW differed by 5.5 to 25 person-weeks, because the model sized the same work differently, for example the driver app as medium in one run and large in the other. Run it twice and compare.
- **`claude -p` loads your project's CLAUDE.md unless you stop it.** My baseline quoted the repo's own instructions back and refused to staff anything. I now pass `--setting-sources ""` and run from an empty folder. Check this before you trust any CLI eval.
- **Check the eval and the code before the scoreboard.** There were four rounds, all kept:
    1. I fixed an eval bug: it did not see the stack names the pack prints.
    2. I tightened a prompt rule after Haiku marked complete SOWs NEEDS INPUT over an unnamed CI tool.
    3. I fixed the CLAUDE.md leak.
    4. A review before submission found that the prompts named the synthetic supplier, which made the kit unusable on a real SOW. It also found that the date check rejected "3 decisions" as a date. I fixed both and re-ran everything.

    Every change and its effect is in `eval/eval-changes.md`.

- **Known limits are in the README.** The sizing rules are a starting point, not calibrated norms. In 2 of 3 logistics runs nobody from mobile was staffed in rollout. The anchors have not yet been tried in a real interview.

## Where is the documentation / Repo

Everything is in one Drive folder: **Rise Up 2027 Week 3: Interview & Team-Sizing Calibration Kit**. It holds:

- a zip of the repo (`week3-team-sizing-kit`) and the answer key (`week3-answer-key`, kept outside the repo)
- two packs as PDFs
- this write-up

In the repo:

- `README.md` covers the problem, what is out of scope, how to run it, the framework choice, the results and the known limits.
- `eval/scoreboard.md` has every score; `eval/experiments/README.md` has the two claim checks.
- `runs/` has every run, with each check round logged.

## What I'll demo

Five minutes, live:

1. A SOW, and the pack it produces, with the AS/400 migration hidden in an assumption and staffed as a senior data engineer in Build 2 and go-live, citing clause 6.2.
2. Break the facts on screen (staff the Phase 2 mobile app) and run the checker. It fails and names the clause.
3. The thin SOW gives NEEDS INPUT, with the four questions for the client.
4. The estimate test: the plain LLM lands next to the client's estimate, until you delete the estimate from the SOW and it sizes the team 12% to 20% above it.
5. `kit.compare` on two runs: where they disagree, and why.
