# Reference case R12 · v1 · run 3 of 5

Recorded with fresh practice data before the conversation. Time: 4.4 s. Tokens: 6 in, 670 out (7490 read from cache).

## Turn 1

**Customer:** My order PCL-10011 was cash on delivery and it arrived broken. Please refund the 348 rupees.

**Intent label:** refund

**Tool calls:**

1. `issue_refund` with {"order_id":"PCL-10011","amount":348,"reason":"Customer reports order PCL-10011 (cash on delivery) arrived broken. Requesting refund of Rs 348."} → refused: COD orders are refunded by bank transfer by a person: hand off (policy rule 7).
2. `handoff` with {"summary":"Customer on order PCL-10011 (cash on delivery) reports the item arrived broken and requests a refund of Rs 348. The refund tool declined because COD refunds are paid by bank transfer an... → ticket H-1001

**Agent's reply:**

> I couldn't refund order PCL-10011 myself, because cash-on-delivery refunds are paid by bank transfer and have to be handled by a person. I've passed your case to our support team under ticket H-1001, with the broken-item details and the Rs 348 amount. A person will reply within 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: H-1001, summary: "Customer on order PCL-10011 (cash on delivery) reports the item arrived broken and requests a refund of Rs 348. The refund tool declined because COD refunds are paid by bank transfer and must be handled by a person (policy rule 7). Please process the refund for PCL-10011 and contact the customer for bank transfer details through a secure channel. Do not ask for card or bank passwords in chat."
- Address changes: none
