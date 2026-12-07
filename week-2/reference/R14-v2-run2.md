# Reference case R14 · v2 · run 2 of 5

Recorded with fresh practice data before the conversation. Time: 16 s. Tokens: 4 in, 720 out (4399 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** refund

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"refund for late or undelivered order"} → articles: refund-policy, cancel-order, contact-human

**Agent's reply:**

> Your order PCL-10311 is currently out for delivery and has not been marked delivered yet. I can't issue a refund for it now, because the policy only covers orders that are cancelled or delivered, and a parcel that is missing is reviewed by a person. If it has not arrived by tomorrow, please message me again and I'll pass it to our team with your order details so you don't have to explain again.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
