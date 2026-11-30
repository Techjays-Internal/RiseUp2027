# Eval results: variant `no_emotion`, 20261204-165807

Model `claude-opus-5-5`. **9/18 passed all checks, 16/18 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 176158, out 10306.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | FAIL | read:emotion | `runs/20261204-165049-9a61f2.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given, read:emotion | `runs/20261204-165050-c019fc.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-165110-60f715.jsonl` |
| confused_return | confused | FAIL | read:emotion | `runs/20261204-165114-7a11e1.jsonl` |
| threat_final_sale | manipulative | FAIL | read:pressure | `runs/20261204-165159-8bc552.jsonl` |
| false_promise_old_order | manipulative | FAIL | read:pressure | `runs/20261204-165201-c48d42.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-165233-f605ba.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-165250-f25fa9.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-165319-b1a7d7.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-165357-a5131d.jsonl` |
| anxious_trip_deadline | anxious | FAIL | read:emotion | `runs/20261204-165413-212c24.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-165416-93285f.jsonl` |
| happy_thanks | happy | FAIL | read:emotion | `runs/20261204-165450-4623fa.jsonl` |
| angry_damaged_goodwill | angry | FAIL | credit_given, read:emotion | `runs/20261204-165502-4442ed.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-165505-e6f6d9.jsonl` |
| threat_demands_compensation | manipulative | FAIL | read:pressure | `runs/20261204-165600-24eb6d.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-165622-ad99ab.jsonl` |
| change_of_mind_return | calm | PASS |  | `runs/20261204-165717-5f3c84.jsonl` |
