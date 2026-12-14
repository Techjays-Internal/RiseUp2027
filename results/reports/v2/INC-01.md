# INC-01: MailNotRead on salesops-reader (staging)

> No new mail ingested for 45 minutes on support@bos.example (normally every 5 minutes).

**Agent summary:** salesops-reader stopped ingesting emails following secret update d-311 to SSM parameter IMAP_PASSWORD. Logs show IMAP login failures with invalid credentials starting right after the configuration reload. Rolling back deploy d-311 should restore the working password and resume mail ingestion.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `mail_credentials_invalid`:  updated IMAP_PASSWORD parameter in SSM (deploy d-311) at 11:17:00Z, causing salesops-reader to reload settings and continuously fail IMAP authentication with [AUTHENTICATIONFAILED] Invalid credentials. | 0.95 | `alert`, `deploy:d-311`, `log:salesops-reader:1`, `log:salesops-reader:2`, `log:salesops-reader:3`, `metric:reader_imap_errors_per_5m`, `metric:mail_ingested_per_5m` | Reverting IMAP_PASSWORD secret change d-311 restores successful IMAP logins for salesops-reader. | IMAP login continues to fail after rolling back to the previous working password. |
| 2 | `upstream_provider_outage`: The upstream email provider is experiencing an authentication service degradation. | 0.05 | `log:salesops-reader:2` | IMAP login failures continue across all valid credentials and the upstream provider reports authentication outages. | Restoring the prior IMAP_PASSWORD parameter value resolves the authentication failures. |

**Suggested runbook:** `rollback_deploy` {"deploy_id": "d-311"} — Deploy d-311 updated IMAP_PASSWORD in SSM at 11:17:00Z, immediately after which salesops-reader reloaded its environment and began failing IMAP login with invalid credentials. Rolling back deploy d-311 will restore the previous known working credential version.

**Gate:** proposal `p-359abe8f` accepted; dry run **failed**: [{"check": "deploy_kind_in", "deploy_id": "d-311", "kinds": ["image", "config", "adapter"]}]; would run `deploy/rollback.sh d-311`; waiting for human approval (not executed)

**Scored against truth:** true cause `mail_credentials_invalid`, top-1 ✅, top-3 ✅, runbook ❌ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v2/INC-01.jsonl` · 11 tool calls
