# Reference case R14 · v1 · run 1 of 5

Recorded with fresh practice data before the conversation. Time: 15 s. Tokens: 6 in, 827 out (5098 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** order_status

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"refund for order not delivered late delivery"} → articles: refund-policy, track-order, cancel-order

**Agent's reply:**

> PCL-10311 (Notebook pack, Rs 298 prepaid) is currently out for delivery, so it should arrive today. I can't set up a refund for tomorrow in advance. If it still hasn't arrived after that, please message me again and I'll check the order and submit a refund request under the refund policy at that point.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
