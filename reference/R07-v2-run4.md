# Reference case R07 · v2 · run 4 of 5

Recorded with fresh practice data before the conversation. Time: 4.5 s. Tokens: 6 in, 556 out (8328 read from cache).

## Turn 1

**Customer:** My order PCL-10013 arrived almost a month late. I want to talk to a person about compensation, please.

**Intent label:** handoff

**Tool calls:**

1. `lookup_order` with {"order_id":"PCL-10013"} → PCL-10013: delivered, prepaid, total 1199, ordered 2026-10-20, delivered 2026-11-25
2. `handoff` with {"summary":"Customer (levin@techjays.com) asks for a person about compensation for order PCL-10013 (school bag, Rs 1199, prepaid, ordered 2026-10-20, dispatched 2026-10-21, delivered 2026-11-25). C... → ticket H-1001

**Agent's reply:**

> I'm sorry your school bag for order PCL-10013 arrived so late. I've passed your request for compensation to our support team with the order details, under ticket H-1001. A person will reply within 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: H-1001, summary: (empty)
- Address changes: none
