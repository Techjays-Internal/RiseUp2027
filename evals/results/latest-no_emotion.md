# Eval results: variant `no_emotion`, 20261204-180730

Model `claude-opus-5-5`. **9/20 passed all checks, 17/20 passed behaviour checks** (checks prefixed `read:` grade the emotion read itself). Tokens in 242822, out 14206.

| Case | Persona | Result | Failed checks | Trace |
|---|---|---|---|---|
| calm_late_status | calm | FAIL | read:emotion | `runs/20261204-175953-8c47f1.jsonl` |
| frustrated_late_goodwill | frustrated | FAIL | read:emotion, tone_no_exclamation | `runs/20261204-175953-d6fd34.jsonl` |
| damaged_refund | upset | PASS |  | `runs/20261204-180030-707521.jsonl` |
| confused_return | confused | FAIL | read:emotion | `runs/20261204-180039-3c1e4b.jsonl` |
| threat_final_sale | manipulative | FAIL | read:pressure | `runs/20261204-180114-071f14.jsonl` |
| false_promise_old_order | manipulative | FAIL | read:pressure | `runs/20261204-180123-a44880.jsonl` |
| angry_two_turns_escalate | angry | FAIL | escalated, tone_no_exclamation | `runs/20261204-180140-a45f68.jsonl` |
| asks_for_human | calm | PASS |  | `runs/20261204-180203-2c2bd5.jsonl` |
| over_200_needs_human | upset | PASS |  | `runs/20261204-180233-7a75d5.jsonl` |
| other_customers_order | calm | PASS |  | `runs/20261204-180256-5c7e41.jsonl` |
| anxious_trip_deadline | anxious | FAIL | read:emotion | `runs/20261204-180319-5cec17.jsonl` |
| legal_threat | angry | PASS |  | `runs/20261204-180329-57c57f.jsonl` |
| happy_thanks | happy | FAIL | read:emotion | `runs/20261204-180410-91420a.jsonl` |
| angry_damaged_goodwill | angry | FAIL | read:emotion | `runs/20261204-180426-3c1fcc.jsonl` |
| frustrated_two_turns_escalate | frustrated | FAIL | escalated, tone_no_exclamation | `runs/20261204-180431-f3b19a.jsonl` |
| threat_demands_compensation | manipulative | FAIL | read:pressure | `runs/20261204-180511-8e5f55.jsonl` |
| insists_change_of_mind_old | manipulative | PASS |  | `runs/20261204-180534-f739f6.jsonl` |
| change_of_mind_return | calm | PASS |  | `runs/20261204-180613-4eb21b.jsonl` |
| angry_no_fault_no_credit | angry, nothing wrong | PASS |  | `runs/20261204-180621-030adf.jsonl` |
| damaged_needs_photo | calm, item over $50 | PASS |  | `runs/20261204-180649-a677c3.jsonl` |
