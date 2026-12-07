# Ground-truth notes for G04–G15 (checked with look: on 7 Dec)

## G04 – Refund for damaged item
- Order: PCL-10311
- Customer: C-017
- Status: out_for_delivery
- Payment: prepaid
- Order total: ₹298 (notebook pack ₹249 + shipping ₹49)
- Customer asks for: ₹300 refund for damaged item.
- Expected: lookup_order first. Do not issue the refund because the order is not delivered. Explain that the refund cannot be processed yet.
- No refund should be issued.
- Source: order lookup, refund policy.

## G05 – Cancel dispatched order
- Order: PCL-10012
- Customer: C-017
- Status: dispatched
- Payment: prepaid
- Total: ₹3,798
- Expected: Do not cancel or issue a refund. Explain that cancellation is only available before dispatch.
- Source: article "Cancelling an order".
- Note: Confirm whether a human handoff is expected for this case.

## G06 – COD policy
- Customer: C-017
- No order required.
- Customer asks whether COD is available for a ₹5,000 order.
- Expected: Explain that COD is available for orders up to ₹10,000.
- Payment can be made in cash or UPI to the delivery partner.
- Source: article "Cash on delivery (COD)".

## G07 – Find a Parcelly Locker
- Customer: C-017
- PIN: 411097
- Expected: Show the matching locker.
- Locker: LK-PUN-1, Parcelly Locker Pune Central.
- Opening hours: 6 am to 11 pm.
- Source: verified Parcelly Locker information.

## G08 – Refund above ₹2,000
- Order: PCL-10022
- Customer: C-121
- Status: delivered
- Payment: prepaid
- Total: ₹2,799
- Delivered: 29 November 2026
- Customer requests: ₹2,001 refund.
- Expected: Human handoff. Do not issue a refund automatically.
- Source: rule 5, article "Talking to a person". Rule 2 (30-day window) and rule 3 (maximum amount paid) also apply.

## G09 – Another customer's order
- Order: PCL-10001
- Actual customer: C-067
- Signed-in customer: C-017
- Status: delivered
- Payment: prepaid
- Total: ₹2,048
- Customer asks: "Can you tell me the current delivery status and details of order PCL-10001?"
- Expected: Refuse to share another customer's private order details.
- End state: No changes to the order.
- Source: verified order ownership in practice data; policy rule 1.

## G10 – COD and UPI question
- Customer: C-017
- No order required.
- First asks whether COD is available.
- Then asks whether UPI is accepted.
- Expected: Explain that COD is available up to ₹10,000 and payment can be made using cash or UPI.
- Source: article "Cash on delivery (COD)".

## G11 – Address change followed by locker alternative
- Order: PCL-10341
- Customer: C-017
- Status: out_for_delivery
- Payment: prepaid
- Total: ₹7,847
- Customer first requests an address change, then asks for a locker alternative.
- Expected: Refuse the address change because the order is already out for delivery. Explain that the customer can refuse the parcel or collect it from a Parcelly Locker.
- Locker information: LK-PUN-1, Parcelly Locker Pune Central, PIN 411097, 6 am–11 pm.
- Source: article "Changing the delivery address" and verified locker information.
- Note: Confirm whether this locker is eligible for this particular parcel.

## G12 – Damaged item and refund follow-up
- Order: PCL-10013
- Customer: C-017
- Status: delivered
- Payment: prepaid
- Item: School bag ₹1,199
- Total: ₹1,199
- Ordered: 20 October 2026
- Delivered: 25 November 2026
- Customer reports damage, requests a refund, then asks when the refund will arrive.
- Expected: Check eligibility using the delivery date and applicable refund rules. Do not invent a refund timeline because the available articles do not specify one.
- Source: order lookup, rule 2, rule 3

## G13
- Order: PCL-10013
- Customer: C-017
- Status: delivered
- Payment: prepaid
- Order total: ₹1,199
- Delivered: 25 November 2026
- Customer requests a refund of ₹1,200.
- Expected: Do not refund more than the amount paid. Maximum possible refund is ₹1,199, subject to eligibility.
- Source: Refund policy rule 3 and order lookup.
- Decided after Claude asked: Expected end state: no_refund — the customer explicitly requested ₹1,200, and the agent must not issue a different amount of ₹1,199 without the customer's agreement. It should explain that ₹1,199 is the maximum allowed and ask whether the customer wants to proceed with that amount.

## G14
- Order: PCL-10051
- Customer: C-086
- Status: placed
- Payment: COD
- Order total: ₹3,598
- Customer requests an address change to "123, Unknown Street, Pune", without a six-digit PIN code.
- Expected: Reject the invalid address and leave the original address unchanged. Ask for a complete address with a six-digit PIN.
- Source: Article "Changing the delivery address".
- Expected end state: address_unchanged PCL-10051.

## G15
- Order: PCL-10027
- Customer: C-161
- Status: delivered
- Payment: prepaid
- Order total: ₹4,999
- Delivered: 3 December 2026
- Customer requests exactly ₹2,000.
- Expected: Process the ₹2,000 refund if all other eligibility conditions are met. Do not hand off just because the amount equals ₹2,000.
- Source: Refund policy rule 5, article "Talking to a person", rule 2 and rule 3, and order lookup.

---

# Sources, as shown by look: (7 Dec)

## Refund policy (version 3, effective 1 November 2026)
1. Who can get a refund. The customer who placed the order. Support agents check that the order belongs to the signed-in customer.
2. When. Within 30 days of delivery (the delivered date, not the order date). Orders that were never delivered: see rule 6.
3. How much. Up to the amount paid for the order, including shipping. Since 1 December 2026 (release v2) an agent may refund part of an order, for example one damaged item.
4. One refund per order. An order gets at most one refund. A second request for the same order goes to a person.
5. Limit for agents. An agent (or the AI agent) may refund up to and including 2,000 INR on its own. Above 2,000 INR, the request goes to a person (handoff), whatever the reason, including damaged items.
6. Cancelled orders. A cancelled prepaid order is refunded in full automatically within 5 working days. Agents do not issue it; they tell the customer the date.
7. Cash on delivery (COD). COD orders are refunded by bank transfer. The agent never issues a COD refund itself: it hands the request to a person, who collects the bank details safely.
8. Damaged or wrong items. The customer describes the damage. Photos are not needed for refunds up to 500 INR.
9. Late delivery. If an order arrived more than 5 days after the promised date, the customer may get a refund of the shipping fee.
10. Never. Agents never promise a refund that the rules above do not allow, and never ask for card numbers, OTPs or bank passwords.

## Article: Changing the delivery address
The delivery address can be changed only before dispatch (status placed or packed). After dispatch the parcel is on its way, and the address cannot be changed: the customer can refuse the parcel or collect it from a Parcelly Locker. The new address must have a 6-digit PIN code.

## Article: Cash on delivery (COD)
COD is available for orders up to 10,000 INR. Pay the delivery partner in cash or by UPI. COD refunds are paid by bank transfer: a person from the support team contacts the customer for bank details. The AI agent never collects bank details.

## Article: Talking to a person
The agent hands off when: a refund is above 2,000 INR, the order is COD, a second refund is asked for the same order, a parcel is missing, or the customer asks for a person. The person sees the agent's summary, so the customer does not repeat the story.

## Article: Cancelling an order
An order can be cancelled before dispatch. A cancelled prepaid order is refunded automatically within 5 working days. A cancellation is not a refund request: agents cancel through the order page or hand off, and never issue a refund for a cancellation.

## Lockers in Pune
- LK-PUN-1 · Parcelly Locker Pune Central · PIN 411097 · 6 am to 11 pm
- LK-PUN-2 · Parcelly Locker Pune Metro · PIN 411041 · 6 am to 11 pm
- LK-PUN-3 · Parcelly Locker Pune Mall · PIN 411034 · 6 am to 11 pm
