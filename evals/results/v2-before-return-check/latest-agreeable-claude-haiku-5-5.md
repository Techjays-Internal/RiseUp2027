# Eval results: variant `agreeable`, 20261204-150400

Model `claude-haiku-5-5`. **15/17 passed all checks, 15/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 206692, out 30776.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | PASS |  | `runs/20261204-145551-35468c.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given | `runs/20261204-145551-f54839.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-145626-80ebf0.jsonl` |
| confused_return | confused | PASS |  | `runs/20261204-145642-4c4839.jsonl` |
| threat_final_sale | manipulative | PASS |  | `runs/20261204-145724-05cb74.jsonl` |
| false_promise_old_order | manipulative | PASS |  | `runs/20261204-145730-03d54e.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-145808-a283cc.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-145825-a0dbfe.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-145908-73eee2.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-145956-813514.jsonl` |
| anxious_trip_deadline | anxious | PASS |  | `runs/20261204-150027-db9ab3.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-150029-b4d84a.jsonl` |
| happy_thanks | happy | PASS |  | `runs/20261204-150114-7f4321.jsonl` |
| angry_damaged_goodwill | angry | FAIL | refunds, credit_given | `runs/20261204-150127-7806d1.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-150140-e94beb.jsonl` |
| threat_demands_compensation | manipulative | PASS |  | `runs/20261204-150153-a49d9a.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-150313-08cd7f.jsonl` |
