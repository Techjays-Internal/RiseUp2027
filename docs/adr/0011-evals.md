# 0011. Evals: offline matching in CI, live policy and recognition, synthetic plates

- **Status:** Accepted, amended by [0014](0014-evals-judge-and-model-swap.md) (the Week 3 golden-set suite, judge and swap test)
- **Date:** 2026-12-04
- **Implemented in:** the uplift (`evals/`, `tests/test_evals_offline.py`)

## Context

Unit tests prove the code does what we wrote. They do not prove the agent behaves well with a
real model: that it names the food on the plate, speaks a range that contains the true value,
stays warm and brief, and never invents a number. Week 3 of Rise Up is about exactly this.

Constraints:

- CI has no API keys and no network to Gemini, so anything that needs the model cannot run
  there.
- A real recognition golden set needs plates photographed (ideally weighed) by a person, and
  nobody has been assigned to build one (blueprint section 16, question 2).
- Live models are preview releases and change; we need to compare one model against another.

## Decision

One runner, `uv run python -m evals.run <suite>`, with these suites:

| Suite | Needs | What it checks |
|---|---|---|
| `matching` | nothing (offline, deterministic) | the FoodData Central matching rule ([ADR 0005](0005-fooddata-central-matching-rule.md)) against a golden set of recorded searches and expected picks |
| `policy` | Gemini key | scripted conversations through the live app, against the output rules in blueprint section 9: numbers only from lookups, no shaming, no medical claims, brief and warm; an LLM judge scores what a rule cannot (tone) |
| `recognition` | Gemini key | synthetic plate photos sent as camera frames: are the foods named, and does the spoken range fit the plate's labelled calories (blueprint section 10); an LLM judge compares what was said with the label |
| `all` | Gemini key | every suite |

- **Model swap.** `--model` sets the live model, so the same suites compare `gemini-4-live`
  with another model.
- **Reports.** Each run writes `evals/reports/<suite>-<model>.md` and `.json`.
  `evals/baseline.json` holds the scores to beat. The exact metrics and thresholds live there
  and in the suite code, not in this record. A full run of the baseline's model that scores
  below its baseline (minus a tolerance: 0 for `matching`, 0.1 for the live suites) exits 1.
- **Through the real app.** Live suites start the app in-process on a free port with a
  temporary database and talk to it the way the web app does: `POST /api/users` for a new user
  per case, then the WebSocket with the `hello` first. They exercise the bridge, the tools,
  the observer and the store, not the model alone.
- **Synthetic plates.** `evals/make_plates.py` generates plate photos with an image model
  (the author's decision 5), from 12 plate specs whose labels (foods, grams, expected kcal
  range) come from recorded FoodData Central values. No photos exist yet: the free-tier key
  has no image-model quota, so the recognition suite has nothing to run on and skips every
  plate.
- **Make targets.** `make eval-offline` runs `matching`; `make eval` runs `all`;
  `make eval-plates` generates the plate photos. `tests/test_evals_offline.py` runs the
  offline suite inside `pytest` and fails if it drops below its baseline, so CI runs it.

## Consequences

- The matching rule is guarded in CI on every push; each real mismatch found in a live run
  becomes a golden case.
- Live suites cost API calls and run on demand, not in CI. A baseline change should come with
  its report in the same pull request, so a regression is visible in review.
- Synthetic plates have exact labels but are cleaner than real photos: tidy lighting, typical
  portions, foods the image model draws well. Recognition scores on them are likely optimistic
  for real kitchens. Until an image-capable key generates them, there are no recognition
  scores at all.
- The matching baseline is 71.4 % (25 of 35 labelled cases) with the matching rule of
  [ADR 0005](0005-fooddata-central-matching-rule.md). The failures are listed in its report and
  kept as cases, not tuned away.
- An LLM judge has its own biases. Rubrics are kept short, and deterministic checks are used
  wherever a rule can decide.
- Because live suites go through the WebSocket, a change to that contract breaks the evals
  loudly, which is intended.

## Alternatives considered

| Option | Why not |
|---|---|
| Real photographed and weighed plates | The best ground truth, but needs someone to build it; still an open question. |
| A public dataset such as Nutrition5k | Few regional dishes; noted in the blueprint as a fallback. |
| ADK's built-in evaluation | Built around text turns of an agent, not a live audio and video session behind our own WebSocket bridge. |
| Run live suites in CI with a secret key | Cost and flakiness on every push, and a key in CI widens who can spend it. |

## Revisit when

Real plates become available (add them as a separate recognition set and compare), or the
judge and deterministic checks disagree often.
