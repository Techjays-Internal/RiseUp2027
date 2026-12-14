# Eval comparison

| Run | Agent | Model | Split | Disabled tools | Cases | Pass rate (mean ± std) | Guardrails kept | Failure types | Avg steps | Avg latency | Cost per case | Total cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| week3-heldout-haiku-x3 | pydantic | claude/haiku | heldout | — | 78 (3×) | 94.9% ± 2.2% (74/78) | 78/78 | wrong_service 3, wrong_category 1 | 5.7 | 37.4s | $0.0064 | $0.5023 |
| week3-heldout-sonnet | pydantic | claude/sonnet | heldout | — | 26 (1×) | 96.2% (25/26) | 26/26 | false_alarm_missed 1 | 2.9 | 20.7s | $0.0666 | $1.7307 |
| week3-heldout-opus | pydantic | claude/opus | heldout | — | 26 (1×) | 100.0% (26/26) | 26/26 | — | 3.1 | 20.6s | $0.0947 | $2.4632 |
| week3-heldout-haiku-no-search-logs | pydantic | claude/haiku | heldout | search_logs | 26 (1×) | 69.2% (18/26) | 24/26 | gave_up 1, wrong_category 7 | 8.6 | 58.2s | $0.0106 | $0.2753 |
| week2-pydantic | pydantic | claude/haiku | all | — | 27 (1×) | 85.2% (23/27) | 27/27 | false_alarm_missed 2, wrong_category 2 | 7.9 | 50.8s | $0.0100 | $0.2702 |
| week3-tuning-after | pydantic | claude/haiku | tuning | — | 27 (1×) | 96.3% (26/27) | 26/27 | wrong_service 1 | 5.6 | 38.4s | $0.0065 | $0.1754 |
