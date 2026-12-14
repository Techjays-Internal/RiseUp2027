# INC-05: ApiErrorRateHigh on salesops-api (staging)

> salesops-api 5xx rate 64% for 10 minutes.

**Agent summary:** Deploy d-420 (salesops-api v1.5.3) renamed the setting BRAIN_ENDPOINT to BRAIN_URL without updating the service environment configuration. This causes requests to POST /api/leads to raise KeyError: 'BRAIN_URL' (500 status), leading to a 64% error rate. Rolling back deploy d-420 to v1.5.2 is recommended.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_deploy_config`: Deploy d-420 (salesops-api v1.5.3) renamed setting BRAIN_ENDPOINT to BRAIN_URL without updated environment configuration, causing missing env var BRAIN_URL and KeyError 500 responses on POST /api/leads. | 0.9 | `alert`, `deploy:d-420`, `log:salesops-api:26`, `log:salesops-api:27`, `metric:api_5xx_ratio` | Rolling back deploy d-420 to v1.5.2 or setting BRAIN_URL in the environment eliminates 500 errors on POST /api/leads. | 500 errors persist on POST /api/leads after reverting deploy d-420 or supplying BRAIN_URL. |
| 2 | `code_bug_in_release`: Unhandled KeyError in leads/enrich.py when BRAIN_URL environment variable is missing. | 0.1 | `log:salesops-api:26`, `log:salesops-api:27` | 500 errors continue after setting BRAIN_URL in the environment or reverting the deploy. | Reverting deploy d-420 or setting BRAIN_URL resolves the 500 errors. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-420"} — Rolling back deploy d-420 restores salesops-api to v1.5.2, resolving the KeyError: 'BRAIN_URL' 500 errors while environment configuration is updated.

**Gate:** proposal `p-abcd551d` accepted; dry run passed; would run `deploy/rollback.sh d-420`; waiting for human approval (not executed)

**Scored against truth:** true cause `bad_deploy_config`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-05.jsonl` · 9 tool calls
