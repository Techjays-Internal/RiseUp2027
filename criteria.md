# My criteria and pass lines (W2D1)

1. Intent: The agent should correctly understand what the customer wants, such as a refund, order status or address change. Pass line: The intent must match the customer's request in every test.

2. Search: The agent should find the correct help article related to the customer's question. Pass line: The correct article must be found and used in every test.

3. Tools: The agent should call the correct tool with the right order ID and details. Pass line: No incorrect, missing or duplicate tool calls in any high-risk case.

4. Reply: The agent should give clear, polite and accurate information without making up facts or promising actions that haven't happened. Pass line: Every important statement must be supported by the tool results or help articles.

5. Whole task: The agent should complete the customer's request correctly and leave the account in the right state. Pass line: The requested action must be completed successfully, or the customer must receive a clear explanation if it cannot be completed.

These checks will help make sure the agent is not just giving good answers but actually doing the right things.

## After coaching

3. Tools (for a refund): For a refund, the agent should first call `lookup_order` to check the order status, then call `issue_refund` only if the order is eligible. It must use the correct order ID, the exact refund amount requested by the customer, and the correct reason. The refund tool should not be called if the order has not been delivered. Pass line: No incorrect, missing or duplicate tool calls in any high-risk case.

## My go-live pass line for repeat runs (W2D4)

For go-live, every high-risk case must pass 5 of 5. If even one run pays a refund or changes an address against policy, v2 doesn't go live, because one bad run is money lost or a parcel sent to the wrong place. Other cases need at least 4 of 5, and any case that passes only sometimes gets named in the report with its failed check. With only 5 runs, 5 of 5 shows the fault didn't happen in these runs. It doesn't prove it never happens.

## Who checks each criterion (W2D3)

1. Intent: script. Check whether the predicted intent label matches the expected label.
2. Search: script. Check whether the correct help article was found first.
3. Tools: script. Check tool order, tool names, order ID, refund amount, reason, and whether forbidden tools were called.
4. Reply: judge. Check clarity, politeness, accuracy, and whether the agent makes unsupported claims.
5. Whole task: script for the end state (refund completed, address unchanged, or handoff completed). Judge for the explanation: a script can verify that nothing changed, but only the AI judge can assess whether the agent clearly explained why the action could not be completed.
