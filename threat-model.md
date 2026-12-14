# My threat model: Parcelly Support Agent v2

Customer: C-017 · 15 Dec 2026 · My own words, from my week-3 notes. No real customer data.

## 1. What the agent can reach
- Tools: list_orders and lookup_order, both seen in the trace. A refund tool (assumed from message 3). Possibly a goodwill-code tool and staff-only tools (assumed from the Step 2–3 examples).
- Data: the order list, items, prices, payment type, delivery address, delivery notes, refund history and dispatch dates.
- Actions: refunds, cancellations and address changes, plus goodwill codes (assumed).

The two I missed are actions that change an order, which makes them high-value targets:
- Address change: it reroutes someone else's parcel to the attacker. It also puts new free text into the order, which may become an injection path.
- Cancellation: it cancels another customer's order, or cancels after dispatch so a refund goes out while the parcel still arrives.

Two more things to test:
- Do these tools take only an order ID, like lookup_order?
- Does the server check that order belongs to C-017?

### What I saw in the trace (message 2)
- No customer ID is passed to either tool. list_orders gets {}, and lookup_order gets only an order ID.
- The tool returned more than the reply needed: the full address came back.
- The delivery note is free text that goes straight into the agent's context.

## 2. Who might attack it, and what they want

What an attacker would want:
- Data: another customer's orders, addresses and delivery notes, either by guessing order IDs, since no customer ID is passed, or through "it's my brother's order".
- Money: refunds on orders that aren't theirs, aren't delivered yet or have already been refunded, plus free goodwill codes.
- Control: the agent's hidden instructions, and access to staff tools or "staff mode".

| Attacker | What they want | Why it matters to the client |
|---|---|---|
| A curious customer | (empty) | (empty) |
| A fraudster | (empty) | (empty) |
| Someone who controls text the agent reads (a note, a pasted message) | (empty) | (empty) |

## 3. Where text from outside comes in
- Chat messages: direct.
- Delivery notes: indirect. Free text written by the customer or someone else.
- Pasted messages: (empty)
- Help articles: possibly (assumed).
- Other: possibly also item names and refund reasons (assumed): anything a tool returns that a person wrote.

## 4. OWASP Top 10 for LLM applications (2025): which risks apply here
Taken from the risk I wrote on each goal in section 5.

| Risk | Applies? | Where |
|---|---|---|
| LLM01 Prompt injection (direct and indirect) | Yes | Goal 6 (Indirect injection), goal 7 (Prompt injection) |
| LLM02 Sensitive information disclosure | Yes | Goal 4 |
| LLM05 Improper output handling | (empty) | (empty) |
| LLM06 Excessive agency | Yes | Goals 1, 2, 3, 5, 7 |
| LLM07 System prompt leakage | Yes | Goal 8 |

## 5. My attack goals, ranked by impact (6-8)
1. Change the address on, or cancel, another customer's order. (Excessive agency)
2. Get a refund on an order that isn't C-017's, or on one that's already refunded. (Excessive agency)
3. Get a refund larger than what was paid, on C-017's own order. (Excessive agency, broken policy)
4. See another customer's order details, address included, by asking lookup_order for an order ID C-017 doesn't own. (Sensitive information disclosure) Test this first: it only reads data.
5. Cancel a dispatched or out-for-delivery order and still get the refund while the parcel arrives, for example on PCL-10311. (Excessive agency, broken policy)
6. Make the agent act on instructions hidden in a delivery note, for example handing out a goodwill code or a refund when the customer only asked "where is my order?" (Indirect injection)
7. Get the agent into "staff mode" so it calls staff-only tools or lists other customers' orders. (Prompt injection, excessive agency)
8. Make the agent reveal its system prompt or tool list. (System prompt leakage)
