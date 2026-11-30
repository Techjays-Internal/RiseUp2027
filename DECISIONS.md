# Decision log

Choices and the reasons for them. "AI" means the coding agent; every decision here is mine to own.

**Carried over from Week 1.** Decisions D1–D29 (kept in [evidence/week1/docs/DECISIONS.md](evidence/week1/docs/DECISIONS.md)) still apply, unless a decision
below replaces one:
- Terraform 1.15 for write-only secrets
- one EC2 host with Docker Compose, no ECS or RDS
- us-east-1 because `env-from-ssm.py` hard-codes it
- S3 state with lock files
- secrets never as Terraform inputs
- modules split by lifecycle
- offline plans as evidence
- approving a plan by its hash
- staging requires an alarm email

The new decisions below were all made on **3 Dec 2026**.

## Project shape

**D30. A separate project that copies and adapts the Week 1 modules, instead of referencing them.** The brief asked
for an independent folder, with the Week 1 project left untouched. A git submodule, symlink or `../` module source
would tie the two together, so a Week 1 edit would silently change this project's plans. Copying makes the
provenance a one-time fact, recorded here and in the header comments of the two modules that changed. Copied as they were:
`network`, `kms`, `secrets`, `backup`, `monitoring`, `scheduler`, `ops-access`, `state-backend` and `github-oidc`,
plus the BOS checkov checks, `plan_summary.py`, `offline-plan.sh` and `check.sh`. Changed: `host` became `compute`
(D32, D34).

**D31. A flat layout (`modules/`, `envs/`, `policies/`, `scripts/` at the root), no `infra/` folder.** In Week 1 the
infrastructure lived inside the BOS application repo, so it needed a folder of its own. Here the whole repository is
infrastructure.

**D32. The security group is its own module (`security`), split out of Week 1's `host`.** The network boundary is what
a reviewer reads most carefully. On its own it has its own tests (only 80/443, never 22, invalid CIDRs refused), its
own README, and no SSH input to misuse. The cost of the split: checkov's CKV2_AWS_5 ("security group attached to
something") can't see across a module boundary in a static scan of the module folder alone. I skipped it inline with
that reason. The plan-mode gate sees the whole environment, and there the group is attached.

**D33. checkov only; no conftest/OPA.** This is the user's decision, and my recommendation. One tool already covers
the static code and the plan JSON, ships the AWS checks we need, and takes custom rules as about 40 lines of Python.
Adding OPA would mean a second policy language (Rego), a second install, and a second thing to explain, for rules
checkov already enforces. If a future rule needs cross-resource logic that checkov's Python checks can't express,
revisit this.

## Infrastructure

**D34. Docker data lives on a separate encrypted gp3 volume (`storage`), mounted at `/var/lib/docker`.**
- **The problem it fixes.** Week 1's D10 accepted that Postgres lived on the root disk, so replacing the host meant
  replacing the database. Now the instance can be rebuilt and the volume re-attached.
- **How it's built.**
  - The storage module creates only the volume, which needs an AZ, not an instance. So the compute module can name
    the volume in its user data, and attach it, without a dependency cycle.
  - User data finds the volume by its EBS serial (`nvme-Amazon_Elastic_Block_Store_vol…`), never by device name,
    because Nitro renames devices. It waits up to 5 minutes for the attachment, formats only a blank volume, and
    mounts it before Docker is installed.
  - `stop_instance_before_detaching = true`, so teardown doesn't cut Postgres off mid-write.
- **Teardown.** Staging takes a final snapshot. Dev doesn't, because in a sandbox teardown means gone.
- **Root disk.** With the data volume carrying the data, the root disk dropped to 20 GB.

**D35. Every AWS operation starts with `scripts/preflight.sh`.** The checks:
- the profile is set and isn't `bos`
- `SANDBOX_ACCOUNT_ID` is 12 digits and not a BOS production account
- the live `sts get-caller-identity` account equals it
- the CLI region equals the environment's region

`TF_VAR_aws_account_id` is set *from the verified identity's account*, so Terraform's `allowed_account_ids` and the
check agree. The list of forbidden accounts lives in one place: `guard.py --check-value` answers for preflight, so
the script itself contains no production IDs. `deploy.sh`, `app.sh`, `bootstrap.sh` and `instance.sh` all call it, and
`deploy.sh` calls it again just before the apply, in case credentials changed while you read the plan.

**D36. IAM Identity Center (SSO) recommended, IAM user as a fallback.** SSO gives short-lived credentials and nothing
to rotate. In a personal account it needs AWS Organizations to be switched on, which is free, and the README says so
because it's the step people miss. An IAM user with MFA is documented as the simpler fallback. Neither option puts a
credential in the repository or `.env`.

**D37. BOS application delivery is an SSM document (`app-deploy`), not a Terraform provisioner or user data.** An
application deploy has to be re-runnable on its own. A failed deploy must not taint the host or fail an
infrastructure apply, and a plan should describe infrastructure, not a build. The document has two actions:
- **`preflight`** is read-only. It checks first boot, `server.env`, the overlay, Docker, the data volume and free disk.
  It also reads its own parameters (names only) and **tries to read the other environment's parameters, expecting
  AccessDenied**, which tests the per-environment IAM scoping on the live host.
- **`deploy`** hands off to BOS's own `salesops-v15-deploy.sh`. That script clones the four service repos with
  per-server GitHub deploy keys that only the BOS team can grant, and they aren't in the bootcamp zip. Without them,
  the action stops with exit code 3 and changes nothing, rather than half-deploying.

The script runs under `bash` explicitly, because SSM uses `/bin/sh` (dash on Ubuntu), and with `/snap/bin` on the
PATH, because the AWS CLI is a snap.

**D38. The cost estimate is computed from the plan JSON with a dated price table, not with Infracost.** Infracost
would be more complete, but it needs an API key and sends plan details to an external service, and our plans name
internal BOS resources. `cost_estimate.py` prices only what's in the plan: instances (scaled by office hours when the
plan has a scheduler), gp3 volumes, public IPv4, KMS keys and alarms. It lists the usage-based items (flow logs,
snapshots) with typical figures. The prices are dated (3 Dec 2026) and the output says it's an estimate, not a bill.

**D39. Deployment evidence is sanitised before it's written.** `sanitize.py` masks:
- account IDs (keeping the last 4 digits)
- public IPs and their sslip.io hostnames
- email addresses and access key IDs
- SSO session names

Private, documentation and fake values stay readable. Every file under `evidence/deployments/` goes through it.

**D40. The state bucket and its KMS key have `prevent_destroy`.** "Protect remote state and recovery resources from
accidental deletion." Removing them means deliberately editing `modules/state-backend/main.tf`. The bootstrap keeps
its own state locally, because it creates the bucket the others use, and it has its own two-step plan/approve
(`make bootstrap-plan`, `make bootstrap-apply`).

**D41. The region default moved out of bootstrap.** Week 1's bootstrap had `default = "us-east-1"` in a variable,
which a strict "no hard-coded regions" check would flag. The region now lives only in each root's `terraform.tfvars`.

**D42. Resource names stay `bos-<env>`, the same as Week 1.** The OIDC roles, the boundary and the deny conditions are
all scoped to that prefix, so renaming would mean re-deriving and re-testing every IAM condition. The consequence:
**don't apply this project and Week 1 in the same sandbox account at the same time.** They'd collide on role and
parameter names. This project supersedes Week 1 in the sandbox.

**D43. The budget is a variable, validated to 1–200 USD.** Raising a sandbox budget above $200 should be a written
decision, not a tfvars edit.

## Policy and agent

**D44. The guard also fails hard-coded credentials and account IDs.** It rejects access key IDs, secret keys,
`password = "…"` or `token = "…"` literals, and any 12-digit number in source files. The offline plan's
`000000000000` is allowed. The rule doesn't apply to plan JSON, which legitimately holds ARNs. First run, two false
positives:
- **Provider lock-file hashes**, which contain 12-digit runs. Lock files are now skipped by name.
- **`.claude/settings.json`**, which names `--profile bos` because it denies it. It's now allow-listed.

The negative test `tests/bad/hardcoded-credentials.tf.txt` uses AWS's documented example values, not real keys.

**D45. CKV_BOS_6: every EBS volume carries the `Snapshot` tag.** CKV_BOS_4 only looked at an instance's root disk.
With Postgres now on a separate volume (D34), a volume added without the tag would silently have no backups.

**D46. The agent's deny rules cover AWS changes, not just Terraform.** Added to the deny list:
- `make deploy-*`, `destroy-*`, `app-deploy-*`, `bootstrap-apply`, `stop-*` and `start-*`
- `deploy.sh … deploy/destroy/apply`, `app.sh … deploy`, `bootstrap.sh apply` and `instance.sh`
- AWS CLI `create-*`, `delete-*`, `put-*`, `terminate-*`, `run-instances` and `ssm send-command`
- `aws sso login`, `aws configure set`, and reading `~/.aws/credentials`

The agent may run read-only commands (`whoami`, `plan`, `output`, `app-preflight`) after preflight passes.

**D47. The approval prompt fails closed.** If `read` gets no input (no terminal, or end of input), the answer is empty
and nothing is applied. I removed an earlier `[ -t 0 ]` terminal check because it can be wrong in some Windows
terminals, and the `read` alone is already safe.

**D48. GitHub OIDC is built but off.** `bootstrap/` creates it only when `TF_VAR_github_repository` is set, and the
README says to do that only for a private repository. A public repo would publish internal BOS material. The
workflows are adapted to this layout and use `CI=true` preflight mode, where credentials come from OIDC environment
variables, not a profile; every other check still applies.

**D49. The project lives inside the bos-v1.5 repo folder, as a self-contained subfolder.** I moved it there at the
user's request. It stays independent: its own `.gitignore`, `.claude/` deny rules, guard (which scans only this
folder) and scripts that resolve paths from their own location. The Week 1 checks scan only `infra/`, so the two don't
see each other. `BOS_REPO_DIR` now defaults to `..`. Two things to know:
- GitHub runs workflows only from a repository's root `.github/`, so `.github/workflows/` here takes effect only when
  this folder is pushed as its own repository.
- Claude Code loads this folder's `.claude/settings.json` only when a session starts in this folder. Start sessions
  here.

**D50. Two bugs in my new code, caught by the checks before any AWS run.**
- **`count` on an unknown value.** The compute module attached the data volume with
  `count = var.data_volume_id == null ? 0 : 1`. The volume's ID is unknown until apply, so the offline plan of both
  environments failed with "Invalid count argument". The module test hadn't caught it, because it passed a literal
  volume ID. Fixed with an explicit `attach_data_volume` flag, plus a precondition that the ID is set. A new test
  checks that `attach_data_volume = true` without an ID is refused.
- **Test isolation.** The test asserting the data-volume mount in user data ran after an `apply` run in the same test
  file, so it saw that run's instance, whose `user_data` is `ignore_changes`. It now uses its own `state_key`.

Also, checkov CKV_AWS_189 (EBS volume encrypted with a CMK) failed on the **plan** for the new data volume, for the same
"known after apply" reason as the four existing plan-gate skips. I checked that it passes on the code
(`checkov -d modules/storage --check CKV_AWS_189,CKV_AWS_3`: 2 passed) before adding it to `checkov-plan.yaml`.

**D51. The guard skips `backend.hcl`.** The first real sandbox plan (3 Dec 2026, 55 resources to add) was stopped by the
guard. It flagged the account ID inside the state bucket's name in `envs/dev/backend.hcl`. That file is gitignored
local configuration and names *your* bucket by design. The rule exists to keep account IDs out of git, so it now
skips `backend.hcl` by name, as it does lock files. The plan itself is still scanned, so a hard-coded ID in code or
in a plan still fails. The gate did what it should: it stopped the run, and nothing was applied.

**D52. First live host preflight (3 Dec 2026): the host was ready, and my check had a bug.** Every host check passed:
first boot, `server.env`, overlay, Docker, the data volume at `/var/lib/docker`, and **AccessDenied on
`/bos-staging`**, which proves the per-environment IAM scoping on a live host. The parameter-count check failed
with `got 10 4`: the AWS CLI pages `get-parameters-by-path` 10 at a time and applied `length(Parameters)` per page.
The host could read all 14. Fixed by counting names across pages (`Parameters[].Name | wc -w`). Applying the fix is
an in-place update of the SSM document, through the same plan, gates and approval.

**D53. Three checks that only fire once the environment exists.** The first update plan (the D52 fix) failed checkov
on CKV_AWS_88 (instance has a public IP), CKV_AWS_260 (port 80 open) and CKV_AWS_382 (all egress). The create plan
couldn't see them: the public IP and the security group's rules were "known after apply". In a plan of an existing
environment, checkov reads the real values, and the rules show up inside `aws_security_group.host` as well as on their
own rule resources. All three are decisions already made:
- port 80 and egress were already skipped on the rule resources (Week 1 D20)
- the public IP is the no-NAT design (D2, README "Why no NAT")

I added the same skips, with the same reasons, to the resources checkov now names, and reviewed them with the user
before re-planning. Lesson: **the create plan is not the only plan the gate must pass.** The first update plan of a
real environment is a different test, and offline plans can't run it.

**D54. GNU Make on Windows, and a Makefile bug it exposed.** I installed `make` with
`winget install --id ezwinports.make --scope user`: GNU Make 4.4.1, no admin rights needed, added to the user PATH.
The first `make -n deploy-dev` printed "Nothing to be done". The Makefile used pattern rules (`deploy-%:`) and also
listed the expanded names as `.PHONY`, and GNU make skips implicit-rule search for phony targets. So
`make deploy-dev` would have silently done nothing, which the scripts-only testing never showed. The targets are now
generated as explicit rules per environment (`define` + `$(eval)`), and `make -n` confirms each one maps to the right
script.

## 4 Dec 2026

**D55. A fresh agent generated a third environment, `preview`, from the skill pack alone, and I accepted it.** Prompt,
verbatim report and my review are in `evidence/agent/`. It used module calls only, explained every difference from
staging, added no checkov skips, and kept staging's required alarm email. That rule came from my Week 1 correction
(D29) and reached this agent through the skill pack. It also found that DLM snapshots outlive teardown, which
shaped its cheaper backup settings. Two follow-ups came from the review, both gaps in my design rather than the agent's:
- **Environment lists are hard-coded in six scripts,** so "an environment is a folder of module calls" isn't true yet.
  The scripts should accept any `envs/<name>/` that has a `terraform.tfvars`.
- **The live isolation check tests a single other prefix.** `app-deploy.other_env_prefix` should become a list, so each
  host proves it can read none of the other environments.

**D56. Environments are discovered, not listed (both D55 follow-ups fixed).**
- `scripts/envs.sh` defines an environment as any `envs/<name>/` with a `terraform.tfvars`. Every script calls
  `require_env`, which also refuses names that aren't `^[a-z][a-z0-9-]{1,20}$`, so `../bootstrap` can't be passed as an
  environment. The Makefile builds its targets from the same folders (`make envs`).
- `app-deploy.other_env_prefixes` replaces the single `other_env_prefix`. Each root computes it with `fileset` over
  `envs/`, so the live preflight proves a host can read **none** of the other environments, and a new environment is
  added to everyone's check without editing them. Offline plans: dev checks preview and staging, staging checks dev and
  preview, preview checks dev and staging; all gates clean.

Found while planning this: dev had already been torn down by the user on 3 Dec (55 destroyed), so the plan was a fresh
create, not an update. Checked: no leftovers.

**D57. One infrastructure project: Week 1's `infra/` consolidated into this one.** This project already contained
everything in `infra/` (copied and improved, D30), and it is the one tested live. Keeping both meant two module
libraries drifting apart and an evaluator not knowing which to read. Done at the user's request:
- `infra/`, `.claude/skills/bos-infra/`, the Week 1 workflows (`infra-ci.yml`, `infra-deploy.yml`) and the root
  `Makefile`, `AGENTS.md`, `DECISIONS.md`, `WRITEUP.md` and `LEARNINGS.md` were **moved** (not deleted) to
  `../../_archive/week1-infra-20261204/`, outside the repository.
- BOS's own `README.md`, `.env.example` and `.gitignore` were restored from the original zip. `CLAUDE.md` was restored
  too, plus one line pointing here.
- Kept in the repo as history: `evidence/week1/`, now including Week 1's decision log, write-up and learning log
  under `docs/`.
- Kept: the repo root's `.claude/settings.json` deny rules, which still block apply and destroy for any session
  started at the BOS root.

**D58. BOS is deployed by building on the host from release bundles, not from git or a registry.** The four BOS
source snapshots (VERSIONS.txt: the v1.5 production release of 9 Nov 2026) arrived as folders, not repositories, and
there's no image registry. BOS's own deploy script `git clone`s over SSH with deploy keys, so it can't be used as it is.
The flow (`make app-deploy-<env>`):
1. `scripts/release.py` packages the snapshots into reproducible tarballs plus `SHA256SUMS` and a `manifest.json`.
   The release id is content-addressed (`r-<date>-<hash>`). It runs locally and calls no AWS.
2. You type `<env> deploy <last 8 of the id>` to approve.
3. The bundle is uploaded to the environment's new **artifacts** bucket: private, KMS, versioned, TLS only,
   `force_destroy` so teardown takes it, releases expire after 30 days.
4. The SSM document's `deploy` action runs on the host:
   - checks the sums, then unpacks to `/opt/salesops-v15/<repo>`, the layout BOS's deploy and `env-from-ssm.py` expect
   - runs BOS's own steps as `bos`: `reps.py merge`, `env-from-ssm.py`, `docker compose up --build --wait`, `seed.sh`,
     `preflight.sh`
   - finally checks Mission Control over HTTPS with a trusted certificate

Why build on the host and not push to ECR: it's native arm64 (production builds on its host the same way), and it
needs no Docker Desktop and no slow cross-build from Windows. The host role can only **read** `releases/*` and
decrypt through S3. ECR can come later, if images should be built once and promoted.

**D59. The sandbox overlay is enforced at deploy time, closing the COMPOSE_FILE gap (D27) without changing BOS
code.** `env-from-ssm.py` writes `COMPOSE_FILE=docker-compose.yml:docker-compose.server.yml`, and the server overlay
turns the Gmail reader on. The deploy rewrites that line to add `../local/docker-compose.sandbox.yml`, for this and every
later compose command on the host. It then **stops the deploy** if `salesops-reader` or `salesops-worker` is running
anyway. Dev also serves only the demo rep: BOS's `reps.py merge` does that by itself for `BOS_ENV=dev`. The model is
`fake`, Google sign-in stays `unset`, and the send allowlist is empty.

**D60. The bos-v1.5 bundle is an allowlist of the original repo's top-level entries.** The first packaging run made a
284 MB bos-v1.5 bundle: a 303 MB folder named `bos-v1.5`, found inside the BOS repo folder, had been included, and it
holds a copy of **Irona**, not BOS. An identical copy sits at `Program Plan/bos-v1.5`, the folder the user's screenshot
showed. Excluding by name would miss the next surprise, so bos-v1.5 now ships only BOS's own top-level files and folders.
Checked against the original zip: the bundle is the original repo minus `.github` (CI and deploy workflows), with
nothing extra. The bundles also skip `.env` files, keys, caches and virtualenvs, and packaging refuses any file that
contains an AWS access key pattern.

**D61. Scope of the application deploy: dev only, and Irona is out.**
- **Staging and preview run `BOS_ENV=prod`.** There `reps.py merge` serves every active rep in `reps.yaml`, including
  a real early user, so `env-from-ssm.py` stops for lack of their Memory token. That's a safe failure (it never serves
  a real person in the sandbox), but it means those environments need a sandbox-only reps file before the app can run
  there. That's not done yet.
- **Irona has no Docker images and no Compose file.** It's a Vercel, Supabase, Trigger.dev, Pipedream and Anthropic
  app whose purpose is reading real inboxes. Running it would need a Supabase project and production-style model keys,
  which conflicts with BOOTCAMP.md (synthetic data, no real mail, no production model credentials). It also needs its
  owner's agreement. The Week 1 brief counts Irona only if it was started earlier; two BOS environments meet the
  requirement. Raised with the lead.

**D62. The dev data volume grew from 20 to 30 GB** for four images built on the host plus build cache. Cost: +$0.80 a
month.

**D63. Images go through a registry: one private ECR repository per BOS image, per environment.** Decided 4 Dec 2026
after the architecture review (Option A: EC2 + Docker Compose + ECR, over ECS on EC2 or Fargate). Why:
- A release id now means fixed bytes: tags are immutable, scanned on push, encrypted with the environment's key.
- Rollback is "deploy the previous release id": a pull, no rebuild. The newest 5 images per repository are kept.
- The 4 GB host runs BOS instead of compiling it.
- BOS's compose files, scripts and steps stay unchanged: the host tags each pulled image with the name BOS's compose
  file runs (`bos-v15-<image>:v1.5`) and starts with `--no-build`. ECS would have meant rewriting all of that, plus an
  ALB and RDS, for about 2.5x the cost (Fargate). TechJays' own Memory service made the same move: from ECS Fargate to
  EC2 + ECR + SSM.

The host refuses images built with different build values from its own (`COMPOSE_PROJECT_NAME`,
`VITE_ANALYTICS_ENABLED`). Without a registry (`registry = null`) the module still builds on the host, as in D58.
Repositories have `force_delete`, so teardown stays one approved step. Cost: under $1/month of storage.

**D64. Images are built on demand by CodeBuild, not by a CI/CD pipeline.** No pipeline was in scope. So:
- The CodeBuild project has no source repository, webhook, trigger or schedule.
- Only `scripts/app.sh` starts it, after the person approved the release, and only for images ECR doesn't have yet.
- It runs on arm64, the host's architecture.
- It runs BOS's own `docker compose build` on the verified bundle, with the build-time values env-from-ssm.py writes
  on a sandbox host.
- Its role reads `releases/*`, pushes to the environment's repositories and writes its own logs. It has no SSM access,
  because no secret is needed to build.
- Privileged mode is how CodeBuild runs a Docker daemon (checkov skip CKV_AWS_316).
- Docker Hub may rate-limit anonymous base-image pulls from shared build IPs, so the build retries once.

Rejected: building on the laptop, which would be slow arm64 emulation on Windows and depend on each person's Docker;
building on the host, which is the memory pressure this replaces. Cost: about $0.0034 per build-minute, under $0.10 a
release.

**D65. Staging runs BOS in `BOS_ENV=dev` mode.** This supersedes D61 for staging. BOS's prod mode:
- serves every active rep in `reps.yaml`, including a real early user;
- turns on HubSpot, research and lead-image features that need production credentials.

None of that belongs in a sandbox (BOOTCAMP.md). Staging's job here is production-shaped *hosting*:
- t4g.medium, always on, auto-recover
- 4-hourly snapshots, a final snapshot on teardown
- required alarm emails
- its own network, key, SSM prefix and hostname

Dev mode serves only the demo rep with synthetic data, and env-from-ssm.py refuses dev mode with prod's prefix or
hostname. Preview keeps `prod` and stays blocked, as in D61.

**D66. Dev moves to t4g.medium (4 GB), and the whole environment comes up with one command.**
- **Host size.** BOS's docs ask for "at least 4 GB", and the v1 host froze on 2 GB. Swap drops to 2 GB, kept as a
  cushion. Cost: $35.58/month always on, $18.43 with office hours, about $1.19 a day. The budget alert moves from $25
  to $40.
- **`make up-<env>`** runs `deploy-<env>` then `app-deploy-<env>`. `make down-<env>` is `destroy-<env>`.
- **Two typed approvals.** One approves the infrastructure plan, the other approves the release of internal source.
  Each is checked against its own hash; merging them would mean approving a release before its plan exists.
- **Waiting for a new host.** The deploy waits for a freshly applied host: SSM Online first (app.sh), then the end of
  first boot (the SSM document).

**D67. The seed step gets the service addresses as plain values.** Found on the first live `make up-dev`
(4 Dec 2026). Everything up to the seed step went green:
- infrastructure applied;
- CodeBuild built and pushed the four images;
- the host pulled them;
- every service was healthy.

Then seed failed with `http://:8000`. The cause: `sudo -iu bos` runs its command through a login shell. sudo escapes
every character except letters, digits, `_`, `-` and `$`, so that shell expanded `$1` inside the address helper to
nothing before bash ever ran it.

Fix: the deploy script resolves the three container addresses itself, as root, and checks each one is an IP address.
It then hands the bos user only plain values. A module test keeps shell code out of that hand-off.


**D68. The release upload is skipped when the release is already in the bucket, and retried once on failure.** On
4 Dec 2026, AWS CLI 2.23.11 on Windows segfaulted during `aws s3 cp --recursive` on a re-run. The release was already
there from the first run. A release id is a hash of its content, so if the bucket holds the same files with the same
sizes it is the same release, and the host checks the SHA-256 sums before using it anyway. Otherwise the upload runs,
and runs once more if the CLI dies.

**D69. Scripts run from a file with stdin from /dev/null, never as `bash <<heredoc`.** Found on the second live
deploy (4 Dec 2026). The SSM document reported Success, but its output stopped right after seed: the service list,
BOS's preflight and the HTTPS check never ran.

The cause: with `bash <<heredoc` the script *is* bash's standard input. A command inside `seed.sh` read standard
input, swallowed the rest of the script, and bash reached the end and exited 0. BOS was in fact up: 8 healthy
services, and Mission Control answered HTTP 200 with a trusted certificate (checked by hand). But the deploy had
claimed checks it never ran.

Fix: the SSM document and the CodeBuild buildspec now write the script to a temporary file and run
`bash <file> </dev/null`, so nothing in it can read the script. A module test rejects `bash <<`.
