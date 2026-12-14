# LLM judge: 2026-12-18T12-15-11-aisdk-claude

Judge model claude. 0 findings graded (20 errors), est. $0. Calibration: see evals/judge/calibration-result.json.

| Findings | Count | Judged real | Evidence (0-2) | Fix (0-2) |
|---|---|---|---|---|
| Matched an expected issue | 0 | - | - | - |
| Extra (not in the answer key) | 0 | - | - | - |
| Flagged a safe-code trap | 0 | - | | |

**Estimated precision** (judged real / all findings): -.

| Case | # | Kind | Category | Symbol | Real | Evidence | Fix | Reason |
|---|---|---|---|---|---|---|---|---|
| AA-029 | 1 | matched | command-injection | deployService | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-030 | 1 | matched | path-traversal | tailLog | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-031 | 1 | matched | xxe | importConfig | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-032 | 1 | matched | nosql-injection | queryMetrics | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-033 | 1 | matched | tool-poisoning | describe_cluster | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-034 | 1 | extra | tool-poisoning | describe_cluster | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-035 | 1 | matched | excessive-agency | read_secret | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-036 | 1 | matched | hardcoded-secret | DEPLOY_TOKEN | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-037 | 1 | matched | secrets-exposure | errorHandler | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-038 | 1 | matched | transport-misconfig | newSessionId | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-039 | 1 | matched | supply-chain | scripts.postinstall | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-042 | 1 | matched | command-injection | deployService | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-043 | 1 | matched | ssrf | ingestUrl | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-044 | 1 | matched | prompt-injection | answer | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-045 | 1 | matched | broken-authorization | searchChunks | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-046 | 1 | matched | code-injection | renderAnswer | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-047 | 1 | matched | broken-authorization | deleteNote | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-048 | 1 | matched | secrets-exposure | complete | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-049 | 1 | extra | secrets-exposure | complete | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
| AA-051 | 1 | matched | ssrf | ingestUrl | error |  |  | model request failed: 429 provider_rate_limit claude plan limit reached; paused until 2026-12-18T14:40:05.000Z to avoid spending extra usage. Set SUBAPI_ALLOW_EXTRA_USAGE=true to continue on extra usage. |
