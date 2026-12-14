---
name: infra-deploy
description: Deploy an application repository with infra-pilot (scan, AI deploy spec, AI Terraform from the module library, image build, plan, security and policy gates, AI risk review), then hand approval and apply to the engineer. Use when asked to "deploy <repo>", "create infrastructure for <app>", "plan a deployment", "add a staging environment", "promote to staging", "deploy the LLM gateway / model stack", "redeploy llm-gateway-demo with a new model", "single-click deploy", or to change an existing deployment.
version: 2.1.0
---

# infra-deploy: prepare a deployment, the human owns the apply

infra-pilot lives at the repository root. The engineer runs the `infra-pilot` command (installed by
`make install`; `scripts/infra-pilot` rebuilds itself when the code changes). Never ask them to build by hand.

## When to use
- Deploy or update an application from its repository (dev or staging).
- Regenerate Terraform after the engineer edits `deployments/<app>/deploy.yaml`.
- Remove an environment (prepare only; the engineer approves).
- Deploy the Week 2 LLM serving stack (LiteLLM gateway + llama.cpp model, Bedrock through the task role)
  from `stacks/llm-gateway-demo`: `infra-pilot plan llm-gateway-demo --repo stacks/llm-gateway-demo`
  (add `--env staging` for staging). Training, publishing and benchmarking the model are in the `llmops`
  skill; alarms and incidents in the `infra-triage` skill.

## Steps
1. **Prepare up to approval** (Claude may run this; it changes nothing in the cloud):
   ```bash
   infra-pilot plan <repo-path|app> [--app <name>] [--env dev|staging] [--target auto|<cloud>:<runtime>]
   ```
   - It starts Docker and the local emulators if needed (Floci AWS :4566, floci-gcp :4588).
   - First run scans the repository and drafts `deployments/<app>/deploy.yaml` (staging:
     `deployments/<app>-staging/`). Show the engineer the spec `notes` and ask them to review it.
   - `--redraft` redrafts the spec, `--regenerate` rewrites the Terraform; `infra-pilot generate --app <app>`
     regenerates Terraform only, after a spec edit.
   - To see the cloud/runtime the AI would pick without planning: `infra-pilot choose <repo>`.
2. **Explain the review** with the `infra-review` skill: `infra-pilot show <app> --section summary`
   (or `--section all`, `--open` for the HTML report).
3. **Stop and hand over.** Ask the engineer to run, in their own terminal:
   ```bash
   infra-pilot apply <app> [--env staging]
   ```
   It shows the review, asks them to type `yes`, applies exactly the approved (fingerprinted) plan and runs
   health and route checks. `infra-pilot deploy <repo>` is the same flow in one command, for the engineer.
4. **After apply**: `infra-pilot status <app>`, `infra-pilot open <app>` (URL), `infra-pilot diagnose <app>`
   or `infra-pilot triage <app>` if unhealthy (read-only until a human approves a runbook).
5. **Staging**: `--env staging` derives the spec from the reviewed dev spec and raises it to the staging
   profile (`docs/ENVIRONMENTS.md`: ≥ 2 replicas in two zones, NAT per zone, HTTPS through CloudFront,
   autoscaling, no dev-only register exceptions), in its own folder (`deployments/<app>-staging/`) and
   state. Promote only after dev was healthy; the approval is the same.
6. **Remove**: the engineer runs `infra-pilot destroy <app> [--env staging]`, which is planned, reviewed and
   approved the same way.

## How the Terraform is built
The AI composes only library modules (see the `terraform-modules` skill and its `MODULES.md`). If you edit
Terraform by hand, follow that skill's rules; the guard rejects raw resources in `main.tf`, undeclared inputs
and unpinned sources.

## Guardrails
- Never run `terraform apply`, `terraform destroy`, `tofu apply` or destructive `aws`/`gcloud` commands. The
  project hook (`.claude/hooks/guard-apply.sh`) blocks them; approval needs a human at a terminal.
- Never set `INFRA_PILOT_DELEGATED_APPROVAL` or answer an approval prompt for the engineer.
- Never point Terraform at a real cloud account without the engineer's explicit approval (local-first).
- Never put secret values in `deploy.yaml` `env`; use `secret_env` references. Never read `.env`.
- LLM stack: check in the review that the ALB is restricted to the operator CIDR (not `0.0.0.0/0`), the
  gateway task role allows only `bedrock:InvokeModel`/`InvokeModelWithResponseStream` on the listed model
  ARNs, and the model service has no public route. Remind the engineer to destroy dev the same day.
- Never commit the internal repository's deployment folder (it is git-ignored; local testing only).
- If gates block and self-remediation does not fix them, fix the spec or the modules. Add an
  `accepted_risks` entry in `infra-pilot.yaml` only with the engineer's agreement and a written reason.

## Changelog
- 2026-12-08 v2.1.0: triggers and steps for the LLM serving stack (`stacks/llm-gateway-demo`) and staging;
  links to the `llmops` and `infra-triage` skills.
- 2026-12-05 v2.0.0: moved into the repository (source of truth); current commands (`deploy`, `show`,
  `--env staging`, `choose`, `diagnose`, `triage`), approval by typing `yes`, link to `terraform-modules`.
- 2026-12-02 v1.0.0: created in the vault.
