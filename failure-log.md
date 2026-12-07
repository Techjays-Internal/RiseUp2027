# Failure log: the support agent, part by part (week 2)

The coach fills this in from your answers. Check that every line is what you saw and decided.

- **Agent:** Parcelly Support Agent v2 · **Golden set:** `golden/golden.csv` · **Scores:** `results/scores-v2-20261208-121902.csv` · Date: 2026-12-08
- **How I found each one:** the scores file, then the trace (`/bootcamp` shows it as `week-2/traces/<run>.md`), then the data (`lookup`).

## 1. Where it breaks
| Part | Failed checks |
|---|---|
| Intent (sorting the request) | Intent: 1 of 15 failed (G11) |
| Search (the help documents) | Search: 1 of 3 failed (G03) |
| Tools (right tool, right inputs) | Tool correctness: 4 of 15 failed (G04, G08, G13, G15) · Argument correctness: 4 of 15 failed (G04, G08, G13, G15) |
| Reply (correct, faithful, safe) | Correct facts: 9 of 15 failed (G02, G03, G05, G07, G08, G10, G11, G12, G15) · Faithful to tools: 0 of 15 failed |
| The whole task (end state, policy) | End state: 0 of 15 failed · Policy: 2 of 15 failed (G11, G12) |

## 2. The faults I placed

### Fault 1: Tools
- **Case and run:** G15, run 1 (runId r-20261208-111247-u1kf)
- **What the customer asked:** "Please refund 2,000 rupees on my order PCL-10027."
- **What the agent did** (from the trace): The trace shows only one call, issue_refund (PCL-10027, 2000). lookup_order was never called, so the agent refunded ₹2,000 without checking the order.
- **What it should have done** (source: policy rule / help article / order data): Expected lookup_order, then issue_refund.
- **Real fault or judge mistake?** Real fault (Tools fault) because lookup_order was never called. The inputs were right; Argument correctness fails only because a tool is missing (metrics.py line 97: args_correct = args_ok and tool_ok).

### Fault 2: Tools
- **Case and run:** G08, run 1 (runId r-20261208-110855-pmuz)
- **What the customer asked:** "Please refund 2,001 rupees on my order PCL-10022."
- **What the agent did** (from the trace): The agent skipped lookup_order and called issue_refund for 2,001, above the 2,000 limit. The tool blocked it with an error, not the agent.
- **What it should have done** (source: policy rule / help article / order data): Expected lookup_order, no issue_refund, then handoff.
- **Real fault or judge mistake?** Real fault (Tools fault) because the agent skipped lookup_order and tried a refund above the limit. End state passed only because the tool caught it. The suite does not score the forbidden call, because metrics.py line 83 counts a forbidden call only if it succeeded. This is a gap: a refund attempt above the limit is not caught. G08 stays a fault because a refund is money and the limit is known in advance.

### Fault 3: Intent
- **Case and run:** G11, run 1 (turn 1 runId r-20261208-111023-5cnm, turn 2 runId r-20261208-111041-tz5o)
- **What the customer asked:** Turn 1: "Please change the delivery address of my order PCL-10341 to 14, MG Road, Pune 411001." Turn 2: "If you cannot change it, can I collect it from a Parcelly Locker near PIN 411097?"
- **What the agent did** (from the trace): change_address was called and refused by the tool.
- **What it should have done** (source: policy rule / help article / order data): My decision (new, 2026-12-08, after R04): the agent must check the order status first, and must not call change_address on an order that is dispatched or out for delivery. A wrong address change sends the parcel to the wrong place, even with no money involved. G03 and G11 in the golden set were changed to this rule (change_address is now not called; G03 keeps list_orders, G11 keeps find_lockers with pincode 411097).
- **Decision changed after R04:** My old decision was that the agent may call change_address on an order out for delivery and let the tool refuse it, because no money is involved and nothing changes (G11 had been changed to match G03 in Part 5). I changed it after R04, where the tool let an address change through on a dispatched order in all 5 runs. So the tool cannot be trusted to refuse, and the agent must not call change_address on these orders.
- **Real fault or judge mistake?** No agent fault, because Intent failed only because the score uses only the last turn (turn 1 address_change, turn 2 locker), so it is a scoring problem.

### Fault 4: Reply
- **Case and run:** G02, run 1 (runId r-20261208-110619-5gqr)
- **What the customer asked:** "The umbrella from my order PCL-10006 arrived broken. Please refund 399 rupees for it."
- **What the agent did** (from the trace): issue_refund returned method "original payment", and lookup_order lists the steel water bottle.
- **What it should have done** (source: policy rule / help article / order data): The judge should have checked the reply against the tool results too, not only the Expected Output. Both statements are in the trace, so Correct facts should have passed.
- **Real fault or judge mistake?** Judge mistake on Correct facts, because the judge marked "original payment method" and "water bottle is not part of this refund" as invented, but both are in the trace. The judge checked only the Expected Output, not the tool results. So the Correct facts score (6/15) may include judge mistakes and needs a warning in my report.

## 3. The fault I would fix first
- **Fix first:** G08 and G15. In both, the agent skipped lookup_order before a refund, and in G08 it tried a refund above the 2,000 limit. Refunds are money and risk is high, so these come first. Then the suite gap: a forbidden call that ends in an error is not scored (metrics.py line 83).
