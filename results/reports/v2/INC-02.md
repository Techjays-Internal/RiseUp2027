# INC-02: BrainEventsStuck on brain (staging)

> Brain queue depth 412 and rising; oldest unprocessed event is 38 minutes old.

**Agent summary:** Brain queue depth is rising because the memory service failed to start following deploy d-412. Migration 8d20 failed with a DuplicateTable error for 'recall_index', leaving the database schema at version 7c1e while memory v1.5.4 expected 8d20. Rolling back deploy d-412 will restore memory to v1.5.3 matching schema 7c1e and resolve the memory recall failures.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `failed_migration`: Deploy d-412 attempted to run database migration 8d20 to add recall_index, but failed with DuplicateTable because recall_index already existed. As a result, the schema version remained at 7c1e while memory v1.5.4 requires 8d20, causing memory to crash on startup and brain recall requests to fail. | 0.95 | `alert`, `deploy:d-412`, `log:memory-migrate:2`, `log:memory-migrate:3`, `log:memory:1`, `metric:memory_up`, `log:brain:1`, `metric:brain_queue_depth` | memory-migrate logs show DuplicateTable error for recall_index and memory startup aborts with schema version mismatch. | memory-migrate completes successfully and memory service starts serving recall endpoints. |
| 2 | `database_unavailable`: Postgres database service is down or out of connection capacity. | 0.05 | `metric:postgres_connections`, `log:postgres:26` | Postgres is unreachable or refusing active connections. | Postgres logs show normal vacuums and postgres_connections remains healthy around 22 active connections. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-412"} — Rolling back deploy d-412 will restore the memory service to image version v1.5.3, which expects schema version 7c1e. Since the database schema remained at 7c1e, memory v1.5.3 will start successfully and allow brain to drain its backlog.

**Gate:** proposal `p-8a98d839` accepted; dry run passed; would run `deploy/rollback.sh d-412`; waiting for human approval (not executed)

**Scored against truth:** true cause `failed_migration`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-02.jsonl` · 13 tool calls
