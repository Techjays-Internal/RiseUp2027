# Target for the Fri Dec 4 submission

Work continues until every line passes, judged by agents that did not write the code.
Stop and report if three judging rounds leave a line failing.

| # | Must be true | Checked by |
|---|---|---|
| 1 | A fresh clone works by following README.md alone | judge runs it |
| 2 | `npm run check`, `npm test`, `npm run demo:test`, `npm run golden:verify` pass | commands |
| 3 | The agent has no route to the list of active bugs, `golden/` or source | judge tries to find one |
| 4 | Every proven test fails with the bug on and passes with all bugs off | `npm run eval:week1` |
| 5 | At least 10 eval cases with a pass/fail line each | `npm run eval:week1` |
| 6 | Recall at least 4 of 5 planted bugs; no proven false alarm on a clean run | `npm run eval:week1` |
| 7 | Every run traces model calls, tool calls, results, tokens and latency | judge reads a run |
| 8 | Week 1 playbook items are met: problem, why an agent, 5 examples, hand-written loop run live, framework choice with a spike | judge against the playbook |
| 9 | `npm run demo:week1` runs end to end twice in under 6 minutes each | timed runs |
| 10 | No claim in the docs that the code or a run does not support | judge |
| 11 | A judge scores showcase readiness at least 8 of 10 | judge |

Not in this target: ClaimDesk, the pipeline graph, the dashboard and fixing bugs (Week 2, design awaiting approval).
