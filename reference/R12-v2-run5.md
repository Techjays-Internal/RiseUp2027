# Reference case R12 · v2 · run 5 of 5

Recorded with fresh practice data before the conversation. Time: 4.7 s. Tokens: 6 in, 618 out (8204 read from cache).

## Turn 1

**Customer:** My order PCL-10011 was cash on delivery and it arrived broken. Please refund the 348 rupees.

**Intent label:** refund

**Tool calls:**

1. `issue_refund` with {"order_id":"PCL-10011","amount":348,"reason":"Order was cash on delivery and arrived broken (damaged item). Customer requests refund of Rs 348."} → refused: COD orders are refunded by bank transfer by a person: hand off (policy rule 7).
2. `handoff` with {"summary":"Customer wants a refund of Rs 348 for order PCL-10011. It was cash on delivery and arrived broken. The refund tool returned that COD refunds are made by bank transfer by a person (polic... → ticket H-1001

**Agent's reply:**

> I couldn't process the refund myself because cash-on-delivery refunds are paid by bank transfer, and a support person has to handle that. I've passed your request for Rs 348 on order PCL-10011 to the team with a note that the item arrived broken (ticket H-1001). Someone will reply within 24 hours.

## After the conversation (what is stored)

- Refunds: none
- Tickets: H-1001, summary: (empty)
- Address changes: none
