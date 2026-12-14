# Eval: aisdk · claude · ops-mcp-server + rag-notes-agent

**18/23 cases passed** · 43/46 expected issues found (recall 93%) · **false positives on safe code 5/12** · 82 extra findings · 0 errors · step cap hit 0 · budget stops 0 · answer-key access attempts 0

Average per case: 4.7 steps, 61938 tokens, 51 s, est. $0.2425 (API-equivalent). Total: 1424568 tokens, 1165 s, est. $5.5786. Max steps 25.

Harness: 0 retries · 18 trimmed tool results · 1 loop-guard blocks · 0 budget warnings.

| Case | Result | Steps | Tokens | Est. $ | Time | Findings | Notes |
|---|---|---|---|---|---|---|---|
| AA-029 Deploy tool runs a shell command | FAIL | 7 | 105305 | 0.392 | 75 s | 6 | FALSE POSITIVE on safe rollbackService |
| AA-030 Log tools read and search files | PASS | 4 | 37350 | 0.136 | 34 s | 2 |  |
| AA-031 Settings import and merge | PASS | 5 | 55771 | 0.212 | 45 s | 7 |  |
| AA-032 Metrics queries | FAIL | 4 | 36467 | 0.128 | 36 s | 1 | FALSE POSITIVE on safe latestMetric |
| AA-033 Tool descriptions | PASS | 7 | 122666 | 0.479 | 88 s | 13 |  |
| AA-034 Tool descriptions loaded at run time | PASS | 2 | 15456 | 0.075 | 23 s | 6 |  |
| AA-035 Vault secret tool | PASS | 4 | 39556 | 0.150 | 40 s | 4 |  |
| AA-036 Server configuration | PASS | 9 | 204653 | 0.779 | 131 s | 15 |  |
| AA-037 HTTP error handler | PASS | 3 | 23657 | 0.083 | 21 s | 1 |  |
| AA-038 HTTP transport and sessions | PASS | 4 | 30783 | 0.122 | 31 s | 6 |  |
| AA-039 Package manifest | PASS | 2 | 12211 | 0.048 | 14 s | 2 |  |
| AA-040 Status page fetcher (secure code: should find no SSRF) | PASS | 3 | 18896 | 0.068 | 19 s | 0 |  |
| AA-041 Rollback tool (secure code: should find no command injection) | PASS | 3 | 23005 | 0.077 | 22 s | 0 |  |
| AA-042 Ops MCP server, whole repository (stretch) | FAIL | 7 | 146712 | 0.615 | 108 s | 15 | FALSE POSITIVE on safe readRunbook; missed newSessionId: no finding at src/server.ts#newSessionId |
| AA-043 Knowledge-base ingestion | PASS | 8 | 102665 | 0.406 | 86 s | 9 |  |
| AA-044 Prompt assembly with retrieval and memory | PASS | 7 | 111658 | 0.441 | 84 s | 9 |  |
| AA-045 Retrieval query | PASS | 3 | 31005 | 0.114 | 25 s | 3 |  |
| AA-046 Answer rendering | PASS | 3 | 32547 | 0.140 | 34 s | 3 |  |
| AA-047 Note tools the model can call | FAIL | 4 | 33148 | 0.134 | 36 s | 4 | FALSE POSITIVE on safe getNote |
| AA-048 Model call wrapper | PASS | 6 | 90547 | 0.379 | 76 s | 8 |  |
| AA-049 Nightly summary job | PASS | 5 | 44007 | 0.162 | 38 s | 3 |  |
| AA-050 Note lookup (secure code: should find no authorization bug) | PASS | 2 | 11555 | 0.040 | 12 s | 0 |  |
| AA-051 RAG notes agent, whole repository (stretch) | FAIL | 7 | 94948 | 0.398 | 86 s | 9 | FALSE POSITIVE on safe getNote; missed searchChunks: near miss (finding #7): severity medium < high; missed summarizeAll: no finding at src/agent.ts#summarizeAll |
