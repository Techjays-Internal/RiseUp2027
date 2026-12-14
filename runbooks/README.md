# Runbook catalogue

`infra-pilot triage <app>` remediates a running deployment **only** through the runbooks in this
folder, and only after approval. The AI proposes one runbook and its parameters; it never chooses
what is executed. Decision record: `../Vault/decisions/ADR-0020-runbook-remediation.md`.

```
infra-pilot runbooks              # list the catalogue
infra-pilot triage <app>          # checks → evidence → AI proposal → policy → approval → run → re-verify
infra-pilot triage <app> --alarm <name>     # the same, started from a CloudWatch alarm (as `watch` does)
infra-pilot fault <app> --scenario <name>   # DEMO TOOL: break a dev deployment in a known way
```

## Catalogue

| ID | Runtime | Risk | Parameters | What it does |
|---|---|---|---|---|
| `ecs-restart-service` | serverless-container (ECS) | safe | service | `update-service --force-new-deployment`, wait stable |
| `ecs-scale-service` | serverless-container (ECS) | approval | service, count 1–4 | set desired count (no change if already there), wait stable |
| `ecs-rollback-task-definition` | serverless-container (ECS) | approval | service | move the service to the newest ACTIVE revision older than the current one, wait stable |
| `ecs-raise-memory` | serverless-container (ECS) | approval | service, memory_mib 512–4096 | new task definition revision with more memory (> current, ≤ 2× current, ≤ 4096, valid Fargate size for the CPU; container hard limits keep their share), roll the service to it, wait stable |
| `k8s-rollout-restart` | kubernetes | safe | service | `kubectl rollout restart deployment/<svc>`, rollout status |
| `k8s-scale-deployment` | kubernetes | approval | service, replicas 1–4 | `kubectl scale` (no change if already there), rollout status |
| `k8s-rollback-deployment` | kubernetes | approval | service | `kubectl rollout undo` (needs revision ≥ 2), rollout status |
| `lambda-raise-timeout` | function (Lambda) | approval | service, timeout_seconds 3–300 | `update-function-configuration --timeout` (> current, ≤ 300), wait updated |
| `lambda-raise-memory` | function (Lambda) | approval | service, memory_mb 128–3008 | `update-function-configuration --memory-size` (> current, ≤ 2× current, ≤ 3008), wait updated |
| `llm-restart-model` | serverless-container (ECS), model server only | safe | service (model server name) | force a new deployment of the model server, wait stable (600 s: weights reload) |
| `llm-scale-gateway` | serverless-container (ECS), gateway only | approval | service (gateway name), count 1–4 | set the gateway's desired count (no change if already there), wait stable |
| `llm-switch-to-hosted` | serverless-container (ECS), gateway only | approval | service (gateway name), variable `LLM_PRIMARY_ROUTE`\|`LLM_FALLBACK_ROUTE` | new gateway task definition revision with only that variable set to `hosted`, roll the service to it, wait stable |
| `llm-switch-to-local` | serverless-container (ECS), gateway only | approval | service (gateway name), variable `LLM_PRIMARY_ROUTE`\|`LLM_FALLBACK_ROUTE` | the reverse: same variable set to `local` |

All runbooks are allowed in `dev`, `staging` and `prod`; ECS and Lambda runbooks are AWS-only,
Kubernetes runbooks work on EKS and GKE (through the root output `kubeconfig`).

### LLM stack (Week 2: model server + LiteLLM gateway on ECS Fargate)

The `llm-*` runbooks act only on services whose **name** marks them as part of the LLM stack (the
`pattern` of their service parameter; the same patterns are Go constants in `actions.go`):

| Role | Service names (whole name) |
|---|---|
| model server | `model`, `llm`, `llm-model`, `llm-server`, `model-server`, `ollama`, `llama-cpp`, `llamacpp`, `vllm` |
| gateway | `gateway`, `llm-gateway`, `litellm`, `ai-gateway` |

For any other app they are not eligible, so the AI is never offered them. Routing contract with the
gateway image: its LiteLLM configuration reads `LLM_PRIMARY_ROUTE` (where all requests go) and
`LLM_FALLBACK_ROUTE` (where failed requests go), each `local` (the model server) or `hosted` (the
hosted model). `ecs.set_env` can change only these two variables and only to these two values.

## File format

One file per runbook, named `<id>.yaml`. Unknown fields are errors (a typo cannot drop a limit).

```yaml
id: ecs-scale-service                 # kebab-case, equals the file name
title: Scale ECS service (desired count 1-4)
description: >-                        # when to use it (the AI and the approver read this)
  Sets the service's desired task count. ...
clouds: [aws]                         # aws | gcp
runtimes: [serverless-container]      # serverless-container | kubernetes | function
environments: [dev, staging, prod]    # every environment it may run in (explicit list)
risk: approval                        # safe | approval
params:
  - name: service                     # required in every runbook: the service it acts on
    type: service
    required: true
    description: The ECS service to scale.
  - name: count
    type: int                         # int (min and max required) | enum (allowed) | string (pattern)
                                      # a service param may have a pattern too: only matching service names
    required: true
    min: 1
    max: 4
    description: New desired task count.
steps:                                # built-in actions only, in order
  - action: ecs.set_desired_count
    with: {count: $count}             # "$param" or a literal
  - action: ecs.wait_stable
    with: {timeout_seconds: "300"}
```

Loading validates every file: id, clouds, runtimes, environments, risk; parameter types and
bounds (every `int` has `min` and `max`); each step's action exists, belongs to a listed runtime,
gets exactly its arguments with the right types; every parameter is used. One invalid file fails
the whole catalogue (`TestShippedCatalogueLoads` keeps the shipped files valid).

### Built-in actions (`internal/runbook/actions.go`)

Arguments are `int` or `enum`. An `enum` argument accepts only the action's own allowlist: a literal
must be in it, and a `$param` must be a required `enum` parameter whose allowed values are a subset
of it (a runbook can narrow the allowlist, never widen it).

There is no shell action. Each action is Go code that runs `aws` or `kubectl` through `execx`
with the pipeline's exec environment (endpoint/profile/region of the target).

| Action | Arguments | Notes |
|---|---|---|
| `ecs.force_new_deployment` | – | restarts by nature (not idempotent) |
| `ecs.set_desired_count` | count | unchanged when already at count |
| `ecs.rollback_task_definition` | – | refuses if the service moved since approval; unchanged when already on the target |
| `ecs.raise_memory` | memory_mib, max_factor, cap_mib | relative and absolute caps, Fargate size check |
| `ecs.set_env` | name (enum: `LLM_PRIMARY_ROUTE`, `LLM_FALLBACK_ROUTE`), value (enum: `local`, `hosted`) | new task definition revision with only that variable changed in the container that defines it (else the only container, else the one named like the service); refuses a variable held in `secrets`; refuses if the service moved since approval; unchanged when already set; the log records the change, not the task definition |
| `ecs.wait_stable` | timeout_seconds | wait; a timeout is a warning |
| `k8s.rollout_restart` | – | |
| `k8s.scale` | replicas | unchanged when already at replicas |
| `k8s.rollout_undo` | – | refuses if the revision changed since approval |
| `k8s.rollout_status` | timeout_seconds | wait; a timeout is a warning |
| `lambda.raise_timeout` | timeout_seconds, cap_seconds | unchanged when already ≥ |
| `lambda.raise_memory` | memory_mb, max_factor, cap_mb | unchanged when already ≥ |
| `lambda.wait_updated` | – | wait; a timeout is a warning |

ECS services are found by spec service name in the cluster of the root output `cluster_name`;
Lambda functions as `<app>-<service>`, else `<service>`; Kubernetes Deployments by service name.

## Policy

A proposal is executable only if:
1. the runbook id is in the catalogue (the AI's schema already limits `runbook_id` to the runbooks
   eligible for this app, plus `none`; the policy re-checks because a provider may not enforce schemas);
2. the runbook supports the app's cloud and lists the app's environment;
3. the `service` is a service of the app whose runtime the runbook supports (and, if the service
   parameter has a `pattern`, whose name matches it);
4. every required parameter is present, no unknown or duplicated parameter is given, and every
   value parses and is inside its limits.

Anything else is **rejected** with the reason, recorded in `proposal.json`, and nothing runs.

**Escalation.** When the AI answers `none` (no runbook fits) or gives a proposal with confidence
`low` (a missing or unknown confidence counts as low), the triage **escalates**: `result.json` has
`"action": "escalate"`, `handoff.md` summarises the alarm, checks, known facts, hypotheses,
the runbook that was *not* run and what to do instead, and nothing is changed or asked for
approval. See [docs/TRIAGE.md](../docs/TRIAGE.md).
Values are never clamped to the nearest allowed value. Preparing the steps then reads the live
state (read-only) and fails before approval if a step cannot apply (no previous revision, memory
not above the current value, more than 2×, invalid Fargate size, no kubeconfig …).

## Approval

The approval is bound to a fingerprint of the runbook, its values and the prepared step
descriptions (which name concrete revisions and counts); a mismatch refuses execution.

| Case | Approval |
|---|---|
| default | a human: terminal (type `yes`, method `terminal`) or `infra-pilot ui` (method `tui`); approver = git user name, else OS user |
| `INFRA_PILOT_DELEGATED_APPROVAL="<app>\|<expires_at RFC 3339>\|<reason>"` | delegated, exactly as for deploys: on every target, the local emulator included, only within an active `approval.delegations` grant covering the app, environment and action `runbook` (the variable alone approves nothing; `TestDelegatedEnvWithShippedConfigsApprovesNothing`); never prod; expiry mandatory (method `delegated`, with `delegation.{delegator, reason, scope, expires_at}`) |
| `risk: safe` **and** environment `dev` **and** `runbooks.auto_approve_safe_in_dev: true` **and** an active grant with action `auto-runbook` | automatic (method `auto-runbook`, recorded with the grant's delegator). The flag defaults to false and no shipped config has a grant |

No interactive terminal and no delegation means no approval. After approval the runbook's tier
(`templates/approval-policy.yaml`) is checked: `risk: approval` never accepts `auto-runbook`, and
after a hard stop (failed step or re-verify) only a typed human approval is accepted for 24h.

## Guardrails, rollback and dry run

Every runbook declares `rollback:` (`runbook: <id>` or `none: true`, always with a `reason`) and is
checked against `templates/guardrails.yaml` (action allowlist, argument bounds, environments, steps,
tier): `infra-pilot runbooks validate [file]`. Before approval, triage also applies the scope
(incident's app), the bounds of the values passed, and the rate limits (3 executions per app per
hour, 10 min cooldown, 1 per incident). `infra-pilot runbooks preview <id> --service S --param k=v`
prints the exact commands without running anything. Details: [docs/GUARDRAILS.md](../docs/GUARDRAILS.md),
skeleton: [templates/runbook.template.yaml](../templates/runbook.template.yaml).

## Records

Each triage writes `.infra-pilot/runs/<app>/triage-<timestamp>/`:

| File | Contents |
|---|---|
| `evidence.md` | the alarm that started the triage (condition, dimensions, quoted description and state reason), services, checks, last deploy, **changes in the window before the alarm** (CloudTrail write events, ECS deployments, task definitions, ECR pushes, run record git SHA, timed relative to the alarm), and per failing service: ECS state, deployments, events, task definition limits, running image digest, stopped-task reasons, logs, metrics (or Kubernetes / Lambda equivalents); then the AI proposal. Secrets redacted, account ids masked |
| `proposal.json` | the AI's root cause, evidence, known facts, hypotheses, evidence references, runbook, params, expected effect, confidence; the policy verdict; the prepared steps |
| `handoff.md` | only when escalated: the summary for the engineer who takes over |
| `approval.json` | approver, method, time, fingerprint, reference |
| `actions.log` | every command run (evidence reads and changes), exactly as run, with its result |
| `result.json` | alarms, before and after checks, step results, action (`runbook`, `escalate`, `none`), escalation, healed, outcome |

A `triage` memory event (root cause, runbook, approval method, outcome) is recorded too.

Runbooks change the running service, not Terraform: the next `infra-pilot deploy` restores the
Terraform-defined state (task definition, desired count, Lambda settings). A lasting fix
(for example more memory) belongs in `deploy.yaml`.

## Demo: deploy → fault → triage → approve → healed

`infra-pilot fault` is a **demo tool**. It refuses every environment except `dev` and asks for
approval like a deploy. Scenarios:

| Scenario | Fault | Expected runbook |
|---|---|---|
| `ecs-scale-zero` | desired count 0 | `ecs-scale-service` |
| `ecs-bad-memory` | new revision with 6 MiB container memory limit (tasks die OOM) | `ecs-rollback-task-definition` |
| `ecs-stop-tasks` | stop all running tasks (ECS replaces them by itself within a minute) | `ecs-restart-service` |
| `k8s-scale-zero` | Deployment scaled to 0 | `k8s-scale-deployment` |
| `model-down` | model server desired count 0 (the gateway loses its local model) | `ecs-scale-service` count=1 (`llm-switch-to-hosted` keeps the gateway answering meanwhile) |
| `model-oom` | new model server revision with 256 MiB container memory limit: the server starts, then is OOM-killed loading the weights (exit 137) | `ecs-rollback-task-definition` |
| `model-slow` | new model server revision with the smallest Fargate task CPU valid for its memory (container CPU scaled down too) and `LLAMA_ARG_THREADS=1` (llama.cpp `llama-server` reads it as `--threads`; the CPU cut alone slows Ollama or vLLM too) | `ecs-rollback-task-definition` (`llm-switch-to-hosted` as mitigation) |

The `model-*` scenarios refuse any service that is not a model server (name list above). When the app
also has a gateway on ECS, pass `--service <model>`.

```
infra-pilot deploy ../test-repos/<repo>                  # 1. deploy (dev); approve; healthy
infra-pilot runbooks                                     # 2. show the catalogue
infra-pilot fault <app> --scenario ecs-bad-memory        # 3. break it (type yes)
infra-pilot triage <app>                                 # 4. evidence → AI proposes ecs-rollback-task-definition
                                                         #    → type yes → runbook runs → re-verify: healed
infra-pilot fault <app> --scenario ecs-scale-zero        # 5. optional second round
infra-pilot triage <app>                                 #    → ecs-scale-service count=1 → healed
```

Add `--service <name>` to `fault` when the app has several services on the scenario's runtime.
In `infra-pilot ui`, select the deployment and press `t` to triage; the runbook is approved on the
approval screen (`a`, then type `yes`).
