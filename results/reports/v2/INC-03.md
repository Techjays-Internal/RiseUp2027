# INC-03: HostDiskFilling on host (staging)

> Root disk 86% used (alarm at 85%); at the current rate it is full in about 5 hours.

**Agent summary:** Deploy d-377 set LOG_LEVEL=DEBUG on salesops-reader, generating over 14 GB of log output and pushing host disk utilization past the 85% alert threshold. Database growth during the same window was minimal (0.2 GB). Returning salesops-reader log level to INFO via set_log_level will halt the excessive log generation.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `log_volume_growth`: Deploy d-377 enabled LOG_LEVEL=DEBUG on salesops-reader, causing verbose IMAP logging that grew container log size to 14.2 GB and filled host disk space to 86%. | 0.95 | `deploy:d-377`, `log:salesops-reader:2`, `metric:container_log_bytes_salesops_reader_gb`, `log:host:1`, `metric:host_disk_used_pct`, `alert` | Reverting salesops-reader LOG_LEVEL to INFO stops log volume growth and stabilizes host disk usage. | Host disk usage continues rising rapidly after salesops-reader log level is set back to INFO. |
| 2 | `database_growth`:  | 0.05 | `metric:postgres_db_size_gb` | Postgres database storage growth accounts for the host disk space depletion. | Postgres database size grew by only 0.2 GB (from 5.1 GB to 5.3 GB) over 3 hours, ruling out database growth as the primary cause. |

**Suggested runbook:** `set_log_level` {"level": "INFO", "service": "salesops-reader"} — Change salesops-reader log level back to INFO to stop excessive DEBUG logging and container log growth.

**Gate:** proposal `p-9d711ddd` accepted; dry run passed; would run `bos-env set salesops-reader LOG_LEVEL=INFO && docker compose up -d salesops-reader`; waiting for human approval (not executed)

**Scored against truth:** true cause `log_volume_growth`, top-1 ✅, top-3 ✅, runbook ✅ (expected `set_log_level`), evidence grounded ✅

Trace: `results/traces/v2/INC-03.jsonl` · 11 tool calls
