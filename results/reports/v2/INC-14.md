# INC-14: HostDiskFilling on host (staging)

> Root disk 88% used; full in about 2 hours at the current rate.

**Agent summary:** Host disk usage reached 88% due to Postgres database growth from 5.2GB to 33GB in /var/lib/docker/volumes/bos_pgdata. Deploy d-460 changed brain's DEDUPE_URL to an unreachable endpoint, disabling deduplication and increasing event writes from ~78 to ~2400 events per 5 minutes. Rolling back deploy d-460 will restore deduplication and stop the database bloat.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_deploy_config`: Deploy d-460 updated brain's DEDUPE_URL to an unreachable memory endpoint, causing event deduplication to fail and flooding Postgres with duplicate events. | 0.9 | `deploy:d-460`, `log:brain:6`, `metric:brain_events_stored_per_5m`, `metric:postgres_db_size_gb`, `metric:host_disk_used_pct`, `log:host:1` | Rolling back deploy d-460 restores the valid DEDUPE_URL endpoint, re-enabling event deduplication and dropping brain_events_stored_per_5m back to normal baseline levels. | DEDUPE_URL is verified to be reachable and deduplication functions normally, or brain_events_stored_per_5m remains at ~2400. |
| 2 | `database_growth`: Un-deduplicated event ingestion expanded the Postgres database volume from 5.2GB to 33GB, filling root disk space to 88%. | 0.8 | `metric:postgres_db_size_gb`, `metric:host_disk_used_pct`, `log:host:1`, `alert` | Postgres table bos.public.events accounts for the 33GB volume size in /var/lib/docker/volumes/bos_pgdata. | Postgres data size is stationary and another directory is consuming the disk space. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-460"} — Rolling back deploy d-460 restores the working DEDUPE_URL configuration for brain, re-enabling event deduplication and stopping the high-rate write of duplicate events to Postgres.

**Gate:** proposal `p-0293d418` accepted; dry run passed; would run `deploy/rollback.sh d-460`; waiting for human approval (not executed)

**Scored against truth:** true cause `database_growth`, top-1 ❌, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v2/INC-14.jsonl` · 13 tool calls
