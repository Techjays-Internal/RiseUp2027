# Decision log

Choices and the reasons for them. "AI" means the coding agent; every decision here is mine to own. All of these were
made on **3 Dec 2026**. They're grouped under the playbook day whose task they belong to, not the day they were made.

## Monday tasks: framing

**D1. Terraform 1.15, not OpenTofu.** Terraform 1.11+ has *write-only arguments* (`value_wo`) plus ephemeral
resources, so generated secrets never enter state or a plan file. That was the deciding feature (see D6). OpenTofu
would also work, but its ephemeral/write-only support differs, and this keeps one tool. Pinned: roots
`required_version >= 1.11`, AWS provider `~> 6.0`, CI on 1.15.8.

**D2. Keep today's hosting shape: one EC2 host per environment, Docker Compose on it. No ECS, EKS or RDS.**
`docker-compose.server.yml` *is* the production spec. BOS's deploy script, alerts, preflight and reset all assume one
host with Compose and a local Postgres volume. Moving to ECS or RDS would be a re-platforming project with no BOS
team asking for it. Terraform's job here is to make the existing shape reproducible and reviewable.

**D3. Region us-east-1, as a constraint, not a preference.** `deploy/aws/env-from-ssm.py` hard-codes
`REGION = "us-east-1"`. A host in another region would fail to read its parameters at deploy time. The region is a
variable in `terraform.tfvars` so nothing is hard-coded in modules, but README and the skill pack say why it's this
one.

**D4. Remote state: S3 with `use_lockfile = true`, no DynamoDB.** Terraform 1.10+ locks with a lock object in the
bucket. That's one less resource to create, pay for and forget at teardown. The bucket is versioned (old states are
the undo), KMS-encrypted, public access blocked, TLS only. The key layout `envs/<env>/terraform.tfstate` lets the
apply role for one environment write only its own state.

**D5. How secrets reach Terraform: they don't.** No secret is ever a Terraform input. Three kinds of parameter
(module `secrets`):
- *generated*: `ephemeral "random_password"` written through `value_wo`, so never in state or plan;
- *placeholder*: created as `unset`, the value `env-from-ssm.py` already treats as "not set yet", with
  `ignore_changes = [value]`. Seed mints the Memory tokens later, and Google OAuth stays unset in the bootcamp;
- *setting*: `BRAIN_MODEL = "fake"`.
Personal or account values (account ID, alarm emails, bootstrap ARNs) come from `.env` as `TF_VAR_*`, never from a
committed file.

**D6. Studied repos for the week:** `terraform-aws-modules` (module interfaces) and Langfuse's Compose and Helm files
(how a multi-service app separates migrations, health and secrets). Plus bos-v1.5 itself. See LEARNINGS.md.

## Tuesday tasks: module library

**D7. Split by lifecycle and blast radius, not by AWS service.** Ten small modules: `network`, `kms`, `secrets`,
`host`, `backup`, `monitoring`, `scheduler`, `ops-access` per environment, plus `state-backend` and `github-oidc` for
bootstrap. The test I used: "would a team want to swap or omit this alone?" Dev omits nothing but turns off
`auto_recover`; a future environment might skip `scheduler`; `ops-access` exists only with a GitHub repo. I rejected a
single `bos-environment` wrapper module. It would make each environment a 10-line file, and with it the agent skill
pack would have nothing to learn: a dev/staging difference would hide inside the wrapper's defaults instead of
showing in the root.

**D8. Interfaces copied from terraform-aws-modules:** typed and described variables, `validation` blocks on anything
with a format, outputs for what the next module needs, safe defaults (encrypted, IMDSv2, termination protection
**on**, flow logs on, 30-day KMS deletion window). Environments opt *out* explicitly and say why
(`termination_protection = false # sandbox: teardown must work in one approved step`).

**D9. Nothing that needs an AWS lookup is required.** AZs, AMI and account ID are inputs; the AMI falls back to
Canonical's public SSM parameter. `aws_caller_identity` is used only in bootstrap. This is what makes the **offline
plan** possible: the real root, planned with fake credentials, from a fresh clone. It also means account IDs are
always passed in, never typed into code (the old IAM JSON in `deploy/aws/iam/` has the account and instance IDs
written in).

**D10. The host module ignores AMI and user-data drift** (`ignore_changes = [ami, user_data]`). The AMI is looked up as
"current Ubuntu 24.04". Without `ignore_changes`, every new Ubuntu release would plan a *replacement* of the host, and
with it the Postgres volume, which lives on the root disk. Rebuilds are deliberate (`-replace=`). To verify in the
sandbox: plan twice a week apart and confirm 0 to replace.

**D11. Instance metadata hop limit 1.** Containers on the Docker bridge are one hop further away, so they can't reach
IMDS and borrow the host role, which can read every secret of the environment. BOS's services don't need IMDS
(env-from-ssm.py runs on the host).

**D12. Generated passwords are letters and digits only.** `docker-compose.yml` pastes them into
`postgresql://user:PASSWORD@host` URLs; `@ : / #` would break them. `PERSON_TOKEN_ENCRYPTION_KEY` is generated in Fernet
shape: 43 base64url characters plus `=`.

**D13. Settings are SecureStrings too.** checkov CKV2_AWS_34 flagged `BRAIN_MODEL` as an unencrypted String.
`env-from-ssm.py` reads with `--with-decryption`, so the type doesn't matter to BOS, and one rule ("everything under
the prefix is encrypted") is simpler than deciding what's secret enough.

## Wednesday tasks: skill pack and staging

**D14. Skill pack = instructions + enforcement.** `.claude/skills/bos-infra/` tells the agent the conventions and
the module catalog. `.claude/settings.json` *denies* `terraform apply/destroy/state/import`, `bos-env.sh up/down/apply`,
`--profile bos`, and reading state, `.plans/` and `.env`. A rule that exists only in a prompt is a suggestion.

**D15. Staging generated by an agent from the pack, with a 4-line prompt** (`evidence/week1/agent/`). The agent got no
conversation context, only the repo. My review of its output is in `evidence/week1/agent/review.md`.

**D16. Same modules fit both environments, with one gap logged.** Dev and staging differ only in values (sizes, swap,
4-hourly snapshots, auto-recover, scheduler on/off, budget, CIDR). One real misfit: the BOS deploy script accepts only
`BOS_ENV=dev|prod`, so staging must say `prod`. That's correct (it deploys production branches), but the name is
confusing. I decided the *module* stays honest to BOS (`bos_env` validated to `dev|prod`) rather than inventing a
`staging` value BOS would refuse at deploy time.

**D17. Staging is always on, no scheduler.** Production-shaped means always on. In a sandbox the cost lever is
teardown (`make down ENV=staging`), not office hours, and that's documented.

## Thursday tasks: plan review and policy gates

**D18. checkov as the policy tool, with our rules in Python checks.** It reads both HCL and plan JSON, ships the AWS
checks we wanted to start from, and custom checks are about 40 lines of Python each. I chose it over conftest/OPA:
Rego would be a second language for a five-person team, and checkov's plan mode gives the same "what will happen"
view. Pinned at 3.4.14.

**D19. Five BOS rules (CKV_BOS_1 to 5)**, each traced to a line in the BOS docs (infra/policies/README.md). Evidence
that they catch a bad change: `infra/policies/tests/run.sh` (SSH, exposed Postgres, `GetParameter*` on `*`, untagged
scratch host, reused production IDs).

**D20. Triage of the first static scan (344 passed, 15 failed).** Every failure got a decision, not a blanket skip:
- *Fixed:* CKV_BOS_3 (our own rule) flagged `ssm:*` on `*` in my permissions boundary, so I narrowed it to
  `parameter/bos-*` and named SSM-agent actions. CKV_AWS_297: schedules now use the environment key, and the scheduler
  role can decrypt it. CKV2_AWS_64: the state key has an explicit policy. CKV2_AWS_34: settings are SecureStrings (D13).
  CKV_AWS_126: detailed monitoring is on in dev too (about $2 a month; not worth a policy exception).
- *Skipped inline with a reason:* KMS key-policy root statements (CKV_AWS_109/111/356, AWS's default), the
  permissions boundary (a boundary grants nothing alone), the apply role's region-pinned `ec2:*` and `dlm:*` (no
  resource-level permissions), flow-log retention under 1 year in sandboxes (CKV_AWS_338; it's an input), egress to
  0.0.0.0/0 (the host pulls packages and images), port 80 open (Caddy's ACME challenge and redirect).

**D21. The plan gate skips four checks the static gate covers** (`infra/policies/checkov-plan.yaml`): CKV_AWS_26,
158, 297, 337. In a plan the environment key's ARN is "known after apply", so checkov sees null and fails 15 resources
that are encrypted. I verified each against the static scan before skipping.

**D22. The guard had a false positive, and I narrowed it rather than allow-listing a file.** The first version matched
any `/salesops-v15/` and failed the dev plan on `/opt/salesops-v15/`, the host directory the deploy script needs. It
now matches the prefix only as a value (quoted, or in `parameter/`), and skips comments that cite the real servers.

**D23. Offline plan as the evidence path.** The evaluator has no cloud account, and I wasn't going to apply to anything
in order to produce screenshots. `offline-plan.sh` copies `infra/` to a temp directory, adds a provider override
(fake keys, no account lookup, `allowed_account_ids = null`) and a local backend, and plans the real root. The first
run hit `AWS account ID not allowed`. That was the account guard working, so the override clears it *only* in the
temporary copy. Limits: no refresh, a fake AMI ID, no IAM validation. A sandbox plan before any apply is still
required, and `bos-env.sh` does that.

## Friday tasks: single-click and ship

**D24. One entry point, `infra/scripts/bos-env.sh <env> up|down`**, and the same in CI (`infra-deploy.yml`). Plan →
gates (guard + checkov on the plan) → `plan_summary.py` review → approval → `terraform apply <planfile>`. Locally the
approval is typing `<env> <first 8 of the plan's SHA-256>`, so you approve *a specific plan*, not "yes". In CI it's
the GitHub environment's required reviewer, and the apply job checks the downloaded plan's SHA-256 against the one the
plan job published. Every approval is appended to `.plans/approvals.log`.

**D25. Teardown is a destroy *plan* through the same path,** never `terraform destroy -auto-approve`. Snapshots outlive
teardown on purpose (DLM doesn't delete them) and are documented as a cost to clean up by hand.

**D26. Pipeline credentials: OIDC only, plan read-only, apply per environment behind a GitHub environment, a
permissions boundary on everything the pipeline creates.** No long-lived keys. Honest limit: the apply role's EC2
permissions are pinned to the region rather than to tags, because tag conditions don't cover every EC2 create call and
would fail halfway through an apply. Written down in the module README.

**D27. Not changing BOS application code.** `env-from-ssm.py` writes `COMPOSE_FILE` itself, so the sandbox overlay
that keeps the Gmail reader off isn't picked up by the BOS deploy script. The three-line fix belongs to the BOS team.
It's proposed in `infra/compose/README.md`, not made.

**D28. A risk found by the agent, contained by IAM, fix proposed to BOS.** The staging agent noticed that
`env-from-ssm.py` falls back to production's SSM prefix and hostname for any key missing from `server.env`, and checks
"never prod's prefix" only for `BOS_ENV=dev`. A staging host (`BOS_ENV=prod`) without `server.env` would aim at
`/salesops-v15`. I verified it in the code. Our environments contain it: the host role reads only `/bos-<env>/*`, so
the deploy would fail with AccessDenied, and the sandbox account has no such parameters. The real fix (refuse prod's
prefix on any host whose hostname isn't prod's) is BOS application code, proposed in `evidence/week1/agent/review.md`.
Lesson: scoping the role per environment (D7, CKV_BOS_3) turned an application bug into a loud failure instead of a leak.

**D29. Staging requires an alarm email.** In review, the agent's staging root kept dev's `alarm_emails = []`, so status
alarms, auto-recover notices and budget warnings could notify nobody, with every gate passing. Staging now has no
default and validates at least one address. The skill pack's environment table says so too, because the gap was in the
pack and the dev template, not only in the agent's output.
