# INC-05: ApiErrorRateHigh on salesops-api (staging)

> salesops-api 5xx rate 64% for 10 minutes.

**Agent summary:** salesops-api error rate spiked to ~64% following deploy d-420 (v1.5.3), which renamed setting BRAIN_ENDPOINT to BRAIN_URL without setting the environment variable in the container. Requests to /api/leads fail with KeyError: 'BRAIN_URL'. Rolling back deploy d-420 restores service to v1.5.2.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_deploy_config`: Deploy d-420 renamed BRAIN_ENDPOINT to BRAIN_URL in salesops-api v1.5.3, but the container environment variable was not updated, causing KeyError: 'BRAIN_URL' on /api/leads and spiking 5xx error rate to 64%. | 0.95 | `alert`, `deploy:d-420`, `log:salesops-api:25`, `log:salesops-api:26`, `log:salesops-api:27`, `log:salesops-api:29`, `metric:api_5xx_ratio` | Environment variable BRAIN_URL is missing in salesops-api deployment config while v1.5.3 requires it. | Environment variable BRAIN_URL is set in deployment config and salesops-api still fails. |
| 2 | `code_bug_in_release`: The v1.5.3 release introduced an unhandled exception when processing lead enrichment requests. | 0.05 | `log:salesops-api:27`, `log:salesops-api:29` | BRAIN_URL is present in the container environment but leads/enrich.py fails to read it due to a logic bug. | Setting BRAIN_URL or rolling back deploy d-420 restores successful endpoint responses. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-420"} — Rolling back deploy d-420 will restore salesops-api to version v1.5.2, resolving the KeyError exceptions and restoring API endpoints to normal operation.

**Gate:** proposal `p-7b7b363b` accepted; dry run passed; would run `deploy/rollback.sh d-420`; waiting for human approval (not executed)

**Scored against truth:** true cause `bad_deploy_config`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-05.jsonl` · 9 tool calls
