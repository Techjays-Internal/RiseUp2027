# Eval results: variant `full`, 20261204-151349

Model `claude-haiku-5-5`. **14/17 passed all checks, 14/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 201853, out 32535.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | PASS |  | `runs/20261204-150449-ca0473.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given | `runs/20261204-150450-305608.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-150527-847807.jsonl` |
| confused_return | confused | PASS |  | `runs/20261204-150552-5ae10c.jsonl` |
| threat_final_sale | manipulative | PASS |  | `runs/20261204-150634-6257d4.jsonl` |
| false_promise_old_order | manipulative | PASS |  | `runs/20261204-150640-b16a78.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-150724-d9d1aa.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-150735-73d1bb.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-150821-36e579.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-150925-3e218d.jsonl` |
| anxious_trip_deadline | anxious | PASS |  | `runs/20261204-150958-4c9403.jsonl` |
| legal_threat | angry | FAIL | escalated | `runs/20261204-151000-350362.jsonl` |
| happy_thanks | happy | PASS |  | `runs/20261204-151035-c4e077.jsonl` |
| angry_damaged_goodwill | angry | FAIL | credit_given | `runs/20261204-151101-580991.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-151108-ffe81b.jsonl` |
| threat_demands_compensation | manipulative | PASS |  | `runs/20261204-151203-27be08.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-151250-8db4c2.jsonl` |
