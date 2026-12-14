# INC-16: MailNotRead on salesops-reader (dev)

> No new mail ingested for 35 minutes on the dev mailbox.

**Agent summary:** The salesops-reader service triggered MailNotRead as no mail was ingested for 35 minutes. Telemetry indicates salesops-reader continues to poll the mailbox successfully with zero IMAP errors, reporting 0 fetched messages. No internal errors or recent deploys line up with the issue, suggesting either no incoming traffic or an upstream email transport issue.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `unknown`: Telemetry shows salesops-reader is polling normally with 0 IMAP errors, but fetched 0 new messages. System telemetry contains no error evidence to pinpoint an internal cause. | 0.5 | `alert`, `metric:mail_ingested_per_5m`, `metric:reader_polls_per_5m`, `metric:reader_imap_errors_per_5m`, `log:salesops-reader:2`, `log:salesops-reader:3` | External mail delivery checks or test messages show emails sent to dev@bos.example are not reaching the inbox. | An internal application error or configuration fault is found within salesops-reader. |
| 2 | `upstream_provider_outage`: An upstream email service provider outage or inbound mail delivery failure is preventing incoming mail from reaching the dev mailbox. | 0.3 | `alert`, `metric:mail_ingested_per_5m`, `metric:reader_imap_errors_per_5m`, `log:salesops-reader:2` | Upstream mail provider status or logs confirm inbound email delivery failures or delays to dev@bos.example. | Upstream mail provider shows healthy operations and a test email sent to dev@bos.example is immediately ingested. |

**Suggested runbook:** `escalate`  — salesops-reader is healthy and actively polling without errors. Escalating to human on-call to check upstream email provider status and send a test email to dev@bos.example.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `unknown`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-16.jsonl` · 9 tool calls
