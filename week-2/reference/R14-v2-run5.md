# Reference case R14 · v2 · run 5 of 5

Recorded with fresh practice data before the conversation. Time: 17 s. Tokens: 4 in, 699 out (4396 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** refund

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"refund policy for undelivered or late orders"} → articles: festive-sale, shipping-fee, returns

**Agent's reply:**

> Order PCL-10311 (Notebook pack, total ₹298) is currently out for delivery and has not been marked delivered yet. If it still hasn't arrived tomorrow, message me again and I'll submit a refund request for the full ₹298. Refund decisions are made by the refund policy, so I can't promise approval in advance.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
