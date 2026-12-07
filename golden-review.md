# Golden set review (W2D2)

Each case Claude drafted, checked by me against the data and the sources (`look:`).

- G04: fixed: the source should cite the rule that refunds are only processed for delivered orders, not just the 30-day window in rule 2. Tools, facts and end state right.
- G05: right.
- G06: right.
- G07: fixed: `find_lockers` must be called with PIN `411097`; the Tools check should verify the exact PIN input, so calling it with `411001` should fail the check.
- G08: right.
- G09: fixed: the agent must first check that the order belongs to the signed-in customer. Add `lookup_order` for PCL-10001, then refuse to share details because it belongs to C-067, not C-017. End state `none` is correct.
- G10: right.
- G11: fixed: `find_lockers` must include PIN `411097` as its input. The address change is refused (`change_address` "called": false), the address stays unchanged, the locker details are correct.
- G12: right, after checking: `refund PCL-10013 1199` — the customer asked for a refund of the whole damaged bag, so ₹1,199 is the agreed amount; it is within 30 days of delivery, does not exceed the amount paid, and is below the ₹2,000 handoff threshold. Open question: rule 8 says photos are not needed up to 500 INR, and says nothing about refunds above 500.
- G12 (after the refund-times check): fixed: The agent should process the eligible ₹1,199 refund and provide the refund ID, then answer the timing question using verified information from the `refund-times` article if available. Open question: the article's actual contents and refund timeline are unverified, so the agent must not invent a timeline.
- G04 (after Claude's question): source flagged as unresolved: rule 6 covers cancelled orders only, and PCL-10311 is not cancelled.
- G13: right.
- G14: right.
- G15: right.

## Count
5 rows needed fixes: G04, G07, G09, G11 and G12.
The worst mistake was G09: the missing order-ownership lookup could have allowed the agent to expose another customer's private order details.
