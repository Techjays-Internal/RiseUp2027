# Security policy

## Reporting a vulnerability

Please report a suspected vulnerability privately to the repository owner through a GitHub private
security advisory: open the repository's **Security** tab and choose **Report a vulnerability**. Do not
open a public issue or pull request for a security problem, and do not include live credentials, account
identifiers or customer data in the report.

Include what is affected (command, package or file), how to reproduce it, and the impact you expect. The
owner will acknowledge the report, agree a fix and a disclosure date with you, and credit you in the
advisory if you wish.

## Supported versions

| Version | Supported |
|---|---|
| `main` (latest commit) | Yes |
| Other branches, tags and earlier snapshots | No |

Fixes are made on `main` only.

## Security model

infra-pilot plans and changes cloud infrastructure, so its main controls keep a human in charge of every
change and keep the model away from secrets and arbitrary commands:

- **Human approval gate.** Nothing is applied, destroyed or remediated without an approval bound to the
  exact plan or runbook steps (a typed `yes` at a terminal, or an approved pull request). Delegated approval
  is opt-in, scoped to named apps and environments, time-boxed, and never available for `prod`.
- **Security and policy gates before approval.** Every plan passes TFLint, Checkov (with custom checks),
  Trivy, Conftest policies and gitleaks; blocking findings stop the run unless an entry in the
  risk-acceptance register accepts them with a reason and an expiry.
- **Read-only triage tools.** The AI investigation can only call read-only tools; the AWS and kubectl
  command tools enforce an allowlist of describe, list and get operations in code and refuse secret values,
  credentials, profiles, endpoints and file arguments.
- **Runbook allowlist.** Remediation is limited to one runbook from the reviewed catalogue in `runbooks/`,
  with typed actions and bounded parameters (no shell), checked against the guardrail templates in
  `templates/` before anyone is asked to approve.
- **Secret redaction.** Evidence, tool output, run traces and experience memory are redacted before they
  reach the model or are written to disk; the scanner records environment variable names only, never
  values.
- **No secrets in the repository.** Credentials come from the shell environment, the AWS CLI profile or a
  cloud secret manager at run time; no account ID, key or state bucket name is committed, and `.env` is
  git-ignored (`.env.example` holds names and placeholders only).
- **Secret scanning in CI.** The `secrets.yml` workflow runs a pinned, checksum-verified gitleaks over the
  full git history and the checked-out tree on every push and pull request.

Details, with the code and tests that enforce each control:

- [docs/GUARDRAILS.md](docs/GUARDRAILS.md): guardrails of the incident-triage agent.
- [docs/security/](docs/security/): security scan report and results of the repository
  ([SECURITY-REPORT.md](docs/security/SECURITY-REPORT.md)).
