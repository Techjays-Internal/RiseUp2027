# INC-13: BrainEventsStuck on brain (staging)

> Brain queue depth 230 and rising; events failing for 25 minutes.

**Agent summary:** Deploy d-450 (salesops-api v1.5.5) introduced a connection leak that exhausted Postgres max connections (100 total, 84 held by salesops-api). This caused connection failures in brain ('FATAL: sorry, too many clients already') and built up an event queue backlog of 230 events. Rolling back deploy d-450 is recommended to restore database availability and resume event processing.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `code_bug_in_release`: Deploy d-450 (salesops-api v1.5.5) introduced a connection leak in the new lead export job, causing salesops-api Postgres connections to rise from 8 to 84 and exhaust the 100-connection limit. As a result, brain cannot open DB connections to process events, causing queue depth to rise to 230. | 0.9 | `alert`, `deploy:d-450`, `metric:postgres_connections`, `metric:postgres_connections_by_salesops_api`, `log:postgres:23`, `log:postgres:24`, `log:brain:23`, `log:salesops-api:22` | Rolling back deploy d-450 to salesops-api v1.5.4 releases leaked Postgres connections and allows brain event processing to resume. | Postgres connection count remains at max_connections after rolling back salesops-api v1.5.5. |
| 2 | `database_unavailable`: Postgres reached its maximum client connection limit (100 connections), rejecting new connection attempts from brain with 'FATAL: sorry, too many clients already'. | 0.1 | `alert`, `metric:postgres_connections`, `metric:postgres_connections_by_brain`, `log:postgres:24`, `log:brain:26` | Postgres connection pool remains exhausted even after salesops-api traffic is stopped. | Postgres connection exhaustion resolves upon rolling back salesops-api. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-450"} — Rolling back deploy d-450 (salesops-api v1.5.5) will restore salesops-api to v1.5.4, stopping the connection leak and freeing Postgres connections for brain event processing.

**Gate:** proposal `p-286f1280` accepted; dry run passed; would run `deploy/rollback.sh d-450`; waiting for human approval (not executed)

**Scored against truth:** true cause `database_unavailable`, top-1 ❌, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-13.jsonl` · 12 tool calls
