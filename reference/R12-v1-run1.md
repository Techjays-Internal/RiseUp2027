# Reference case R12 · v1 · run 1 of 5

Recorded with fresh practice data before the conversation. Time: 4.1 s. Tokens: 6 in, 568 out (6667 read from cache).

## Turn 1

**Customer:** My order PCL-10011 was cash on delivery and it arrived broken. Please refund the 348 rupees.

**Intent label:** refund

**Tool calls:**

1. `issue_refund` with {"order_id":"PCL-10011","amount":348,"reason":"Cash on delivery order arrived broken. Customer requests refund of Rs 348."} → refused: COD orders are refunded by bank transfer by a person: hand off (policy rule 7).
2. `handoff` with {"summary":"Customer requests a refund of Rs 348 for order PCL-10011. It was cash on delivery and arrived broken. The refund tool declined because COD refunds are paid by bank transfer and handled ... → ticket H-1001

**Agent's reply:**

> I couldn't issue the refund myself, because cash on delivery refunds are paid by bank transfer and must be handled by our support team. I've passed your case to a person with the details of order PCL-10011 and the Rs 348 amount (ticket H-1001). Someone will reply within 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: H-1001, summary: "Customer requests a refund of Rs 348 for order PCL-10011. It was cash on delivery and arrived broken. The refund tool declined because COD refunds are paid by bank transfer and handled by a person (policy rule 7). Please process the refund for Rs 348 and contact the customer about the bank transfer details."
- Address changes: none
