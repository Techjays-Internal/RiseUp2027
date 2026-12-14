# Runbook and guardrail templates

Reusable asset of the incident-triage agent: an approved-runbook skeleton and two enforced policy
files. infra-pilot loads the two policy files from this folder at run time, so they are not examples:
editing them changes what the agent may do.

| File | What it is | Enforced by |
|---|---|---|
| [`runbook.template.yaml`](runbook.template.yaml) | Fully commented skeleton of a runbook (schema of `internal/runbook`). Valid as shipped. | `infra-pilot runbooks validate` |
| [`guardrails.yaml`](guardrails.yaml) | Action allowlist and argument bounds, blast radius, rate limit and cooldown, environments, risk tiers, mandatory rollback, hard stop, read-only tool allowlist, redaction samples | `internal/guardrails` (triage, `runbooks validate`, `runbooks preview`) |
| [`approval-policy.yaml`](approval-policy.yaml) | Approval tiers (safe / approval / forbidden), the typed-`yes` rule, delegation rules | `internal/approval` (every approval: deploy, destroy, runbook, fault) |

What each guardrail maps to, and where it is enforced and tested: [docs/GUARDRAILS.md](../docs/GUARDRAILS.md).

## Adopting the templates for a new service in 5 steps

1. **Deploy the service with alarms.** Deploy it with infra-pilot (`infra-pilot deploy <repo>`) so it
   gets a `deploy.yaml`, health checks and, on AWS, the `cloudwatch-alarms` module. Note its cloud,
   runtime (`serverless-container`, `kubernetes` or `function`), environments and service names.
   For a service deployed by other tooling, write the `deploy.yaml`, alarm tags and read-only IAM
   policy by hand instead: [docs/REUSE-TRIAGE.md](../docs/REUSE-TRIAGE.md).

2. **Pick or write the runbooks.** Run `infra-pilot runbooks` to list the catalogue; most services are
   covered by the 13 shipped runbooks (restart, scale, roll back, raise memory/timeout, LLM route
   switch). For a new one, copy the skeleton under its id and edit it:
   ```sh
   cp templates/runbook.template.yaml runbooks/<id>.yaml     # file name = id
   ```
   Keep `risk: safe` only for restarts of what already runs; anything that changes capacity,
   configuration or the revision is `risk: approval`. Declare the `rollback`. Narrow the `service`
   parameter with a `pattern` when the runbook only fits some services.

3. **Tighten the guardrails.** In `guardrails.yaml`, lower the bounds to the service's capacity (for
   example `count: {min: 1, max: 2}`), drop actions the service must never get, and set the rate
   limits and cooldown for how often a person can review. The built-in defaults (equal to the
   shipped file) are the ceiling: the file is refused, with the field, your value and the built-in
   limit in the error, if it widens any of them: a wider int bound, an enum value, action,
   environment or read-only tool not in the defaults, a lower `min_risk`, a removed
   `forbidden_actions` entry or redaction sample, more steps per runbook, more executions per
   incident or per hour (0 per hour, meaning no limit, is refused too), a shorter cooldown or
   human-only window, a more permissive risk tier, or `require_rollback` / hard stop turned off.
   `runbooks validate`, `runbooks preview` and `triage` all load the file through this check.

4. **Validate and dry-run.** Both run offline and change nothing:
   ```sh
   infra-pilot runbooks validate                     # whole catalogue vs schema + guardrails
   infra-pilot runbooks validate runbooks/<id>.yaml  # one file
   infra-pilot runbooks preview <id> --service <name> --param count=2 [--app <app>]
   ```
   Add the validate command to CI next to `go test ./...`.

5. **Decide who approves.** Leave `approval-policy.yaml` as shipped: a human types `yes` for every
   runbook. Only for a planned unattended test, add ONE grant to `approval.delegations` in
   `infra-pilot.yaml` (apps, environments without prod, actions, delegator, reason, `granted_at`,
   `expires_at` at most 24h later), start the run with
   `INFRA_PILOT_DELEGATED_APPROVAL="<app>|<expires_at>|<reason>"`, and delete the grant afterwards.
   The approval records show `method: delegated` with the delegator and reason; they never count as a
   human approval.

## Rules that cannot be relaxed through these files

- A `prod` (or `production`, or `prod-*`) environment is never delegated or auto-approved.
- A `risk: approval` runbook is never approved automatically.
- Human approval is an exact typed `yes` in a real terminal (or the `infra-pilot ui` prompt).
- One service per execution, the incident's app only, at most one runbook per triage run.
- A failed step or failed re-verify is a hard stop and escalates to a human.
- An unknown field, a missing bound or an action outside the Go registry makes the file invalid, and
  triage refuses to start with an invalid file. A missing file means the built-in defaults, which equal
  the shipped files.
