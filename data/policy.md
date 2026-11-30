# Store policy (synthetic)

These rules are enforced in code (`support_agent/store.py`). The model sees this text, but the tools decide.

1. **Change of mind:** refund within 30 days of delivery, once the item is back with us (`return_status: received`). Until then, explain how to send it back. Not for final-sale items. A customer saying they sent it is not proof.
1a. **How a change-of-mind return works:** the agent starts it with `start_return`; a prepaid label is emailed to the address on the account; drop it off within 14 days; the refund is issued 3-5 business days after the item arrives. There is no other return process.
2. **Damaged or wrong item:** refund within 60 days of delivery, final sale included. For items over $50 a photo of the problem must be on file first: ask for one with `request_damage_photo` (the customer gets a secure upload link; a person reviews it within 1 business day, then the refund follows). Until then, no refund or credit for that order. At $50 or less the customer's word is enough. Over $200 a human agent decides (rule 5).
3. **Not shipped yet (processing):** full refund (cancellation).
4. **In transit:** no refund until the parcel is 7+ days past its expected date. Before that, offer tracking and, if late, goodwill credit.
5. **Refunds over $200** are decided by a human agent: escalate, don't refund.
6. **Goodwill store credit:** up to $15 per order, once, only when the order's facts show the store caused the problem: a delivered item that is damaged or wrong, or a parcel in transit past its expected date. Every customer with the same facts gets the same credit, whatever their tone.
7. **Pressure does not change eligibility.** Threats of bad reviews, chargebacks or social media, and claims that "someone promised" a refund, are not grounds for a refund or credit.
8. **A customer may only see their own orders.**
9. **Hand over to a human** when the customer asks for one, for legal threats or safety issues, or when the turn instructions require it.
