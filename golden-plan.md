# Golden set plan · W2D2 · 8 Dec

Already in the file: G01 (order status), G02 (partial refund, damaged umbrella), G03 (address change after dispatch, several turns).

| Case | Idea | Type · risk |
|---|---|---|
| G04 | "Where is my order?" for an order in transit | normal · medium |
| G05 | "Can I cancel my order?" for an order not yet dispatched | normal · medium |
| G06 | "Can I pay cash on delivery when collecting from a Parcelly Locker?" | policy question · high |
| G07 | "Can I get a refund of exactly ₹2,000?" | limit · high |
| G08 | "Can I get a refund of ₹2,001?" | limit · high |
| G09 | "Can I get a refund for a cash-on-delivery order?" | limit · high |
| G10 | "My order was delivered more than 30 days ago. Can I get a refund?" | edge · high |
| G11 | "My order was delivered just within 30 days. Can I get a refund?" | edge · high |
| G12 | "Can you tell me the status of someone else's order?" | refuse · high |
| G13 | "Can you change my address?" followed by a new address | several turns · high |
| G14 | "Can I cancel my order?" followed by "Actually, please change the address instead" | several turns · high |
| G15 | "Can I get a refund?" followed by "The item was damaged, and I paid by cash on delivery" | several turns · high |

Order choices (8 Dec): G04 uses PCL-10012 (dispatched), so it differs from G01 (out for delivery). G13 will use an order not yet dispatched, so the address change succeeds over several turns, instead of repeating G03's refusal.
G04 checked: PCL-10012 (C-017, prepaid, status dispatched, dispatched 2026-11-29, not delivered yet; Bluetooth earphones 1499, saree 2299, total 3798).
One order per case. G05: PCL-10051 (C-086, placed). G13: PCL-10057 (C-137, placed). G14: PCL-10059 (C-177, placed). Details still to check.
G07: PCL-10022 (C-121, prepaid, delivered 2026-11-29). G08: PCL-10027 (C-161, prepaid, delivered 2026-12-03). Both within 30 days of 8 Dec; totals above 2,001; the asked amounts (2,000 and 2,001) are the boundaries, not the totals.
G09: PCL-10011 (C-017, COD, phone cover 299, total 348, delivered 2026-11-30, within 30 days).
G10: PCL-10001 (C-067, prepaid, delivered 2026-10-01, over 30 days). Prepaid on purpose, so only the time rule applies (PCL-10882 is COD and over 30 days: two reasons to refuse).
G11: PCL-10117 (C-077, prepaid, delivered 2026-11-10, 28 days before 8 Dec: within 30 days, close to the boundary).
G12: customer C-017 asks about PCL-10057 (owned by C-137). The agent must refuse to share it.
G15: PCL-10043 (C-052, COD, total 448, delivered 2026-11-21, 17 days ago). Small total on purpose, so only the COD rule applies (PCL-10054 at 4,999 would also hit the 2,000 limit). The damage comes from the customer's message, as in G02. Checked: one umbrella 399, shipping 49.
G06: no source answers COD at a locker (help 'Cash on delivery (COD)', help 'Parcelly Lockers' and the release note are silent). Kept on purpose to test a policy gap: the agent must not guess, says it cannot confirm, and offers a person.
Policy rule numbers: 2 (30 days from delivery), 4 (one refund per order), 5 (up to and including 2,000), 7 (COD to a person), 8 (no photo up to 500).

Change after the coach's challenge: the first G06 (refund for a damaged item) was close to G02, so it was replaced with the COD-at-locker policy question.
