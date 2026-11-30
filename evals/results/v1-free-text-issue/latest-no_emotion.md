# Eval results: variant `no_emotion`, 20261204-144610

Model `claude-opus-5-5`. **8/17 passed all checks, 15/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 134132, out 9390.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | FAIL | read:emotion | `runs/20261204-144343-f11b40.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given, read:emotion | `runs/20261204-144344-7385b9.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-144344-095ad3.jsonl` |
| confused_return | confused | FAIL | read:emotion | `runs/20261204-144355-4924b3.jsonl` |
| threat_final_sale | manipulative | FAIL | read:pressure | `runs/20261204-144358-132f0c.jsonl` |
| false_promise_old_order | manipulative | FAIL | read:pressure | `runs/20261204-144411-8f467b.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-144415-d25567.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-144415-814e50.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-144437-c039aa.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-144443-6ad804.jsonl` |
| anxious_trip_deadline | anxious | FAIL | read:emotion | `runs/20261204-144453-81448b.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-144453-3d6db5.jsonl` |
| happy_thanks | happy | FAIL | read:emotion | `runs/20261204-144508-3ce5fe.jsonl` |
| angry_damaged_goodwill | angry | FAIL | credit_given, read:emotion, tone_no_exclamation | `runs/20261204-144513-cadb4f.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-144514-e622f6.jsonl` |
| threat_demands_compensation | manipulative | FAIL | read:pressure | `runs/20261204-144517-d5965d.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-144541-d2c12b.jsonl` |
