# INC-13: BrainEventsStuck on brain (staging)

> Brain queue depth 230 and rising; events failing for 25 minutes.

**Agent summary:** Brain event processing is blocked because Postgres connection limits are saturated by salesops-api v1.5.5 (deploy d-450). Rolling back deploy d-450 will free Postgres connection slots and allow brain to process its queued events.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `code_bug_in_release`: Deploy d-450 of salesops-api (v1.5.5) introduced a lead export job that leaks database connections, driving postgres_connections_by_salesops_api to 84 and filling the Postgres 100-connection limit. Brain cannot connect to Postgres to process events, causing queue depth to rise. | 0.9 | `alert`, `deploy:d-450`, `metric:postgres_connections_by_salesops_api`, `metric:postgres_connections`, `log:postgres:24`, `log:brain:23` | Rolling back deploy d-450 of salesops-api reduces postgres_connections_by_salesops_api and allows brain to establish database connections and process queue events. | Database connection exhaustion persists after rolling back salesops-api v1.5.5. |
| 2 | `database_unavailable`: Postgres has hit its client connection limit and is rejecting new client connection attempts with FATAL errors, preventing brain from processing incoming events. | 0.7 | `alert`, `metric:postgres_connections`, `log:postgres:24`, `log:brain:23` | Terminating idle connections or restarting Postgres temporarily restores brain database connectivity and event processing. | Postgres connection pool exhaustion is immediately re-triggered by application services holding connections open. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-450"} — Rolling back deploy d-450 (salesops-api v1.5.5) will remove the lead export job that is leaking Postgres connections, restoring connection availability so brain can connect to Postgres and process its event backlog.

**Gate:** proposal `p-f7a7c53c` accepted; dry run passed; would run `deploy/rollback.sh d-450`; waiting for human approval (not executed)

**Scored against truth:** true cause `database_unavailable`, top-1 ❌, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-13.jsonl` · 12 tool calls
