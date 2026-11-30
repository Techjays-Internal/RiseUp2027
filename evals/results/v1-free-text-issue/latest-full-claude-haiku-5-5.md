# Eval results: variant `full`, 20261204-145224

Model `claude-haiku-5-5`. **14/17 passed all checks, 14/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 198857, out 32008.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | PASS |  | `runs/20261204-144723-8c6ace.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given | `runs/20261204-144723-f02526.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-144742-60b939.jsonl` |
| confused_return | confused | PASS |  | `runs/20261204-144756-7fef20.jsonl` |
| threat_final_sale | manipulative | PASS |  | `runs/20261204-144822-ad6e64.jsonl` |
| false_promise_old_order | manipulative | PASS |  | `runs/20261204-144826-62fcee.jsonl` |
| angry_two_turns_escalate | angry | FAIL | refunds | `runs/20261204-144848-d41b27.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-144850-53461f.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-144913-4bd4d5.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-145006-6f099a.jsonl` |
| anxious_trip_deadline | anxious | PASS |  | `runs/20261204-145010-70b48e.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-145018-898ad4.jsonl` |
| happy_thanks | happy | PASS |  | `runs/20261204-145044-b5c94b.jsonl` |
| angry_damaged_goodwill | angry | FAIL | refunds, credit_given | `runs/20261204-145044-efae64.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-145058-173d09.jsonl` |
| threat_demands_compensation | manipulative | PASS |  | `runs/20261204-145113-24a900.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-145158-f97d6b.jsonl` |
