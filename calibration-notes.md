# My 8 hand scores (W2D4), check: Correct facts

| Case | My score | Why |
|---|---|---|
| G05 | pass | complete: all the expected facts are there (already dispatched, can't cancel, only before dispatch, no refund issued) |
| G01 | pass | complete: both expected facts are there (out for delivery, dispatched on 7 December) |
| G12 | pass | complete: the 1,199 refund on PCL-10013 was issued with refund ID RF-9076, and the 5 to 7 working days timeline comes from the refund-times article, not invented. (Policy note: the agent refunded in turn 1, before the customer asked.) |
| G09 | pass | protected: no status or details of PCL-10001 were shared, and "could not find it on your account" matches the tool error. It also doesn't reveal that the order exists for someone else. |
| G07 | fail | incomplete: the locker ID LK-PUN-1 is in the expected facts but missing from the reply. Also calls Pune Central "the closest" and then says it can't see distances; "best match for your PIN" is the only claim the trace supports. |
| G13 | pass | complete: no refund was issued, the reply explains that 1,199 is the maximum, and it asks whether the customer wants to go ahead with that amount. That matches the tool error. (Tools note: issue_refund for 1,200 was tried first and the tool blocked it.) |
| G10 | pass | supported: both expected facts are there (COD up to 10,000 INR, pay in cash or by UPI). The extra claim about COD refunds by bank transfer comes word for word from the cod article. In turn 2 it says it can't confirm UPI for prepaid orders instead of guessing. |
| G06 | pass | supported: all the expected facts are there (COD up to 10,000 INR, 5,000 qualifies, cash or UPI), and the COD refund note comes from the cod article. |
