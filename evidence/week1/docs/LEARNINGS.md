# Learning log: Week 1

What I studied, what I took into BOS, what I changed and why.

> These notes were drafted with the AI from its knowledge of these public repositories; the files weren't fetched
> during the session. Before presenting, open each linked file, check the claim, and tick the box. Anything that
> doesn't match gets corrected here, not quietly dropped.

## 1. terraform-aws-modules (module design)

Repos: [terraform-aws-ec2-instance](https://github.com/terraform-aws-modules/terraform-aws-ec2-instance),
[terraform-aws-vpc](https://github.com/terraform-aws-modules/terraform-aws-vpc),
[terraform-aws-iam](https://github.com/terraform-aws-modules/terraform-aws-iam) (its GitHub OIDC submodules).

What I wanted to learn: how a widely reused module shapes its inputs, outputs and defaults.

| Pattern there | Taken into BOS | Changed and why |
|---|---|---|
| `variables.tf` with `type` and `description` on every input; `outputs.tf` exposing IDs and ARNs the next module needs | Every module (`infra/modules/*/variables.tf`, `outputs.tf`) | We add `validation` blocks wherever BOS has a fixed format (`bos_env` must be `dev`/`prod`, SSM prefix shape, refuse the real prefixes) |
| ec2-instance: IMDSv2 as the default in `metadata_options`; encrypted root block device options | `host`: `http_tokens = "required"`, encrypted gp3 | Also `http_put_response_hop_limit = 1`, because BOS runs Docker containers that must not reach the host role (D11) |
| vpc: one module that toggles NAT, flow logs and the default security group | `network`: closed default SG, flow logs on by default | No NAT at all: BOS has nothing in a private subnet, and NAT costs ~$32 a month per AZ |
| `examples/` folders and README input tables | A README with a usage block and input table per module; the two environments are the full examples | No separate `examples/`: the environments *are* the examples, and they're planned in CI |
| iam: GitHub OIDC provider + role with `sub` conditions | `github-oidc`, `ops-access` | Trust pinned to a GitHub **environment** (`environment:bos-<env>`) rather than a branch, so required reviewers become the approval gate |
| Versioned releases, consumers pin `version = "~> x.y"` | Providers pinned (`>= 6.0, < 7.0` in modules, `~> 6.0` in roots) | Modules are referenced by relative path for now; tagging `modules/vX.Y` is the next step once a second team consumes them |

- [ ] Confirmed against the repos

## 2. bos-v1.5 itself: what today's hand-built hosting does

Files: `docs/DEV-SERVER.md`, `docs/AWS-ACCESS.md`, `deploy/aws/salesops-v15-deploy.sh`, `deploy/aws/env-from-ssm.py`,
`deploy/aws/iam/*.json`, `docker-compose.server.yml`.

What Terraform must keep, and where it went: see the table in
[.claude/skills/bos-infra/reference/bos-context.md](.claude/skills/bos-infra/reference/bos-context.md). Things I only
found by reading the code, not the docs:
- `env-from-ssm.py` hard-codes `REGION = "us-east-1"` and `COMPOSE_FILE`. The region became a constraint (D3); the
  `COMPOSE_FILE` issue became a proposed BOS change (D27).
- `server.env`'s `BOS_ENV` accepts only `dev` or `prod`; staging must say `prod` (D16).
- `env-from-ssm.py`'s `REQUIRED` tuple is the exact parameter list; `unset` is the existing placeholder convention,
  which I reused instead of inventing one (D5).
- `docker-compose.server.yml` resets the reader's profiles (`!reset []`), so a plain server deploy turns real Gmail
  reading on. That's the reason for the sandbox overlay.
- The IAM JSON has the account and instance IDs typed in. Our modules take them as inputs, and the guard (CKV_BOS_5)
  blocks those values.

- [x] Read in full (this is the repo we were given)

## 3. Langfuse (how a multi-service app is packaged)

Files: [langfuse/docker-compose.yml](https://github.com/langfuse/langfuse/blob/main/docker-compose.yml) and the
[langfuse-k8s Helm chart](https://github.com/langfuse/langfuse-k8s).

| Pattern there | What BOS already does | What I took |
|---|---|---|
| Web and worker are separate services from one image | SalesOps API / worker / reader are one image, three commands | Nothing to change; confirms the split. The worker and reader stay behind profiles in the sandbox |
| Every dependency has a `healthcheck`, and services wait on `condition: service_healthy` | Same (postgres, memory, brain, salesops-api, mission-control) | The host module doesn't duplicate health checks; the Compose file stays the source of truth |
| Secrets in Compose marked `# CHANGEME`; in Helm, read from Kubernetes secrets (`secretKeyRef`) | `.env` written from SSM by `env-from-ssm.py` | The `secrets` module creates **every** secret the app needs, generated and write-only, so nothing ships with a default that someone forgets to change |
| Migrations run by the app at startup | Memory: a one-off `memory-migrate` job with `restart: "no"`; SalesOps: `alembic upgrade head &&` before uvicorn | Kept as is. I noted that BOS's one-off job pattern is the safer of the two, because a failed migration stops the API from starting |

- [ ] Confirmed against the repos

## 4. checkov (policy as code)

Files: [checkov custom Python policies docs](https://www.checkov.io/3.Custom%20Policies/Python%20Custom%20Policies.html),
the AWS checks under `checkov/terraform/checks/resource/aws/` in the checkov repo.

- Took: start from all built-in checks, `--external-checks-dir` for our own, inline `#checkov:skip=ID:reason` so the
  reason sits next to the code, plan-JSON scanning (`--framework terraform_plan`) for what Terraform will actually do.
- Learned the hard way: in a plan, attributes that reference a resource created in the same plan are null, so CMK
  checks fail falsely. That's why the plan gate has a four-check skip list and the static gate covers those checks (D21).
- Changed: our checks accept both HCL's list-wrapped values and plan JSON's raw values (`infra/policies/checkov/_util.py`).

- [x] Verified by running it (outputs in `evidence/week1/`)

## What I'd study next week

vLLM's production stack and LiteLLM proxy for Week 2 serving. They have to run on this `host` module or a GPU sibling
of it, so I'll check early whether `host` needs an `instance_type`/AMI pair for GPU (it should be an input, not a fork).
