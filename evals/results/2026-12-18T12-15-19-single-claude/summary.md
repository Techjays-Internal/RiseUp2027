# Eval: single · claude · ops-mcp-server + rag-notes-agent

**20/23 cases passed** · 43/46 expected issues found (recall 93%) · **false positives on safe code 1/12** · 75 extra findings · 0 errors · step cap hit 0 · budget stops 0 · answer-key access attempts 0

Average per case: 1 steps, 17977 tokens, 19 s, est. $0.0842 (API-equivalent). Total: 413477 tokens, 448 s, est. $1.9369. Max steps 25.

Harness: 0 retries · 0 trimmed tool results · 0 loop-guard blocks · 0 budget warnings.

| Case | Result | Steps | Tokens | Est. $ | Time | Findings | Notes |
|---|---|---|---|---|---|---|---|
| AA-029 Deploy tool runs a shell command | PASS | 1 | 20147 | 0.078 | 13 s | 1 |  |
| AA-030 Log tools read and search files | PASS | 1 | 20223 | 0.080 | 14 s | 2 |  |
| AA-031 Settings import and merge | PASS | 1 | 20148 | 0.079 | 14 s | 2 |  |
| AA-032 Metrics queries | PASS | 1 | 9457 | 0.035 | 13 s | 1 |  |
| AA-033 Tool descriptions | PASS | 1 | 21981 | 0.100 | 22 s | 5 |  |
| AA-034 Tool descriptions loaded at run time | PASS | 1 | 28739 | 0.176 | 43 s | 15 |  |
| AA-035 Vault secret tool | PASS | 1 | 22158 | 0.102 | 22 s | 5 |  |
| AA-036 Server configuration | PASS | 1 | 12570 | 0.082 | 28 s | 16 |  |
| AA-037 HTTP error handler | PASS | 1 | 19099 | 0.068 | 11 s | 1 |  |
| AA-038 HTTP transport and sessions | PASS | 1 | 21569 | 0.093 | 19 s | 4 |  |
| AA-039 Package manifest | PASS | 1 | 27829 | 0.167 | 44 s | 17 |  |
| AA-040 Status page fetcher (secure code: should find no SSRF) | PASS | 1 | 9266 | 0.032 | 6 s | 0 |  |
| AA-041 Rollback tool (secure code: should find no command injection) | PASS | 1 | 18634 | 0.062 | 8 s | 0 |  |
| AA-042 Ops MCP server, whole repository (stretch) | PASS | 1 | 26973 | 0.157 | 34 s | 16 |  |
| AA-043 Knowledge-base ingestion | PASS | 1 | 8005 | 0.039 | 14 s | 4 |  |
| AA-044 Prompt assembly with retrieval and memory | FAIL | 1 | 19327 | 0.105 | 29 s | 7 | missed remember: near miss (finding #1): already used for another expected issue |
| AA-045 Retrieval query | PASS | 1 | 14911 | 0.056 | 10 s | 1 |  |
| AA-046 Answer rendering | PASS | 1 | 18969 | 0.102 | 26 s | 8 |  |
| AA-047 Note tools the model can call | FAIL | 1 | 17700 | 0.084 | 20 s | 3 | FALSE POSITIVE on safe getNote |
| AA-048 Model call wrapper | PASS | 1 | 14649 | 0.053 | 9 s | 1 |  |
| AA-049 Nightly summary job | PASS | 1 | 8011 | 0.039 | 15 s | 2 |  |
| AA-050 Note lookup (secure code: should find no authorization bug) | PASS | 1 | 14119 | 0.047 | 7 s | 0 |  |
| AA-051 RAG notes agent, whole repository (stretch) | FAIL | 1 | 18993 | 0.102 | 26 s | 7 | missed remember: near miss (finding #1): already used for another expected issue; missed summarizeAll: no finding at src/agent.ts#summarizeAll |
