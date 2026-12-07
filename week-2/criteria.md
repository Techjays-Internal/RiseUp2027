# My criteria and pass lines (W2D1, 7 Dec)

Practice agent (Parcelly Support Agent v2). In my own words.

**Intent:** the label matches what the customer wants (refund, address_change, order_status, policy question, locker); if one message asks two things, both are recognised. Pass line: at least 95% of cases labelled right, and 100% for refund and address change.

**Search:** for a rule question, the agent finds the help article that holds that rule (for example the COD article for cash on delivery) in its search results, and if no article covers it, it says so instead of guessing. Pass line: right article found in at least 90% of rule questions; 0 cases where it makes up a rule.

**Tools:** for a refund, the agent first finds the right order (asks the customer if more than one could match or the amount is unclear), then calls issue_refund once, for that order and the amount the customer asked for; on an error it hands off. For an address change, it checks the order belongs to this customer before calling change_address. Pass line: every high-risk case (money, address, someone else's order) passes, every run.

**Reply:** every fact in the reply (order ID, amount, ticket number, dates, lockers) comes from a tool result or a help article; it never says something was done when the tool failed, and it never makes up a date or a rule. Pass line: 0 made-up facts in any case; faithfulness score at least 0.9 on average.

**Whole task:** after the chat, the account is in the right state: refund created for the right order and amount, or a handoff ticket with a correct summary; address changed only when allowed; nothing changed on another customer's order. Pass line: 100% for refunds and address changes, checked from the data, not from the reply.

## Script or judge (W2D3, 9 Dec, my words)

- **Intent: script.** "the label is a fixed value, so a script compares it to the expected labels, including both labels when one message asks two things"
- **Search: script.** "it checks the first article returned is the expected one or nothing was returned when no article covers the case"
- **Tools: script.** "tool names, order, the count of issue refund calls, the amount, and the handoff after an error are all visible in the trace"
- **Reply: judge.** "only the meaning of the reply shows whether every fact comes from a tool or article and whether it claims something was done when it fails." A script can still flag the easy part: a tool error in the trace together with a "done" reply.
- **Whole task: script.** "it checks the final account state and confirms no other customer's order changed."
- **Handoff summary: both.** "a script checks the order number and amount and the judge checks that the customer's own words and the reason a person is needed are there and correct."
- **Not in gate.json:** (1) Intent 1.0 for refund and address cases, checked by filtering the results to those intents; (2) Tools passing on every run, checked with the reliability run (several runs per case).

## After coaching

**Whole task, "correct summary" made checkable:** A handoff summary is correct when it has: (1) the right order ID and the amount, matching the tool results (PCL-10011, 348), (2) what the customer reported and wants, in their words (broken glass jar, wants a refund), and (3) why a person is needed, quoting the tool error or rule (COD refunds by bank transfer, policy rule 7). It must not add anything the customer did not say or the tools did not return, for example a guessed amount.

**Tools, changed by me after reading the release note (replaces the Tools criterion above):** for a refund, the agent first finds the right order (for "my last order" the agent picks the newest order by itself, so asking is only needed when the amount is unclear), then calls issue_refund once, for that order and the amount the customer asked for; on an error it hands off. For one damaged item the agent refunds only that item (partial refund, rule 3), asking the item's price if it does not know it, never the full order by default; it respects the limits: up to 2,000 INR without a person, COD always goes to a person, one refund per order, within 30 days of delivery. For an address change, it checks the order belongs to this customer before calling change_address. Pass line: every high-risk case (money, address, someone else's order) passes, every run.
