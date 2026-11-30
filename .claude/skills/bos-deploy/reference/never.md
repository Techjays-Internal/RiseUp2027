# Never

Each rule says where it is enforced, so it does not depend on the prompt alone.

| Never | Why | Enforced by |
|---|---|---|
| Run `terraform apply`, `destroy`, `import`, `taint`, `state *`, `force-unlock` | A person approves and applies through `scripts/deploy.sh` | `.claude/settings.json` deny rules |
| Run `make up-*`, `down-*`, `deploy-*`, `destroy-*`, `app-deploy-*`, `aws codebuild start-build`, `bootstrap-apply`, `stop-*`, `start-*`, or `deploy.sh … deploy/destroy/apply` | Same: those change the sandbox | deny rules; and each asks a person to type an approval |
| Create, change or delete AWS resources with the CLI (`create-*`, `delete-*`, `put-*`, `run-instances`, `send-command`, …) | Infrastructure changes go through a reviewed plan | deny rules |
| Run `aws sso login` or `aws configure set`, ask for or handle access keys, secrets or session tokens | Credentials are the person's; never in chat or files | deny rules; `guard.py` fails hard-coded keys; `.env` holds no secret |
| Read or edit state files, `.terraform/`, `.plans/`, `.env`, `backend.hcl`, `~/.aws/credentials` | State and settings may hold account details | deny rules; `.gitignore` |
| Use the `bos` AWS profile, the BOS account `851725643801`, or any instance, security group, VPC or parameter named in the BOS `docs/` | BOOTCAMP.md | deny rules on `--profile bos`; `guard.py` (CKV_BOS_5); `preflight.sh` (profile, account, live identity); `allowed_account_ids` |
| Run any AWS command before `scripts/preflight.sh` has passed | It proves the credentials are the sandbox | `deploy.sh`, `app.sh`, `bootstrap.sh`, `instance.sh` all call it first |
| Use the SSM prefixes `/salesops-v15` or `/salesops-dev` | The real servers' secrets | `secrets` module validation; `guard.py` |
| Type an account ID, access key or password into any file | Account IDs come from `.env` via preflight | `guard.py` (hard-coded values; negative test `policies/tests/bad/hardcoded-credentials.tf.txt`) |
| Edit `modules/` to make an environment fit | Modules are shared; a change affects every environment | Review: report the gap instead |
| Put a `resource` block in an environment root | Roots compose modules only | Review |
| Add `checkov:skip` or relax a policy to pass a gate | The gate is the reviewer's, not yours | Review; skips need a reason a person signs off |
| Open port 22, 5432, 5540-5544, 8000, 8080, 8090 or any non-web port to anything | Only Caddy is published | `CKV_BOS_2`; the `security` module has no such input |
| Grant `ssm:GetParameter*` on `*` or `parameter/*` | Hosts read only their own prefix | `CKV_BOS_3`; `make app-preflight-<env>` proves it on the live host |
| Create an EBS volume without the `Snapshot` tag, or unencrypted | Data must be backed up and encrypted | `CKV_BOS_6`, `CKV_AWS_3` |
| Make a data store public (RDS `publicly_accessible`, S3 public access block off) | No public data stores | `CKV_AWS_17`, `CKV_AWS_53/54` |
| Add a NAT Gateway, a load balancer or a larger instance without saying what it costs | Personal sandbox budget | `cost_estimate.py` in every plan review; the budget alarm |
| Put a secret in a variable, tfvars, output, local or user data | Secrets never enter git or state | Review; `secrets` module design |
| Turn on the Gmail reader or worker, add Google sign-in, HubSpot or a real model key | BOOTCAMP.md | `docker-compose.sandbox.yml`; `BRAIN_MODEL = "fake"` |
| Send anything to an address in `reps.yaml`, `deploy/generated/` or `docker-compose.server.yml` | Real staff | Sandbox overlay empties the send allowlist |
| Upload to S3 (`aws s3 cp/sync`) or run `make app-deploy-*` | Release bundles hold internal BOS source; a person approves each upload | deny rules; `app.sh` asks for a typed approval |
| Ship a release that serves real people, turns the Gmail reader or worker on, or uses a real model key | BOOTCAMP.md | `app-deploy`: sandbox overlay in `COMPOSE_FILE`, hard stop if reader or worker runs; `BOS_ENV=dev` serves the demo rep only; `BRAIN_MODEL = "fake"` |
| Add files outside BOS's own top-level entries to the bos-v1.5 bundle | Anything else in the repo folder (this project, evidence, other projects) must never ship | `release.py` allowlist (D60) |
| Copy BOS repository contents into this project or anything published | Internal TechJays material | Review; the skill pack reads BOS from `$BOS_REPO_DIR` |
