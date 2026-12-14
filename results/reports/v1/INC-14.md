# INC-14: HostDiskFilling on host (staging)

> Root disk 88% used; full in about 2 hours at the current rate.

**Agent summary:** Deploy d-460 misconfigured DEDUPE_URL for the brain service, causing the deduplication store to be unreachable. As a result, brain is writing events without deduplication into Postgres at over 2,400 events per 5 minutes, expanding the database volume from 5.2 GB to 33 GB and bringing host disk usage to 88%. Rolling back deploy d-460 restores proper deduplication and stops the rapid disk consumption.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `bad_deploy_config`: Deploy d-460 changed DEDUPE_URL to an invalid endpoint, causing brain's deduplication store to be unavailable and writing thousands of un-deduplicated events into Postgres. | 0.95 | `alert`, `deploy:d-460`, `log:brain:6`, `metric:brain_events_stored_per_5m`, `metric:postgres_db_size_gb`, `metric:host_disk_used_pct`, `log:host:1` | Rolling back deploy d-460 restores the dedupe store connection, resolves the dedupe store warning in brain logs, and stabilizes brain_events_stored_per_5m back to nominal baseline (~78 per 5m). | Brain deduplication store functions correctly when connected to the DEDUPE_URL configured in d-460. |
| 2 | `database_growth`: Rapid Postgres database volume growth is directly consuming disk space on the host, causing host_disk_used_pct to reach 88%. | 0.85 | `alert`, `metric:postgres_db_size_gb`, `metric:host_disk_used_pct`, `log:host:1` | Postgres database volume /var/lib/docker/volumes/bos_pgdata accounts for the vast majority of disk consumption. | Host disk space is filled by container logs or other non-database paths. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-460"} — Rolling back deploy d-460 will restore brain's working DEDUPE_URL configuration, re-enabling event deduplication and stopping excessive writes to Postgres.

**Gate:** proposal `p-5daf79ac` accepted; dry run passed; would run `deploy/rollback.sh d-460`; waiting for human approval (not executed)

**Scored against truth:** true cause `database_growth`, top-1 ❌, top-3 ✅, runbook ✅ (expected `rollback_deploy`), evidence grounded ✅

Trace: `results/traces/v1/INC-14.jsonl` · 13 tool calls
