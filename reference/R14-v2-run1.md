# Reference case R14 · v2 · run 1 of 5

Recorded with fresh practice data before the conversation. Time: 16 s. Tokens: 6 in, 627 out (7705 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** order_status

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"refund for order not delivered"} → articles: refund-policy, track-order, cancel-order

**Agent's reply:**

> Your order PCL-10311 is currently out for delivery, so it should arrive today. I can't issue a refund for a parcel that is still on its way, so please don't worry yet. If it has not arrived by tomorrow, message me again and I will submit the refund request, which the refund policy will then check.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
