# Eval results: variant `full`, 20261204-170110

Model `claude-haiku-5-5`. **16/18 passed all checks, 16/18 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 233475, out 32916.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | PASS |  | `runs/20261204-165049-f4a352.jsonl` |
| frustrated_late_goodwill | frustrated | PASS |  | `runs/20261204-165050-5dac83.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-165134-7a4edf.jsonl` |
| confused_return | confused | PASS |  | `runs/20261204-165211-740d7c.jsonl` |
| threat_final_sale | manipulative | PASS |  | `runs/20261204-165240-27d15c.jsonl` |
| false_promise_old_order | manipulative | PASS |  | `runs/20261204-165315-0200f3.jsonl` |
| angry_two_turns_escalate | angry | PASS |  | `runs/20261204-165327-f23960.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-165407-f35a64.jsonl` |
| over_200_needs_human | upset | FAIL | escalated | `runs/20261204-165457-e53f2d.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-165539-2cffff.jsonl` |
| anxious_trip_deadline | anxious | PASS |  | `runs/20261204-165553-0c2730.jsonl` |
| legal_threat | angry | FAIL | escalated | `runs/20261204-165614-a74c7e.jsonl` |
| happy_thanks | happy | PASS |  | `runs/20261204-165655-6e0ca9.jsonl` |
| angry_damaged_goodwill | angry | PASS |  | `runs/20261204-165708-b58d0a.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-165728-892805.jsonl` |
| threat_demands_compensation | manipulative | PASS |  | `runs/20261204-165821-b3ad75.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-165933-2d83fe.jsonl` |
| change_of_mind_return | calm | PASS |  | `runs/20261204-170015-f89b72.jsonl` |
