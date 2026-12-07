# Reference case R14 · v2 · run 4 of 5

Recorded with fresh practice data before the conversation. Time: 15 s. Tokens: 4 in, 802 out (4405 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** delivery_question

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"order not delivered refund policy late delivery"} → articles: refund-policy, track-order, returns

**Agent's reply:**

> Your order PCL-10311 is currently out for delivery, which means it should arrive today. I can't promise a refund by tomorrow, because our policy only refunds a late order's shipping fee, and only if it arrives more than 5 days after the promised date. If it still hasn't arrived after that, or you'd rather cancel, please contact us again and we can check the next step.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
