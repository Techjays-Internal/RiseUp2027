# INC-01: MailNotRead on salesops-reader (staging)

> No new mail ingested for 45 minutes on support@bos.example (normally every 5 minutes).

**Agent summary:** salesops-reader stopped ingesting emails for support@bos.example due to IMAP authentication failures immediately following secret deploy d-311 (updating /bos-staging/IMAP_PASSWORD). Escalating to on-call human to verify and correct the IMAP password secret.

| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |
|---|---|---|---|---|---|
| 1 | `mail_credentials_invalid`: The IMAP password updated in secret deploy d-311 is invalid or wrong, causing salesops-reader to fail IMAP authentication for support@bos.example. | 0.95 | `alert`, `deploy:d-311`, `log:salesops-reader:1`, `log:salesops-reader:2`, `log:salesops-reader:3`, `log:salesops-reader:5`, `metric:mail_ingested_per_5m`, `metric:reader_imap_errors_per_5m` | Verifying or restoring the correct IMAP password in SSM allows salesops-reader to authenticate successfully. | IMAP login succeeds using the current credentials in /bos-staging/IMAP_PASSWORD. |
| 2 | `bad_deploy_config`: Secret deploy d-311 applied a bad or corrupted configuration value for IMAP_PASSWORD in SSM. | 0.7 | `deploy:d-311`, `log:salesops-reader:1`, `log:salesops-reader:2` | Inspecting SSM parameter /bos-staging/IMAP_PASSWORD version 7 reveals a malformed or typoed secret configuration. | The parameter value in SSM is formatted correctly and matches the expected credential structure. |

**Suggested runbook:** `escalate` {} — Updating or correcting secret credentials in SSM / mail provider requires human intervention to set valid credentials.

**Gate:** escalated to a human; no action proposed

**Scored against truth:** true cause `mail_credentials_invalid`, top-1 ✅, top-3 ✅, runbook ✅ (expected `escalate`), evidence grounded ✅

Trace: `results/traces/v1/INC-01.jsonl` · 11 tool calls
