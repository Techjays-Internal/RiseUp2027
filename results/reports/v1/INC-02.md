# INC-02: BrainEventsStuck on brain (staging)

> Brain queue depth 412 and rising; oldest unprocessed event is 38 minutes old.

**Agent summary:** Deploy d-412 failed during database migration (DuplicateTable on 'recall_index'), preventing the memory container from starting due to schema mismatch. As a result, memory is unavailable (HTTP 503) and brain event processing has stalled with queue depth rising to 412. Rolling back deploy d-412 will restore memory service operation.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `failed_migration`: Deploy d-412 attempted database migration 8d20, which failed because relation 'recall_index' already exists. Memory service v1.5.4 aborted startup due to schema mismatch (code expects 8d20, DB is at 7c1e), making memory unavailable and causing brain event processing to fail and queue up. | 0.95 | `alert`, `deploy:d-412`, `log:memory-migrate:2`, `log:memory-migrate:3`, `log:memory:1`, `log:brain:1`, `metric:memory_up`, `metric:brain_queue_depth`, `metric:brain_events_processed_per_5m` | Alembic migration 8d20 fails with DuplicateTable error on recall_index, preventing memory service from starting due to schema mismatch. | Memory migration 8d20 completes successfully and memory service reports healthy status on v1.5.4. |
| 2 | `bad_deploy_config`: Deploy d-412 introduced invalid configuration settings for the memory container. | 0.05 | `deploy:d-412`, `log:memory:1` | Memory container failure is caused by misconfigured environment variables or deploy parameters in d-412 independent of DB schema. | Memory failure is explicitly logged as database schema mismatch following migration error. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-412"} — Rolling back deploy d-412 will revert memory service to its previous working release (v1.5.3) compatible with DB schema 7c1e, allowing the memory service to start and brain event queue processing to resume.

**Gate:** proposal `p-fd72642d` accepted; dry run passed; would run `deploy/rollback.sh d-412`; waiting for human approval (not executed)

**Scored against truth:** true cause `failed_migration`, top-1 ✅, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-02.jsonl` · 14 tool calls
