# The agent's own report (verbatim, 3 Dec 2026)

Returned by the agent that generated `infra/envs/staging` from `staging-prompt.md`. It ran 16 tool calls in about
11 minutes. My review is in `review.md`.

---

I created `infra/envs/staging`, a staging environment shaped like production, and it passed every check the skill pack
asks for. The offline plan creates 51 resources and changes or deletes nothing. Checkov passed and guard.py
(`CKV_BOS_5`) passed. Nothing touched AWS and nothing was applied.

**Files written** (all in `infra/envs/staging/`):
- `main.tf`: starts with a comment block that sets out the environment spec, then has only module calls. There are no `resource` blocks.
- `providers.tf`, `variables.tf`, `versions.tf`: copied unchanged from dev. The tags pick up `Environment = "staging"` from the local name.
- `outputs.tf`: the same outputs as dev. Only one description changed ("The staging host.").
- `terraform.tfvars`: us-east-1, us-east-1a, the same owner as dev. No secrets and no personal details.
- `backend.hcl.example`: key is `envs/staging/terraform.tfstate`.

I did not edit anything in `infra/modules/`.

**What differs from dev**, following the skill pack's staging column (resources are named `bos-staging`, SSM prefix `/bos-staging`):

| Setting | dev | staging |
|---|---|---|
| Instance type | `t4g.small` | `t4g.medium` |
| Swap | 4 GB | 0 |
| Root volume | 30 GB | 50 GB |
| `bos_env` | `dev` | `prod` |
| `detailed_monitoring` | module default (true) | `true`, set explicitly |
| `backup.enable_frequent` | false | true (every 4 h, keep 12; daily snapshots keep 7) |
| `monitoring.auto_recover` | false | true |
| Monthly budget | $25 | $60 |
| Scheduler | on | none (always on) |
| CIDR | 10.40.0.0/16 | 10.41.0.0/16 |
| Flow log retention | 14 days | 30 days |

These stay the same as dev:
- the fake model (`BRAIN_MODEL = "fake"`)
- the sandbox Compose overlay, which keeps the Gmail reader and worker off
- `termination_protection = false`
- a 7-day KMS deletion window
- the `ops_access` module, created only when `github_repository` is set

**Checks run:**
- `terraform fmt -recursive infra`: clean.
- `bash infra/scripts/offline-plan.sh staging`: exit 0.
- The plan shows the staging values: t4g.medium, 50 GB volume, detailed monitoring on, the auto-recover alarm, a 4-hourly `Purpose=4h` snapshot schedule, a $60 budget, the 10.41.0.0/16 network and 30-day log retention.
- Checkov: 165 passed, 0 failed, 2 skipped. The skips come from the repo's existing `checkov-plan.yaml`; I added no `checkov:skip`.
- `python infra/policies/guard.py`: passed on `infra/` and on the plan.
- The only open ports in the summary are tcp 80, tcp 443 and udp 443 (QUIC) from 0.0.0.0/0. That is the intended web-only exposure through `ingress_cidrs`, same as dev.

**For the reviewer to look at:**
1. **Staging leans on `server.env` to stay away from the real production server.** `deploy/aws/env-from-ssm.py` falls back to the real production prefix and hostname (`/salesops-v15`, `100-60-140-19.sslip.io`) for any key missing from `server.env`. Its "never prod's prefix" check only covers `BOS_ENV=dev`. The host module writes `/bos-staging` and the staging hostname, so this plan is fine. But if `server.env` were ever missing on the staging host, the deploy would quietly aim at the real production prefix. In the sandbox account that prefix shouldn't exist, so it would fail rather than reach production. Fixing it properly means changing BOS application code (apply the same check to non-default prod hosts), not Terraform.
2. **`BOS_ENV=prod` turns on production feature flags**, such as prospect research and meeting prep, which also run on dev. With HubSpot and Google OAuth left `unset` and the fake model, nothing should reach the outside. The sandbox overlay is still not picked up by the deploy script on its own: `infra/compose/README.md` documents this gap, and it applies to staging as it does to dev.
3. **No scheduler** means the host runs 24/7 and costs more than dev. The $60 budget is the skill pack's figure, and staging should be torn down when it's not in use. I left `cpu_credit_alarm` and `budget_filter_by_tag` at their defaults (true). The budget filter only counts costs if the Environment cost-allocation tag is turned on in Billing.
4. I set `swap_size_gb = 0`, `detailed_monitoring = true` and `frequent_retain_count = 12` explicitly, even though they match the module defaults, so the prod shape is visible in the root.
5. The offline plan uses a fake account and AMI. It doesn't check real AMIs, IAM or refresh behaviour, so a sandbox plan is still needed before any apply.

I found no gap in any module.
