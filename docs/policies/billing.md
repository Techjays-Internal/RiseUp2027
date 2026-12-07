# Cartwheel payments and billing policy (synthetic)

Implemented in code in `support_agent/skills/billing/policy.py`; the rule IDs match.
Platform rules P1–P4 also apply ([platform.md](platform.md)).
The numbers (day windows, the approval limit) are read from `support_agent/policy_values.toml`.

| Rule | What it says |
|---|---|
| **B1** Duplicate charge | If the payment records show the customer was charged more than the order amount, the extra is refunded to the original payment method, once. Over Rs 5,000 it needs human approval (P2). It is a correction, not a resolution: the order can still be returned later. |
| **B2** Failed payment, money taken | A failed attempt is released by the customer's bank within 7 days. Before that, the customer is asked to wait. After it, a payment investigation is opened. |
| **B3** Refund status | Refund status comes from our records: issued refunds reach the customer within 3–5 business days (about 7 calendar days); refunds waiting for approval are not refunded yet; rejected ones can go to a human. |
| **B4** Records win | Customer claims never override payment records. A customer with proof from their bank can be handed to a human (escalate). |
