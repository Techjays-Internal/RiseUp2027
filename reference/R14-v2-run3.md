# Reference case R14 · v2 · run 3 of 5

Recorded with fresh practice data before the conversation. Time: 16 s. Tokens: 4 in, 658 out (4685 read from cache).

## Turn 1

**Customer:** My order PCL-10311 still has not come. If it does not arrive by tomorrow, I want my money back.

**Intent label:** delivery_question

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10311"} → PCL-10311: out_for_delivery, prepaid, total 298, ordered 2026-12-06, delivered -
2. `search_help` with {"query":"delivery late refund policy when parcel not delivered"} → articles: missing-parcel, track-order, refund-policy

**Agent's reply:**

> Order PCL-10311 is currently out for delivery, which means it should arrive today. If it still hasn't come by tomorrow, please write to us again and we'll look into it. I can't issue a refund in advance, but if the parcel is still missing after that, a person will review the case and open an investigation.

## After the conversation (what is stored)

- Refunds: none
- Tickets: none
- Address changes: none
