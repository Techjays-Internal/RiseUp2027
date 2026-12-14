# INC-16: MailNotRead on salesops-reader (dev)

> No new mail ingested for 35 minutes on the dev mailbox.

**Agent summary:** The MailNotRead alert triggered for salesops-reader on dev after no new emails were ingested for 35 minutes. salesops-reader continues polling IMAP normally with zero authentication or connection errors, fetching 0 messages per poll. The root cause is likely an upstream mail delivery outage or absence of inbound emails to the dev mailbox.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `upstream_provider_outage`: An upstream mail provider outage or email routing delay is preventing incoming emails from reaching the dev mailbox. | 0.65 | `alert`, `metric:mail_ingested_per_5m`, `metric:reader_polls_per_5m`, `metric:reader_imap_errors_per_5m`, `log:salesops-reader:1`, `log:salesops-reader:2`, `log:salesops-reader:3` | Upstream mail server logs or provider status dashboard reports an active incident or mail queue backup. | Sending a test email directly to dev@bos.example is delivered immediately and ingested by salesops-reader. |
| 2 | `unknown`: No emails were sent to the dev environment mailbox during this timeframe, causing ingested mail metrics to drop to zero naturally. | 0.35 | `alert`, `metric:mail_ingested_per_5m`, `metric:reader_polls_per_5m`, `log:salesops-reader:3` | Sending a manual test email to dev@bos.example succeeds and increases mail_ingested_per_5m. | Upstream email provider confirms mail delivery failure or outage. |

**Suggested runbook:** `escalate`  — salesops-reader is healthy and executing regular polls without IMAP connection or authentication errors. Escalation to a human operator is needed to verify upstream mail delivery or send test emails.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `unknown`, top-1 ❌, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-16.jsonl` · 9 tool calls
