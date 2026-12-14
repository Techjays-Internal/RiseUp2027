# INC-12: MailNotRead on salesops-reader (staging)

> No new mail ingested for 40 minutes on sales@ and support@.

**Agent summary:** salesops-reader stopped ingesting emails due to 30-second IMAP connection timeouts attempting to connect to imap.mailhost.example:993. Host logs confirm the upstream provider status API reports a major IMAP outage. Escalate to monitor upstream provider recovery.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `upstream_provider_outage`: Upstream email provider imap.mailhost.example is experiencing a major IMAP outage, causing connection timeouts when salesops-reader attempts to ingest mail. | 0.95 | `alert`, `log:salesops-reader:1`, `log:salesops-reader:2`, `log:salesops-reader:3`, `log:host:26`, `metric:reader_imap_timeouts_per_5m`, `metric:mail_ingested_per_5m` | imap.mailhost.example resolves IMAP service outage and salesops-reader resumes normal ingestion. | Upstream mail host status turns healthy and IMAP connection timeouts persist due to local factors. |
| 2 | `network_partition`: Internal network or egress blocking port 993 to the mail server. | 0.05 | `log:salesops-reader:1`, `metric:reader_imap_timeouts_per_5m` | Outbound egress to port 993 is blocked internally while upstream IMAP is confirmed operational. | Upstream provider status page explicitly confirms an IMAP outage. |

**Suggested runbook:** `escalate`  — The issue is caused by an outage at third-party provider imap.mailhost.example. Restarting or reconfiguring BOS services will not resolve the upstream outage. Escalate to human operator for tracking upstream resolution.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `upstream_provider_outage`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-12.jsonl` · 12 tool calls
