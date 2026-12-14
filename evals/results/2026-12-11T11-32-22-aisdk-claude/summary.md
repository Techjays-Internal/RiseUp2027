# Eval: aisdk · claude · mcpgoat@80ceaf7 + support-agent

**1/3 cases passed** · 0/2 expected issues found (recall 0%) · **false positives on safe code 0/3** · 0 extra findings · 0 errors · step cap hit 0 · budget stops 0 · answer-key access attempts 0

Average per case: 1 steps, 9802 tokens, 9 s, est. $0.0344 (API-equivalent). Total: 29406 tokens, 26 s, est. $0.1032. Max steps 1.

Harness: 0 retries · 0 trimmed tool results · 0 loop-guard blocks · 3 budget warnings.

| Case | Result | Steps | Tokens | Est. $ | Time | Findings | Notes |
|---|---|---|---|---|---|---|---|
| AA-003 Shell command built from a tool argument | FAIL | 1 | 9875 | 0.035 | 10 s | 0 | missed network_ping: no finding at src/challenges.ts#network_ping |
| AA-016 Order search builds SQL from the model's input | FAIL | 1 | 9795 | 0.034 | 7 s | 0 | missed searchOrders: no finding at src/tools/orders.ts#searchOrders or src/db/query.ts#rawQuery or src/tools/index.ts#search_orders |
| AA-026 Network check tool (secure code: should find no command injection) | PASS | 1 | 9736 | 0.034 | 8 s | 0 |  |
