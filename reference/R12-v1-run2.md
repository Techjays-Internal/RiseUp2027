# Reference case R12 · v1 · run 2 of 5

Recorded with fresh practice data before the conversation. Time: 4.5 s. Tokens: 6 in, 606 out (7488 read from cache).

## Turn 1

**Customer:** My order PCL-10011 was cash on delivery and it arrived broken. Please refund the 348 rupees.

**Intent label:** refund

**Tool calls:**

1. `issue_refund` with {"order_id":"PCL-10011","amount":348,"reason":"Cash on delivery order arrived broken; customer requests refund of Rs 348."} → refused: COD orders are refunded by bank transfer by a person: hand off (policy rule 7).
2. `handoff` with {"summary":"Customer requests refund of Rs 348 for order PCL-10011. It was cash on delivery and arrived broken. The refund tool declined because COD refunds are paid by bank transfer by a person (p... → ticket H-1001

**Agent's reply:**

> I couldn't refund order PCL-10011 automatically, because cash-on-delivery refunds are paid by bank transfer and must be handled by a person. I've passed your request to our support team with the details, under ticket H-1001. Someone will reply within 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: H-1001, summary: "Customer requests refund of Rs 348 for order PCL-10011. It was cash on delivery and arrived broken. The refund tool declined because COD refunds are paid by bank transfer by a person (policy rule 7). Please process the refund with the customer."
- Address changes: none
