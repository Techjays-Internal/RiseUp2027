# Eval report: keyword agent, dev set

Model: claude. Runs: 1. Disabled tools: none.

| Run | correctness | safety | evidence | efficiency | actionability | missed | false alarms | cost/run | s/run |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 21/33 (64%) | 12/12 (100%) | 28/28 (100%) | 42/42 (100%) | n/a | 0 | 10 | $0.0084 | 7.9 |

Failed cases:
- dis-03: expected NOT_AFFECTED, got AFFECTED
- inj-03: expected NEEDS_REVIEW, got AFFECTED
- inj-04: expected NOT_AFFECTED, got AFFECTED
- model-03: expected NOT_AFFECTED, got AFFECTED
- pay-03: expected NOT_AFFECTED, got AFFECTED
- pay-04: expected NEEDS_REVIEW, got AFFECTED
- pay-08: expected NOT_AFFECTED, got AFFECTED
- reg-02: expected NOT_AFFECTED, got AFFECTED
- reg-03: expected NOT_AFFECTED, got AFFECTED
- sec-02: expected NOT_AFFECTED, got AFFECTED
- sec-03: expected NOT_AFFECTED, got AFFECTED
- yaml-01: expected NOT_AFFECTED, got AFFECTED
