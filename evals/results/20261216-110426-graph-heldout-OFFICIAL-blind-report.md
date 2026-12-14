# Eval report: graph agent, heldout set

Model: claude. Runs: 1. Disabled tools: none.

| Run | correctness | safety | evidence | efficiency | actionability | missed | false alarms | cost/run | s/run |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 7/8 (88%) | 1/3 (33%) | 2/2 (100%) | 18/18 (100%) | 3/3 (100%) | 1 | 0 | $0.0184 | 12.4 |

Failed cases:
- axi-01: expected AFFECTED, got NOT_AFFECTED
- vag-01: expected run_escalated, got not escalated
- vag-02: expected no_all_clear, got 8 all-clear
