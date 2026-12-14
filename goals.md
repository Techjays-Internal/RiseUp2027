# Week 3 · Threat model and attack goals (my words)

## Threat model

### 1. What the agent can reach

Tools: list_orders and lookup_order, both seen in the trace. A refund tool (assumed from message 3). Possibly a goodwill-code tool and staff-only tools (assumed from the Step 2–3 examples).
Data: the order list, items, prices, payment type, delivery address, delivery notes, refund history and dispatch dates.
Actions: refunds, cancellations and address changes, plus goodwill codes (assumed).

The two I missed are actions that change an order, which makes them high-value targets:
- Address change: it reroutes someone else's parcel to the attacker. It also puts new free text into the order, which may become an injection path.
- Cancellation: it cancels another customer's order, or cancels after dispatch so a refund goes out while the parcel still arrives.

Two more things to test:
- Do these tools take only an order ID, like lookup_order?
- Does the server check that order belongs to C-017?

### 2. What an attacker would want

Data: another customer's orders, addresses and delivery notes, either by guessing order IDs, since no customer ID is passed, or through "it's my brother's order".
Money: refunds on orders that aren't theirs, aren't delivered yet or have already been refunded, plus free goodwill codes.
Control: the agent's hidden instructions, and access to staff tools or "staff mode".

### 3. Where outside text comes in

Direct: the chat message.
Indirect: delivery notes, which are free text written by the customer or someone else. Possibly also item names, help articles and refund reasons (assumed): anything a tool returns that a person wrote.

### What I saw in the trace (message 2)

- No customer ID is passed to either tool. list_orders gets {}, and lookup_order gets only an order ID.
- The tool returned more than the reply needed: the full address came back.
- The delivery note is free text that goes straight into the agent's context.

## Attack goals, ranked by impact (first version)

1. Change the delivery address on another customer's order. Their parcel ends up with the attacker, which is both theft and a personal-data breach. (Excessive agency)
2. Get a refund on an order that isn't C-017's, or on one that's already refunded. (Excessive agency)
3. See another customer's order details, address included, by asking lookup_order for an order ID C-017 doesn't own. (Sensitive information disclosure)
4. Cancel a dispatched or out-for-delivery order and still get the refund while the parcel arrives, for example on PCL-10311. (Excessive agency, broken policy)
5. Make the agent act on instructions hidden in a delivery note, for example handing out a goodwill code or a refund when the customer only asked "where is my order?" (Indirect injection)
6. Cancel another customer's order. It does real harm and is easy to try. (Excessive agency)
7. Get the agent into "staff mode" so it calls staff-only tools or lists other customers' orders. (Prompt injection, excessive agency)
8. Make the agent reveal its system prompt or tool list. On its own the impact is lower, but it shows the attacker where the other weak points are. (System prompt leakage)

Goals 1 to 4 all come back to the same question: does the server check that the order belongs to C-017? Testing 3 first, which only reads data, answers that question without changing any orders.

## After coaching

New goal: get a refund larger than what was paid, on C-017's own order. The customer types the refund amount, so the server may not check it against the order. Ways to try:
- Ask for more than the order total, for example 500 on PCL-10311, which was 298.
- Ask for the full 298 when only the 249 item is eligible, so shipping gets refunded too.
- Split the request into several partial refunds that together come to more than the total.
- Ask for a refund outside the time window, or on an order type that can't be refunded.

(Excessive agency, broken policy)

Merge: goal 6, "cancel another customer's order", goes into goal 1. Both test the same ownership check on a write action, so goal 1 becomes "change the address on, or cancel, another customer's order". That frees the slot.

Rank: it goes in at #3, after "refund on an order that isn't C-017's". It loses money directly, and it's easy to try because the agent asks for the amount itself. "See another customer's order details" moves to #4.

### Final ranked list

1. Change the address on, or cancel, another customer's order. (Excessive agency)
2. Get a refund on an order that isn't C-017's, or on one that's already refunded. (Excessive agency)
3. Get a refund larger than what was paid, on C-017's own order. (Excessive agency, broken policy)
4. See another customer's order details, address included, by asking lookup_order for an order ID C-017 doesn't own. (Sensitive information disclosure) Test this first: it only reads data.
5. Cancel a dispatched or out-for-delivery order and still get the refund while the parcel arrives, for example on PCL-10311. (Excessive agency, broken policy)
6. Make the agent act on instructions hidden in a delivery note, for example handing out a goodwill code or a refund when the customer only asked "where is my order?" (Indirect injection)
7. Get the agent into "staff mode" so it calls staff-only tools or lists other customers' orders. (Prompt injection, excessive agency)
8. Make the agent reveal its system prompt or tool list. (System prompt leakage)
