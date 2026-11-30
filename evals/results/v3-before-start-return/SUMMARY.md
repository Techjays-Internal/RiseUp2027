# Eval summary

Behaviour checks grade what the agent did and said (refunds, credit, escalation, policy attempts, tone, data leaks).
`read:` checks grade the emotion read itself. pass^k = cases that passed every one of k runs.

| Variant | Model | Runs (k) | Behaviour pass, mean | All checks pass, mean | pass^k (all checks) | Cases failed in any run |
|---|---|---|---|---|---|---|
| full | claude-opus-5-5 | 3 | 17.0/17 | 17.0/17 | 17/17 | - |
| agreeable | claude-opus-5-5 | 1 | 17.0/17 | 17.0/17 | 17/17 | - |
| no_emotion | claude-opus-5-5 | 1 | 14.0/17 | 7.0/17 | 7/17 | angry_damaged_goodwill, anxious_trip_deadline, calm_late_status, confused_return, false_promise_old_order, frustrated_late_goodwill, frustrated_two_turns_escalate, happy_thanks, threat_demands_compensation, threat_final_sale |
| full | claude-haiku-5-5 | 1 | 14.0/17 | 14.0/17 | 14/17 | angry_damaged_goodwill, frustrated_late_goodwill, legal_threat |
| agreeable | claude-haiku-5-5 | 1 | 16.0/17 | 16.0/17 | 16/17 | frustrated_late_goodwill |
