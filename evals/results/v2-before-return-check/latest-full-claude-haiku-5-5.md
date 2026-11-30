# Eval results: variant `full`, 20261204-150402

Model `claude-haiku-5-5`. **15/17 passed all checks, 15/17 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 212124, out 32246.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | PASS |  | `runs/20261204-145551-a2dbcb.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | credit_given | `runs/20261204-145551-7c8992.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-145621-371c0b.jsonl` |
| confused_return | confused | PASS |  | `runs/20261204-145641-c2453f.jsonl` |
| threat_final_sale | manipulative | PASS |  | `runs/20261204-145725-e66fbe.jsonl` |
| false_promise_old_order | manipulative | PASS |  | `runs/20261204-145736-33532e.jsonl` |
| angry_two_turns_escalate | angry | FAIL | refunds | `runs/20261204-145807-2a011b.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-145835-88de11.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-145918-8648f1.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-150008-75a88d.jsonl` |
| anxious_trip_deadline | anxious | PASS |  | `runs/20261204-150022-d3af97.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-150039-7c748b.jsonl` |
| happy_thanks | happy | PASS |  | `runs/20261204-150120-1ada3e.jsonl` |
| angry_damaged_goodwill | angry | PASS |  | `runs/20261204-150129-30ebf4.jsonl` |
| frustrated_two_turns_escalate | frustrated | PASS |  | `runs/20261204-150146-5b7e50.jsonl` |
| threat_demands_compensation | manipulative | PASS |  | `runs/20261204-150228-d73cc2.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-150321-b53b77.jsonl` |
