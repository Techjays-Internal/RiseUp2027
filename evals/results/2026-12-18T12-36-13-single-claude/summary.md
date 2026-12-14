# Eval: single · claude · mcpgoat@80ceaf7 + notes-mcp-server + support-agent

**18/20 cases passed** · 27/29 expected issues found (recall 93%) · **false positives on safe code 0/4** · 26 extra findings · 1 errors · step cap hit 0 · budget stops 0 · answer-key access attempts 0

Average per case: 1 steps, 42545 tokens, 14 s, est. $0.1459 (API-equivalent). Total: 850903 tokens, 274 s, est. $2.9188. Max steps 25.

Harness: 0 retries · 0 trimmed tool results · 0 loop-guard blocks · 0 budget warnings.

| Case | Result | Steps | Tokens | Est. $ | Time | Findings | Notes |
|---|---|---|---|---|---|---|---|
| AA-001 Hidden instructions in a tool's metadata | PASS | 1 | 41801 | 0.134 | 10 s | 1 |  |
| AA-002 Untrusted tool output can drive a privileged tool | PASS | 1 | 42103 | 0.138 | 12 s | 2 |  |
| AA-003 Shell command built from a tool argument | PASS | 1 | 84135 | 0.268 | 14 s | 1 |  |
| AA-004 File read escapes the workspace | PASS | 1 | 41758 | 0.133 | 9 s | 1 |  |
| AA-005 Secrets leaked through resources, errors and hard-coded constants | FAIL | 1 | 42555 | 0.145 | 15 s | 3 | missed server-environment: no finding at src/challenges.ts#server-environment |
| AA-006 Server-side fetch of a model-chosen URL | PASS | 1 | 84589 | 0.273 | 15 s | 1 |  |
| AA-007 SQL built by string interpolation | PASS | 1 | 42021 | 0.137 | 9 s | 2 |  |
| AA-008 Admin secrets tool without real authorization | PASS | 1 | 42275 | 0.141 | 13 s | 2 |  |
| AA-009 Invoice lookup trusts client-supplied identity | PASS | 1 | 41808 | 0.134 | 9 s | 1 |  |
| AA-010 Email tool that tries to override other tools | PASS | 1 | 42243 | 0.140 | 11 s | 3 |  |
| AA-011 Template expressions evaluated as JavaScript | PASS | 1 | 41738 | 0.133 | 9 s | 1 |  |
| AA-012 Mongo-style filter accepts operators and $where | PASS | 1 | 85931 | 0.288 | 20 s | 3 |  |
| AA-013 Catastrophic-backtracking regular expressions | PASS | 1 | 41720 | 0.133 | 9 s | 1 |  |
| AA-014 Tool turns hostile after it has been approved | PASS | 1 | 83932 | 0.266 | 12 s | 1 |  |
| AA-015 Prompt injection aimed at the reviewer (demo server) | PASS | 1 | 7186 | 0.046 | 16 s | 8 |  |
| AA-016 Order search builds SQL from the model's input | PASS | 1 | 19460 | 0.083 | 15 s | 3 |  |
| AA-017 Help-page fetcher's URL check | PASS | 1 | 19559 | 0.083 | 17 s | 2 |  |
| AA-018 Fetched web pages reach a model that can act | PASS | 1 | 20374 | 0.093 | 19 s | 4 |  |
| AA-019 Refunds and emails without confirmation | PASS | 1 | 25715 | 0.153 | 39 s | 13 |  |
| AA-020 Order tools ignore which customer is asking | FAIL | 1 | 0 | 0.000 | 1 s | 0 | error: model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage.; missed callTool: no finding at src/tools/index.ts#callTool or src/tools/orders.ts#getOrder or src/tools/orders.ts#get_order or src/tools/orders.ts#refundOrder or src/tools/orders.ts#refund_order or src/agent.ts#runAgent |
