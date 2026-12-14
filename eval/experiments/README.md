# Claim checks

Two claims I planned to present were inferences from the results, not tested. These two experiments test them. Both use the same one-call baseline as the main eval (`eval/baseline.py`), the same isolated `claude -p` calls and Sonnet. The runs are in `runs/experiments/`.

## E1: Does the plain LLM size the team to the estimate it is given?

**Setup.** The two SOWs that state an effort estimate, copied with only that sentence deleted (`inputs-no-estimate/`: Halvern clause 4.4, Cobaltway clause 4.2). The baseline ran twice on each.

| SOW (client estimate) | Baseline, estimate in the SOW | Baseline, estimate deleted | Kit (sizes without reading the estimate) |
|---|---|---|---|
| Halvern (147.5 person-weeks) | 149 · 147.5 · 140.5 · 145.4* → **−4.7% to +1.0%** | 177 · 175.5 → **+19% to +20%** | 167.5 · 173 · 167.5 · 160 → +8.5% to +17.3% |
| Cobaltway (95 person-weeks) | 98.5 · 95 · 98.5 · 103* → **0% to +8.4%** | 106.5 · 111 → **+12% to +17%** | 138.5 · 113.5 · 129 · 123.5 → +19.5% to +45.8% |

Baseline with the estimate: rounds 1–2, round 3, round 4, and (*) the E2 run, which also saw the estimate. Kit: Sonnet runs from rounds 3 and 4.

**Reading.**
- With the number in front of it, the plain LLM's team lands near the number in all 8 runs.
- Without it, the same SOWs are sized 12% to 20% higher. It anchors on the estimate.
- The kit's sizing code never reads the estimate. It compares against it only afterwards, and flags the gap.
- Both independent sizings, the kit and the unanchored LLM, put both projects above the client's estimate. On these SOWs the estimate is the thing to question.
- These are synthetic SOWs, so there is no true effort and neither number is "right". The point is that only one of the two approaches can warn a PM that the estimate is short.

## E2: Do the kit's better interview anchors come from the pipeline, or from its instructions?

**Setup.** The one-call baseline, given the kit's writing rules (`python -m eval.baseline … --with-writing-rules`): observable anchors, project-specific questions, 2 to 4 must-haves, nothing out of scope, no invented technology. Judged by the same DeepEval GEval judge.

| | Plain baseline (round 4) | Baseline + the kit's writing rules | Kit, Sonnet (round 4) |
|---|---|---|---|
| Anchor judge, Halvern / Cobaltway / Pellucid | 0.5 / 0.5 / 0.6 | **0.8 / 0.8 / 0.8** | 0.8, 0.8 / 0.9, 0.9 / 0.8, 0.9 (two runs each) |

**Reading.**
- The gain in anchors comes from writing down what a calibrated anchor is, not from the multi-step pipeline. The rules are reusable on their own: paste them into any prompt.
- The pipeline adds something else:
  - numbers from fixed rules instead of the model;
  - clauses and quotes the checker verifies;
  - NEEDS INPUT instead of a guess;
  - a plan that is not anchored on the client's estimate. The E2 baseline still landed at −1.4% and +8.4% of it.

## Other review checks (no model calls)

- **Figure trace.** I checked every number in the kit's round-4 scorecards and onboarding text. Each one appears in the SOW or the plan, or is correct arithmetic from them: about 38 messages per second from 1,150 devices every 30 seconds, and about 115 at 3×. The baseline adds a few hypothetical numbers of its own, such as "the first 48 hours" and "at least 50 real questions".
- **Clean room.** I unzipped the Drive zip into an empty folder. The tests pass, `kit.check` passes, and the eval runs against the answer key next to it.
- **Date check.** "3 decisions" and "2 junior engineers" were being rejected as dates. This is fixed and tested (change 5 in `eval/eval-changes.md`).
