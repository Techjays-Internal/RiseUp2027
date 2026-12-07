# W2D1 · My criteria and pass lines

## First version (my words)

Intent: The agent labels the customer’s request as a refund. Pass: 9 out of 10 cases.

Search: The agent finds the correct refund policy or help article. Pass: 9 out of 10 cases.

Tools: The agent checks the order status and uses the correct tool with the right order and amount. It must not process a refund if the order is not eligible. Pass: 100% of cases.

Reply: The agent explains the refund result correctly and does not claim a refund happened when it did not. Pass: 100% of cases.

Whole task: The order stays unchanged when the refund is not allowed, and the customer gets a clear next step. Pass: 100% of cases.

## After coaching

Intent: The agent identifies what the customer is asking about and gives the correct intent label. Pass: 9 out of 10 cases.

Search: The agent finds the help article or articles relevant to the customer’s question. Pass: 9 out of 10 cases.

(Tools, Reply and Whole task: unchanged from the first version.)

## W2D3 · Who checks each criterion (my decision)

- Intent: script — checks the intent label.
- Search: script — the golden set already names the expected article, so the script compares it with the first article found; a judge adds no extra value.
- Tools: script — checks tool, inputs, and whether a refund was improperly processed.
- Reply: judge — checks whether the explanation is correct and doesn't claim an unissued refund.
- Whole task: split — script checks the order's end state; judge checks whether the customer gets a clear next step.
