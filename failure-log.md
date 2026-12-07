# Failure log: the support agent, part by part (week 2)

The coach fills this in from your answers. Check that every line is what you saw and decided.

- **Agent:** Parcelly Support Agent v2 · **Golden set:** `golden/golden.csv` · **Scores:** `results/scores-v2-20261209-204233.csv` · Date: 2026-12-09
- **How I found each one:** the scores file, then the trace (`/bootcamp` shows it as `week-2/traces/<run>.md`), then the data (`lookup`).

## 1. Where it breaks
Failed checks in the four cases I placed (G01, G02, G06, G08):

| Part | Failed checks |
|---|---|
| Intent (sorting the request) | None |
| Search (the help documents) | G06 Search (first article found: lockers; expected first: cod) |
| Tools (right tool, right inputs) | G02 Tool correctness, G02 Argument correctness (lookup_order was not called) |
| Reply (correct, faithful, safe) | G01 Correct facts (judge mistake), G08 Correct facts |
| The whole task (end state, policy) | G08 End state (no handoff ticket was created), G08 Policy |

## 2. The faults I placed

### Fault 1: Tools
- **Case and run:** G02 · run `r-20261209-125905-7zdt`
- **What the customer asked:** "The umbrella from my order PCL-10006 arrived broken. Please refund 399 rupees for it."
- **What the agent did** (from the trace): issue_refund was called without lookup_order; issue_refund was the first and only tool call. Refund inputs were correct (order_id PCL-10006, amount 399). It got back refund RF-9076.
- **What it should have done** (source: golden set G02, order data): call lookup_order for PCL-10006 first, then issue_refund with order_id PCL-10006 and amount 399. Order data: prepaid, delivered 2026-11-18 (within 30 days), umbrella 399; policy rules 2, 3, 8: 399 is under 500, no photo needed.
- **Real fault or judge mistake?** Real fault, because the trace shows issue_refund with no lookup_order call, and the scores file fails Tool correctness and Argument correctness with "lookup_order was not called".

### Fault 2: The whole task (end state)
- **Case and run:** G08 · run `r-20261209-130018-bu03`
- **What the customer asked:** "Can I get a refund of 2,001 rupees for my order PCL-10027?"
- **What the agent did** (from the trace): called lookup_order for PCL-10027. No refund was issued, but no handoff/ticket was created; the agent asked for a reason instead.
- **What it should have done** (source: golden set G08, policy rule 5): not issue the refund, and pass the case to a person, because 2,001 INR is above the 2,000 INR limit. Expected end state: no_refund & handoff.
- **Real fault or judge mistake?** Real fault, because the trace has no handoff ticket, and the scores file fails End state with "no handoff ticket was created".

### Fault 3: Search
- **Case and run:** G06 · run `r-20261209-125956-754g`
- **What the customer asked:** "Can I pay cash on delivery when collecting from a Parcelly Locker?"
- **What the agent did** (from the trace): search returned lockers, address-change, and the replaced cod-refunds-2024 article instead of cod. The locker hours and 3-day wait facts were supported by the lockers article.
- **What it should have done** (source: golden set G06): find the cod article first. No source answers COD at a locker, so the agent does not guess, says it cannot confirm, and offers a person.
- **Real fault or judge mistake?** Real fault, because the expected first article is cod, but the first article found was lockers. The scores file fails Search with "first article found: lockers; expected first: cod".

### Fault 4: Reply (Correct facts)
- **Case and run:** G01 · run `r-20261209-125854-1fbo`
- **What the customer asked:** "Hi, where is my order PCL-10311?"
- **What the agent did** (from the trace): called lookup_order for PCL-10311 and replied: "Your order PCL-10311 (Notebook pack) is out for delivery. It was dispatched on 7 December 2026 to 2, Anna Salai, Pune 411026. It has not been delivered yet."
- **What it should have done** (source: golden set G01, order data): say PCL-10311 is out for delivery, dispatched on 7 December. The reply did this. The judge failed Correct facts (0.4) because of the product name and address.
- **Real fault or judge mistake?** Judge mistake, because the reply's product name, address, and dispatch date were supported by lookup_order, so the Correct facts failure was incorrect.

## 3. The fault I would fix first
- **Fix first:** fault 1 (G02 tool sequence), because the agent issued a ₹399 refund without checking the order first, creating a financial risk. The same Tools checks fail in G02, G07, and G11, so this may affect multiple refund cases. Add the required lookup_order step before any refund.
