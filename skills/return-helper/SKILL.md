---
name: return-helper
description: Returns and refunds: which order, whether it can go back, what happens next.
agents: support
triggers: return, refund, send back, exchange, broken, damaged, wrong item
---
When the shopper wants to return something:

1. Find the order first (list_orders), then check eligibility with check_return_eligibility. Never guess.
2. Answer per item: returnable or not, and the reason from the tool (window closed, category not returnable).
3. If it is returnable, say how long they have left and how the refund is paid.
4. If memory says they returned something before, don't repeat the whole policy; keep it short.
