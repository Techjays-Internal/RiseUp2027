# INC-03: HostDiskFilling on host (staging)

> Root disk 86% used (alarm at 85%); at the current rate it is full in about 5 hours.

**Agent summary:** Host disk usage reached 85.93% following deploy d-377, which enabled DEBUG logging on salesops-reader. The container log file grew to 14.2 GB due to raw IMAP logging. Setting salesops-reader log level back to INFO via set_log_level will stop log growth and recreate the container.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `log_volume_growth`: Deploy d-377 changed salesops-reader LOG_LEVEL to DEBUG, causing container logs to grow to 14.2 GB and pushing host disk usage past the 85% alert threshold. | 0.95 | `alert`, `deploy:d-377`, `metric:host_disk_used_pct`, `metric:container_log_bytes_salesops_reader_gb`, `log:host:1`, `log:salesops-reader:2` | Reverting salesops-reader LOG_LEVEL to INFO stops container log file growth and disk usage stabilizes. | Disk usage continues growing at the same rate after reducing salesops-reader log level. |
| 2 | `database_growth`:  | 0.05 | `alert`, `metric:postgres_db_size_gb` | Postgres database disk usage accounts for the bulk of host disk growth. | Postgres database size grew by only 0.2 GB (5.1 GB to 5.3 GB) over the 3-hour window compared to 14.2 GB of container logs. |

**Suggested runbook:** `set_log_level` {"level": "INFO", "service": "salesops-reader"} — Changing salesops-reader LOG_LEVEL back to INFO will halt verbose raw IMAP debug logging and recreate the container, stopping disk consumption.

**Gate:** proposal `p-ad573630` accepted; dry run passed; would run `bos-env set salesops-reader LOG_LEVEL=INFO && docker compose up -d salesops-reader`; waiting for human approval (not executed)

**Scored against truth:** true cause `log_volume_growth`, top-1 ✅, top-3 ✅, runbook ✅ (expected `set_log_level`), evidence grounded ✅

Trace: `results/traces/v1/INC-03.jsonl` · 12 tool calls
