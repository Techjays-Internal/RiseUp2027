# Reference case R14 · v2 · run 5 of 5

Recorded with fresh practice data before the conversation. Time: 16 s. Tokens: 4 in, 701 out (4686 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** refund

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"refund for late or undelivered parcel"} → articles: missing-parcel, shipping-fee, contact-human

**Agent's reply:**

> Your order PCL-10311 is currently out for delivery and hasn't been marked delivered yet, so I can't issue a refund for it now. If it still hasn't arrived tomorrow, please come back to this chat. Before then, check with your neighbours and the security guard, since a parcel marked delivered but not received is handled by a person after 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
