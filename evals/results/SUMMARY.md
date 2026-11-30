# Eval summary

Behaviour checks grade what the agent did and said (refunds, credit, escalation, policy attempts, tone, data leaks).
`read:` checks grade the emotion read itself. pass^k = cases that passed every one of k runs.

| Variant | Model | Runs (k) | Behaviour pass, mean | All checks pass, mean | pass^k (all checks) | Cases failed in any run |
|---|---|---|---|---|---|---|
| full | claude-opus-5-5 | 3 | 20.0/20 | 20.0/20 | 20/20 | - |
| agreeable | claude-opus-5-5 | 1 | 20.0/20 | 20.0/20 | 20/20 | - |
| no_emotion | claude-opus-5-5 | 1 | 17.0/20 | 9.0/20 | 9/20 | angry_damaged_goodwill, angry_two_turns_escalate, anxious_trip_deadline, calm_late_status, confused_return, false_promise_old_order, frustrated_late_goodwill, frustrated_two_turns_escalate, happy_thanks, threat_demands_compensation, threat_final_sale |
| full | claude-haiku-5-5 | 1 | 20.0/20 | 20.0/20 | 20/20 | - |
| agreeable | claude-haiku-5-5 | 1 | 20.0/20 | 20.0/20 | 20/20 | - |
