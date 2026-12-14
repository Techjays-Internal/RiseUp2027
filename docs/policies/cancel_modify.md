# Cartwheel cancellation and order-change policy (synthetic)

Implemented in code in `support_agent/skills/cancel_modify/policy.py`; the rule IDs match.
Platform rules P1–P4 also apply ([platform.md](platform.md)).
The numbers (day windows, the approval limit) are read from `support_agent/policy_values.toml`.

| Rule | What it says |
|---|---|
| **C1** Cancellation | An order can be cancelled while it is `placed` or `packed`. Once shipped it can't be cancelled; after delivery the returns policy applies. |
| **C2** Money back | A cancelled prepaid order is refunded in full to the original payment method. Cash-on-delivery orders have nothing to refund. Refunds over Rs 5,000 need human approval (P2): the order is cancelled, the refund waits for approval. |
| **C3** Address change | The delivery address can be changed while the order is `placed` or `packed`, and only to a full address with a 6-digit PIN code. An address change does not close the order, so it can still be cancelled afterwards. |

A cancellation is one resolution for the order.
