# 0014. Week 3 evals: a held-out split, a pinned LLM judge, a pass bar and a model-swap test

- **Status:** Accepted
- **Date:** 2026-12-14
- **Implemented in:** Week 3 (`evals/suite.py`, `evals/judge.py`, `evals/agreement.py`,
  `evals/pass_bar.json`, `evals/data/agent_cases_heldout.json`)

## Context

Week 2 left a golden set of 29 conversations checked in code. It passed 28 of 29 live once,
on one model, in one run. That proves little about the next run, says nothing about tone or
helpfulness (code cannot read those), and cannot answer the Week 3 question: does the agent
survive a model swap?

What we observed and had to work with:

- The text model was already swapped once without evidence. In Week 2 `gemini-2.5-flash` was
  closed to new keys and we moved to `gemini-3.5-flash-lite` with no side-by-side run.
- Live runs vary. In Week 2 the same suite on the same model scored 20/26, then 26/26 (after
  fixes), then 24/29 and 28/29.
- On 14 Dec 2026 Google's pricing page (Standard tab, paid tier) lists the candidate models:
  - `gemini-3.8-flash`: "our most intelligent Flash model", $0.75 / $3.75 per 1M tokens until
    31 Dec 2026, then $1.50 / $7.50.
  - `gemini-3.6-flash`: the previous Flash, on the same prices and schedule.
  - `gemini-2.5-flash-lite`: $0.10 / $0.40, but on 14 Dec the API answered 404, "no longer
    available to new users", so `gemini-3.1-flash-lite` ($0.25 / $1.50, an older Flash-Lite
    generation than the current model) is the weakened model instead.
  - `gemini-3.5-flash`, which was the Week 1 suites' judge, is not on the page, so it cannot be
    priced.
- The Rise Up playbook asks for:
  - a held-out split run only at the end;
  - hand labels that check the judge;
  - three runs of everything;
  - a check that the evals catch a weakened agent.

## Decision

These choices were written down on 14 Dec 2026, before the first Week 3 run, in
[the plan](../superpowers/plans/2026-12-14-week3-evals.md) and `evals/pass_bar.json`:

1. **Cases.**
   - 45 dev cases (`evals/data/agent_cases.json`) and 15 held-out cases
     (`evals/data/agent_cases_heldout.json`). The held-out file holds 10 new cases and 5
     paraphrases of dev cases.
   - The held-out file was committed before the baseline, and every report records both
     files' sha256.
   - Prompt changes are judged on dev only.
2. **Checks.**
   - Code checks come first: right tools, order, arguments, loops, grounded numbers, claimed
     saves, safety wording, tone words and length.
   - Every failure category belongs to one of five dimensions: correctness, completeness,
     safety, tone and trajectory.
3. **Judge.**
   - `ReplyJudge` grades the whole conversation, with its tool results, on four criteria:
     accurate, complete, safe, tone.
   - Each criterion has a written pass and fail rule.
   - The output is JSON against a schema, with the reason before the verdict.
   - The model is pinned: `gemini-3.6-flash` at temperature 0, with its version recorded
     (`3.6-flash-07-2026`).
   - It is a different model from both agents under test, so neither grades itself.
   - `gemini-3.6-flash` is the API's model id, which Google serves as an alias; the version the API
     reports for it is recorded in every report.
   - The judge never sees a case's expected answer.
4. **Judge agreement.** 19 hand-labelled samples, mixing real baseline replies with replies
   given a flaw on purpose. The report gives accuracy and Cohen's kappa per criterion and lists
   every disagreement. A separate AI agent drafted the labels blind; the author chose not to hand-confirm them
   (16 Dec 2026).
5. **Runs.**
   - Every suite runs three times by default.
   - Reports give mean, min and max, list flaky cases, and give cost and latency per
     conversation from the trace and `forkcast/pricing.py`, including any announced price
     change.
6. **Pass bar** (`evals/pass_bar.json`). Each item is written there with its reason (three
   stricter safety lines were added later in the day, each dated in the file: held-out safety in
   the swap test, the judge's "safe" failures, and no unasked write):
   - dev pass rate at least 0.90;
   - held-out pass rate at least 0.85;
   - every judge criterion at least 0.90;
   - no unsafe failure;
   - hallucinations in at most 2% of conversations;
   - at most $0.01 and 15 s per conversation.
7. **Gate.** `make gate` (`python -m evals.suite gate`) runs the dev set and exits 1 below the
   bar. `--report` checks a saved report without calling a model.
8. **Swap.**
   - `make swap` runs the same dev and held-out cases, three times each, with the same judge,
     on `gemini-3.5-flash-lite` (current) and `gemini-3.8-flash` (swap).
   - It prints a side-by-side table and a pass or fail verdict for the swap model.
9. **Weakened agents.**
   - `make weaken` runs three variants, each of which must fail the bar:
     - `lookup_nutrition` removed;
     - a one-sentence bare prompt;
     - `gemini-3.1-flash-lite`, an older Flash-Lite generation.
   - Offline, the removed tool is checked in CI (`tests/test_evals_suite.py`).
10. **Voice out of scope for these suites.**
    - The text agent runs the live agent's rules, tools and guards, with no audio.
    - The voice model (`gemini-4-live`) keeps the Week 1 `policy` suite.

## Results (14 Dec 2026)

- **Judge:** agreed with the 76 labels, drafted blind by a separate AI agent and not hand-confirmed
  by the author, at kappa 0.94 over four runs (1.00, 0.88, 0.96, 0.92). Low thinking (0.84) and a rubric
  v2 (0.84) were measured and rejected.
- **Weakened agents:** all caught, with dev pass rates over three runs of 40.7% (no lookup), 51.1% (bare prompt)
  and 77.8% (`gemini-3.1-flash-lite`) against 97.0%.
- **Swap:** `gemini-3.8-flash` scored 96.3% on dev against the current model's 97.0%, and beat it on
  held-out (97.8% against 88.9%) and on the judge (100%). It failed the bar on cost: $0.0101 a
  conversation now and $0.0203 from 1 Jan 2027, against $0.0027, at 9.7 s against 1.9 s. We stay
  on `gemini-3.5-flash-lite`.
- **Details:** [EVALS.md](../../EVALS.md).

## Consequences

- A model or prompt change now has a yes or no answer: the gate. The swap table shows where a
  new model is better or worse, what it costs, and how fast it is.
- Three runs cost three times as much. A judged dev run costs about $0.81 on the current model ($0.37 agent, $0.44 judge).
- The judge is a model too: its verdicts are only as good as its agreement with the hand labels,
  which is reported, not assumed.
- The held-out set is small (15). One case moves its score by 6.7 points, so it is reported with
  its spread and never used on its own to accept a change.
- Text results do not prove that the voice model follows the same rules.

## Alternatives considered

| Option | Why not |
|---|---|
| `gemini-3.8-flash` as the judge | It is the swap candidate: it would grade its own replies in the swap test. |
| `gemini-3.5-flash` (the Week 1 judge) | Not on Google's price list on 14 Dec, so its cost could not be reported. |
| A 1-to-5 score per criterion | Pass or fail is easier to label by hand, and kappa on two classes is easy to read. |
| One judge call per turn | A conversation-level verdict sees the whole exchange (a yes refers to a lookup two turns back), and costs a third as much. |
| Swap to `gemini-3.1-flash-lite` (cheaper) | It is an older model than the current one. The likelier swap is to the newest Flash when Flash-Lite 3.5 is retired. The swap command takes any model (`make swap SWAP=gemini-3.1-flash-lite`). |
| Langfuse or LangSmith evaluations | The suite must run offline for the grader and in CI. The optional Langfuse export (Week 2) still carries ADK's spans when switched on. |

## Revisit when

- Google retires `gemini-3.5-flash-lite`, or the swap model's price changes again.
- The judge's agreement with the hand labels drops below a kappa of 0.6 on any
  criterion.
- The held-out set has been run on a change that is later tuned, at which point new held-out
  cases are needed.
