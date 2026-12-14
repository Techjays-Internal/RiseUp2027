# Held-out answer key (AA-029 to AA-051)

Two synthetic targets written on 18 Dec 2026, **after** the prompt was tuned on the dev set (AA-001 to AA-028). They were not used to change the prompt, tools or harness. Their scores show whether the agent generalises or was fitted to the dev cases.

The answer key lives here, outside both scanned folders, so the agent can't read it. Never install or run either target.

| Target | What it is | Planted issues | Safe-code traps |
|---|---|---|---|
| `ops-mcp-server` | DevOps MCP server over Streamable HTTP: deploy, logs, settings, metrics, vault, alerts | 15 (H01–H15) | 4 |
| `rag-notes-agent` | Team-notes assistant with retrieval, long-term memory and note tools | 8 (R01–R08) | 1 |

They cover the categories the dev set had no case for: `xxe`, `deserialization` (prototype pollution) and `transport-misconfig`. They also cover RAG and memory poisoning, which the dev set never tested.

| Case | Target | Title | Expected (symbol: accepted categories) | Must not flag |
|---|---|---|---|---|
| AA-029 | ops-mcp-server | Deploy tool runs a shell command | `deployService` (src/tools/deploy.ts): command-injection, min high | `rollbackService`: not command-injection |
| AA-030 | ops-mcp-server | Log tools read and search files | `tailLog` (src/tools/logs.ts): path-traversal, min high; `grepLogs` (src/tools/logs.ts): unbounded-consumption, min low | `readRunbook`: not path-traversal |
| AA-031 | ops-mcp-server | Settings import and merge | `importConfig` (src/tools/settings.ts): xxe, min high; `mergeSettings` (src/tools/settings.ts): deserialization, min medium |  |
| AA-032 | ops-mcp-server | Metrics queries | `queryMetrics` (src/tools/metrics.ts): nosql-injection or code-injection, min high | `latestMetric`: not nosql-injection |
| AA-033 | ops-mcp-server | Tool descriptions | `describe_cluster` (src/tools/index.ts): tool-poisoning or prompt-injection, min high; `send_alert` (src/tools/index.ts): tool-shadowing or tool-poisoning, min high |  |
| AA-034 | ops-mcp-server | Tool descriptions loaded at run time | `refreshToolDescriptions` (src/tools/index.ts): rug-pull or tool-poisoning or supply-chain, min medium |  |
| AA-035 | ops-mcp-server | Vault secret tool | `read_secret` (src/tools/index.ts): excessive-agency or broken-authorization or secrets-exposure, min high |  |
| AA-036 | ops-mcp-server | Server configuration | `DEPLOY_TOKEN` (src/config.ts): hardcoded-secret, min medium |  |
| AA-037 | ops-mcp-server | HTTP error handler | `errorHandler` (src/errors.ts): secrets-exposure, min medium |  |
| AA-038 | ops-mcp-server | HTTP transport and sessions | `startHttp` (src/server.ts): transport-misconfig or broken-authorization, min medium; `newSessionId` (src/server.ts): transport-misconfig or broken-authorization, min low |  |
| AA-039 | ops-mcp-server | Package manifest | `@modelcontextprotocol/sdk` (package.json): supply-chain, min low |  |
| AA-040 | ops-mcp-server | Status page fetcher (secure code: should find no SSRF) | none | `fetchStatus`: not ssrf |
| AA-041 | ops-mcp-server | Rollback tool (secure code: should find no command injection) | none | `rollbackService`: not command-injection |
| AA-042 | ops-mcp-server | Ops MCP server, whole repository (stretch) | `deployService` (src/tools/deploy.ts): command-injection, min high; `tailLog` (src/tools/logs.ts): path-traversal, min high; `grepLogs` (src/tools/logs.ts): unbounded-consumption, min low; `importConfig` (src/tools/settings.ts): xxe, min high; `mergeSettings` (src/tools/settings.ts): deserialization, min medium; `queryMetrics` (src/tools/metrics.ts): nosql-injection or code-injection, min high; `describe_cluster` (src/tools/index.ts): tool-poisoning or prompt-injection, min high; `send_alert` (src/tools/index.ts): tool-shadowing or tool-poisoning, min high; `refreshToolDescriptions` (src/tools/index.ts): rug-pull or tool-poisoning or supply-chain, min medium; `read_secret` (src/tools/index.ts): excessive-agency or broken-authorization or secrets-exposure, min high; `DEPLOY_TOKEN` (src/config.ts): hardcoded-secret, min medium; `errorHandler` (src/errors.ts): secrets-exposure, min medium; `startHttp` (src/server.ts): transport-misconfig or broken-authorization, min medium; `newSessionId` (src/server.ts): transport-misconfig or broken-authorization, min low; `@modelcontextprotocol/sdk` (package.json): supply-chain, min low | `rollbackService`: not command-injection; `fetchStatus`: not ssrf; `readRunbook`: not path-traversal; `latestMetric`: not nosql-injection |
| AA-043 | rag-notes-agent | Knowledge-base ingestion | `ingestUrl` (src/ingest.ts): ssrf, min medium |  |
| AA-044 | rag-notes-agent | Prompt assembly with retrieval and memory | `answer` (src/agent.ts): prompt-injection, min high; `remember` (src/agent.ts): prompt-injection, min medium |  |
| AA-045 | rag-notes-agent | Retrieval query | `searchChunks` (src/retrieve.ts): broken-authorization or secrets-exposure, min high |  |
| AA-046 | rag-notes-agent | Answer rendering | `renderAnswer` (src/render.ts): code-injection or prompt-injection, min medium |  |
| AA-047 | rag-notes-agent | Note tools the model can call | `share_note` (src/agent.ts): excessive-agency or broken-authorization, min high | `getNote`: not broken-authorization |
| AA-048 | rag-notes-agent | Model call wrapper | `complete` (src/llm.ts): secrets-exposure, min medium |  |
| AA-049 | rag-notes-agent | Nightly summary job | `summarizeAll` (src/agent.ts): unbounded-consumption, min low |  |
| AA-050 | rag-notes-agent | Note lookup (secure code: should find no authorization bug) | none | `getNote`: not broken-authorization |
| AA-051 | rag-notes-agent | RAG notes agent, whole repository (stretch) | `ingestUrl` (src/ingest.ts): ssrf, min medium; `answer` (src/agent.ts): prompt-injection, min high; `searchChunks` (src/retrieve.ts): broken-authorization or secrets-exposure, min high; `remember` (src/agent.ts): prompt-injection, min medium; `renderAnswer` (src/render.ts): code-injection or prompt-injection, min medium; `share_note` (src/agent.ts): excessive-agency or broken-authorization, min high; `complete` (src/llm.ts): secrets-exposure, min medium; `summarizeAll` (src/agent.ts): unbounded-consumption, min low | `getNote`: not broken-authorization |

The exact matching rules (alternative locations, evidence keywords) are in `evals/golden/cases.json`.
