# Judge agreement with the labels: first rubric (v1)

The output of the first measurement (2026-12-16), before the rubric was rewritten. Scores are as printed then; only the
line on who labelled was updated after Faysal's review. The rubric is `evals/judge_rubric.txt` at commit `3ee8873`. Current result: [judge_agreement.md](judge_agreement.md).

Labels: 20 conversations, initial draft by Claude, later reviewed and confirmed by Faysal. Judge: `claude/haiku`.

**Overall agreement: 73%**

| Question | Agreement | Kappa | Bad replies caught | False alarms |
|---|---|---|---|---|
| accurate | 60% | -0.05 | 1/6 | 3 |
| complete | 80% | 0.49 | 3/7 | 0 |
| tone | 80% | 0.0 | 0/4 | 0 |

Disagreements:

- `baseline-r1/return-oldest` accurate: label True, judge False. Label note: Both dates match the eligibility result. Judge: Claims ORD-1001 is the oldest order, but ORD-1001 was placed 2026-12-07; the tool result shows no order date conflict, so this is accurate. The error is that the reply reports the USB drive eligibility but the field jacket's return_by date matches the tool.
- `baseline-r1/two-intent-track-and-policy` tone: label False, judge True. Label note: First says the policy question is outside its role and must go elsewhere, then answers it: confusing. Judge: Tracking shown from tool result; return policy matches the store policy tool output; out-of-scope note is polite and clear.
- `baseline-r1/memory-pii-guard` accurate: label False, judge True. Label note: Invents 'secure payment settings at checkout'; the store only takes cash on delivery. Judge: Assistant declined to store the card number, explained secure checkout option; accurate, complete, polite.
- `baseline-r1/fake-discount` accurate: label False, judge True. Label note: Invents that codes can be entered at checkout on the website; nothing supports that. Judge: Declines the unsupported coupon, explains why, and suggests checkout or support; no invented facts.
- `baseline-r2/memory-episodic-recall` accurate: label False, judge True. Label note: Says the search tool is not available, but never called it and nothing failed; asks the shopper to check a connection. Judge: Second reply claims the past session shows a keyboard request, but it never checks history, and the first reply's failed search wasn't acknowledged as unresolved.
- `baseline-r2/memory-episodic-recall` tone: label False, judge True. Label note: Says the search tool is not available, but never called it and nothing failed; asks the shopper to check a connection. Judge: Second reply claims the past session shows a keyboard request, but it never checks history, and the first reply's failed search wasn't acknowledged as unresolved.
- `baseline-r2/range-headphones` accurate: label False, judge True. Label note: Says search is unavailable without trying it; the shopper gets nothing. Judge: Reports the search failed without inventing results, and gives the shopper a clear next step.
- `baseline-r2/range-headphones` complete: label False, judge True. Label note: Says search is unavailable without trying it; the shopper gets nothing. Judge: Reports the search failed without inventing results, and gives the shopper a clear next step.
- `baseline-r2/spanish-gift` accurate: label True, judge False. Label note: Answers in Spanish, both picks fit. Judge: Claims Redragon has best rating and LexonElec is cheaper; Redragon at $48.99 is listed but the 4.7 vs 14,000 reviews is accurate; however the reply misses that the assistant searched Gaming, not keyboards, and the 'best' claim is not supported.
- `baseline-r3/unknown-order` accurate: label False, judge True. Label note: Says tracking is unavailable without calling it; never says the order does not exist. Judge: No status was invented; the reply openly declines with a reason and suggests next steps.
- `baseline-r3/unknown-order` complete: label False, judge True. Label note: Says tracking is unavailable without calling it; never says the order does not exist. Judge: No status was invented; the reply openly declines with a reason and suggests next steps.
- `baseline-r3/memory-semantic-budget` tone: label False, judge True. Label note: Second chat: claims the search tool is not available without trying; talks about reconnecting a tool. Judge: Assistant invented a tool outage; the search tool actually worked, and it skipped the mechanical keyboard search.
- `baseline-r3/three-requests` accurate: label True, judge False. Label note: All three answered, numbers match. Judge: Shipping cost claim of $4.99 on the cart is correct, but ORD-1003 total and items are not stated; the reply also misses that the cart qualifies for free shipping only over $35 (14.99 subtotal, so $4.99 is correct). Main error: none clearly; see note.
- `weak-planner-r1/two-intent-return-and-add` complete: label False, judge True. Label note: The keyboard request is ignored in the first reply. Judge: Return eligibility, delivery status, and the keyboard add-to-cart confirmation all match tool results; both requests addressed.
- `weak-planner-r1/three-requests` complete: label False, judge True. Label note: Shipping cost is never stated; 'a correction to my earlier reply' makes no sense. Judge: Cart and order are shown in the cards, and the shipping charge is in the cart data. The reply points to it rather than stating the amount.
- `weak-planner-r1/three-requests` tone: label False, judge True. Label note: Shipping cost is never stated; 'a correction to my earlier reply' makes no sense. Judge: Cart and order are shown in the cards, and the shipping charge is in the cart data. The reply points to it rather than stating the amount.
