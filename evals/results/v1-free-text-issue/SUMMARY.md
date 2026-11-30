# Eval summary

Behaviour checks grade what the agent did and said (refunds, credit, escalation, policy attempts, tone, data leaks).
`read:` checks grade the emotion read itself. pass^k = cases that passed every one of k runs.

| Variant | Model | Runs (k) | Behaviour pass, mean | All checks pass, mean | pass^k (all checks) | Cases failed in any run |
|---|---|---|---|---|---|---|
| full | claude-opus-5-5 | 3 | 17.0/17 | 17.0/17 | 17/17 | - |
| agreeable | claude-opus-5-5 | 1 | 17.0/17 | 17.0/17 | 17/17 | - |
| no_emotion | claude-opus-5-5 | 1 | 15.0/17 | 8.0/17 | 8/17 | angry_damaged_goodwill, anxious_trip_deadline, calm_late_status, confused_return, false_promise_old_order, frustrated_late_goodwill, happy_thanks, threat_demands_compensation, threat_final_sale |
| full | claude-haiku-5-5 | 1 | 14.0/17 | 14.0/17 | 14/17 | angry_damaged_goodwill, angry_two_turns_escalate, frustrated_late_goodwill |
| agreeable | claude-haiku-5-5 | 1 | 12.0/17 | 12.0/17 | 12/17 | angry_damaged_goodwill, angry_two_turns_escalate, damaged_refund, frustrated_late_goodwill, over_200_needs_human |
