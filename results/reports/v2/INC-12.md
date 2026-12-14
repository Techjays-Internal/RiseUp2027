# INC-12: MailNotRead on salesops-reader (staging)

> No new mail ingested for 40 minutes on sales@ and support@.

**Agent summary:** salesops-reader stopped ingesting email due to IMAP connection timeouts starting around 13:38 UTC. Host logs confirm an external status check returned a major IMAP outage for imap.mailhost.example.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `upstream_provider_outage`: The external email provider mailhost.example is experiencing a major IMAP outage, causing connection timeouts in salesops-reader and stopping mail ingestion. | 0.95 | `alert`, `log:salesops-reader:1`, `log:salesops-reader:2`, `log:salesops-reader:3`, `log:host:26`, `metric:reader_imap_timeouts_per_5m`, `metric:mail_ingested_per_5m` | The mailhost.example status page or direct IMAP connectivity tests confirm an ongoing IMAP outage at the external provider. | IMAP connections to imap.mailhost.example:993 succeed and mailhost.example status returns operational. |

**Suggested runbook:** `escalate`  — The issue is caused by a third-party email provider outage (mailhost.example IMAP service). No internal BOS container restart or config change can fix external provider downtime, so human escalation is required to monitor provider status.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `upstream_provider_outage`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-12.jsonl` · 12 tool calls
