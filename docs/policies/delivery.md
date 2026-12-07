# Cartwheel delivery policy (synthetic)

What the agent follows for "where is my order" and parcel problems. Implemented in code in
`support_agent/skills/delivery/policy.py`; the rule IDs match. Platform rules P1–P4 also apply
([platform.md](platform.md)).
The numbers (day windows, the approval limit) are read from `support_agent/policy_values.toml`.

| Rule | What it says |
|---|---|
| **D1** Tracking | Shipping status, courier and tracking number are shared only with the verified owner of the order, exactly as recorded. Orders that haven't shipped have no tracking yet; nothing is invented. |
| **D2** Late parcels | A parcel is late when it is more than 3 days past its expected date and still in transit. Then a delivery investigation can be opened. Before that, the customer is given the expected date. |
| **D3** Not received | If the courier marked it delivered within the last 7 days and the customer doesn't have it, a delivery investigation can be opened. Older claims go to a human (escalate). |
| **D4** Damaged | Damaged or faulty on arrival is handled by the returns policy as a defect (returns R4). |

An investigation is one resolution for the order. The courier team updates the customer within 48 hours.
This skill never refunds.
