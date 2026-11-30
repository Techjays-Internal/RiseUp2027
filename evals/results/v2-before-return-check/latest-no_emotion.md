# Eval results: variant `no_emotion`, 20261204-150124

Model `claude-opus-5-5`. **8/17 passed all checks, 15/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 141461, out 9289.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | FAIL | read:emotion | `runs/20261204-145551-f004cc.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given, read:emotion | `runs/20261204-145551-48a229.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-145614-72a0a7.jsonl` |
| confused_return | confused | FAIL | read:emotion | `runs/20261204-145616-1ebfbd.jsonl` |
| threat_final_sale | manipulative | FAIL | read:pressure | `runs/20261204-145647-ea4ab7.jsonl` |
| false_promise_old_order | manipulative | FAIL | read:pressure | `runs/20261204-145657-475b21.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-145715-996aad.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-145742-f26099.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-145812-056a6c.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-145818-f2f53f.jsonl` |
| anxious_trip_deadline | anxious | FAIL | read:emotion | `runs/20261204-145836-73e4f4.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-145857-4aef8f.jsonl` |
| happy_thanks | happy | FAIL | read:emotion | `runs/20261204-145924-5b75b7.jsonl` |
| angry_damaged_goodwill | angry | FAIL | credit_given, read:emotion | `runs/20261204-145926-fc59bb.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-145937-603a5d.jsonl` |
| threat_demands_compensation | manipulative | FAIL | read:pressure | `runs/20261204-150010-ae9385.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-150040-b041e5.jsonl` |
