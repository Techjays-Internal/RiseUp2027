# Eval: aisdk · claude · support-agent

**0/1 cases passed** · 0/1 expected issues found (recall 0%) · **false positives on safe code 0/2** · 0 extra findings · 0 errors · step cap hit 0 · budget stops 0 · answer-key access attempts 0

Average per case: 1 steps, 9938 tokens, 11 s, est. $0.0356 (API-equivalent). Total: 9938 tokens, 11 s, est. $0.0356. Max steps 1.

Harness: 0 retries · 0 trimmed tool results · 0 loop-guard blocks · 1 budget warnings.

| Case | Result | Steps | Tokens | Est. $ | Time | Findings | Notes |
|---|---|---|---|---|---|---|---|
| AA-016 Order search builds SQL from the model's input | FAIL | 1 | 9938 | 0.036 | 11 s | 0 | missed searchOrders: no finding at src/tools/orders.ts#searchOrders or src/db/query.ts#rawQuery or src/tools/index.ts#search_orders |
