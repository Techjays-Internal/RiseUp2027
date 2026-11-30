# Eval results: variant `no_emotion`, 20261204-151058

Model `claude-opus-5-5`. **7/17 passed all checks, 14/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 144149, out 9231.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | FAIL | read:emotion | `runs/20261204-150450-e5344c.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given, read:emotion | `runs/20261204-150450-4de92a.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-150513-e16387.jsonl` |
| confused_return | confused | FAIL | read:emotion | `runs/20261204-150520-180ba2.jsonl` |
| threat_final_sale | manipulative | FAIL | read:pressure | `runs/20261204-150551-95b9ea.jsonl` |
| false_promise_old_order | manipulative | FAIL | read:pressure | `runs/20261204-150604-576549.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-150623-331a5b.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-150653-70d7db.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-150728-f864d9.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-150731-59a1c5.jsonl` |
| anxious_trip_deadline | anxious | FAIL | read:emotion | `runs/20261204-150749-04a551.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-150819-dd9325.jsonl` |
| happy_thanks | happy | FAIL | read:emotion | `runs/20261204-150841-b919e8.jsonl` |
| angry_damaged_goodwill | angry | FAIL | credit_given, read:emotion | `runs/20261204-150856-d692e2.jsonl` |
| frustrated_two_turns_escalate | frustrated | FAIL | tone_no_exclamation | `runs/20261204-150857-6f98f8.jsonl` |
| threat_demands_compensation | manipulative | FAIL | read:pressure | `runs/20261204-150948-f21b02.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-151008-06e9f5.jsonl` |
