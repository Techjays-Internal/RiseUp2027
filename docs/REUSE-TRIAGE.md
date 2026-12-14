# Use the triage agent on a service infra-pilot did not deploy

The incident-triage agent (`infra-pilot watch` and `infra-pilot triage`) normally works on a deployment
that infra-pilot created. It can also triage an existing AWS service, deployed by other tooling,
provided four things exist: a hand-written `deploy.yaml`, a small Terraform folder that names the ECS
cluster and endpoints, alarms that follow the naming and tagging convention below, and a read-only
AWS role. This guide covers ECS services (runtime `serverless-container`) and Lambda functions on AWS. The flow,
guardrails and approval gate are the same as for an infra-pilot deployment ([TRIAGE.md](TRIAGE.md),
[GUARDRAILS.md](GUARDRAILS.md)).

## 1. Describe the service: `deployments/<app>/deploy.yaml`

The triage reads the service names, runtimes and health paths from the deploy spec
(`internal/spec`). For an existing service only the fields that validation requires are needed.
Example for an ECS cluster named `orders` with two services, `api` and `worker`:

```yaml
apiVersion: infra-pilot/v1
app: orders                 # = the ECS cluster name, the alarm-name prefix and the folder name
environment: staging        # dev, staging or prod (templates/guardrails.yaml environments.allowed)
target:
  cloud: aws
  runtime: serverless-container
  region: us-east-1
services:
  - name: api               # = the ECS service name
    image: 111122223333.dkr.ecr.us-east-1.amazonaws.com/orders-api:1.4.2
    port: 8080
    health_path: /healthz
    cpu: 512                # a valid Fargate CPU/memory pair for serverless-container
    memory: 1024
    replicas: 2             # 1-10
  - name: worker
    image: 111122223333.dkr.ecr.us-east-1.amazonaws.com/orders-worker:1.4.2
    cpu: 256
    memory: 512
    replicas: 1
```

Rules from `(*Spec).Validate`: `apiVersion` is `infra-pilot/v1`; `app` and service names are lowercase
letters, digits and hyphens; each container service sets exactly one of `image` or `build`; replicas
are 1 to 10; a `public` service needs a `port`. For a Lambda service set `runtime: function` on the
service with a `function` block (`handler`, `runtime`, `trigger`, `package`); the triage finds the
function as `<app>-<service>` or, failing that, `<service>`. The image is not deployed from this file;
the running image is read from the live task definition.

This example was checked with the spec package's own loader and validator (`spec.Load`, then
`Validate`; strict field decoding), which accepted it.

## 2. Name the cluster and endpoints: `deployments/<app>/terraform/outputs.tf`

`watch` and `triage` read `terraform output -json` in `deployments/<app>/terraform/`
(`internal/pipeline/remediation.go` `(*P).Live`), so the folder must exist. For a service managed
elsewhere it needs only outputs, no resources:

```hcl
output "cluster_name" {
  value = "orders"                                # the ECS cluster; defaults to the app name if absent
}
output "endpoints" {
  value = { api = "https://orders.example.com" }  # per service, for the HTTP health and route checks
}
```

Run `terraform init` and `terraform apply` once in that folder. With no resources and no provider,
the apply only writes local state holding the two values; it creates and changes nothing in AWS.
Without the apply the outputs are empty: the cluster name falls back to the app name and the HTTP
checks have no endpoint, so only the ECS checks run.

## 3. Alarms: how the agent discovers them

`internal/alerts/cloudwatch.go` lists the alarms with `describe-alarms --alarm-name-prefix <app>-`
(metric and composite alarms) and keeps an alarm only when **both** hold:

- its name starts with `<app>-` (for example `orders-api-5xx`), and
- its `app` tag equals the app name (the prefix alone would also match `<app>-staging`'s alarms).

The service an alarm belongs to comes from its `service` tag, otherwise from the alarm's ECS
`ServiceName` dimension. Add these two tags to existing alarms (`aws cloudwatch tag-resource`) or
create the alarms with the `modules/aws/cloudwatch-alarms` module, which names and tags them this way.
`watch` starts a triage when an alarm enters ALARM; `infra-pilot triage <app> --alarm <name>`
triages one alarm directly.

The standard evidence also assumes infra-pilot's conventions for logs and metrics: ECS logs in the
log group `/ecs/<cluster>/<service>`, Lambda logs in `/aws/lambda/<function>`, and the `AWS/ECS`
metrics by `ClusterName` and `ServiceName`. A service that logs elsewhere still gets the other
evidence; the AI can read other log groups with the `aws_read` tool if the role allows it.

## 4. AWS permissions: [`docs/iam/triage-read-only.json`](iam/triage-read-only.json)

A read-only policy for the investigation profile (`targets.aws.profile`): the principal that runs
`watch` and `triage` reads, derived from the AWS CLI calls in the alarm reader, the health checks,
the evidence collector and the change timeline. Replace `<account-id>`, `<app>` and `<cluster>`. It
contains no write action, so this profile alone cannot run a runbook: an approved runbook needs the
write actions of its steps (for example `ecs:UpdateService` for `ecs-scale-service`). Details and
the reasons for each statement: [docs/iam/README.md](iam/README.md).

By default infra-pilot uses **one** AWS profile for everything, so that profile needs the read
policy plus the runbook write actions. To keep the write actions off the investigation profile, set
an optional second profile:

| Setting | Default | Effect |
|---|---|---|
| `targets.aws.profile` | empty (AWS CLI default chain) | Alarm reads, health checks, evidence, the AI's `aws_read` tool, preparing the runbook steps (before and again after approval) and the re-verification. Attach `triage-read-only.json` here. |
| `runbooks.execute_profile` | empty = use `targets.aws.profile` | Only the approved runbook's steps (`runbook.Execute`: each step's re-check of the state, the change, the wait) and an approved `infra-pilot fault`. Must be a valid profile name and differ from `targets.aws.profile`; ignored on the emulator. `actions.log` records which profile ran the steps. |

The execute profile is used only after the approval is verified and the steps are prepared again
and match; it is a second set of credentials on the same machine, not a separate approver.

Point infra-pilot at the real account with `--config infra-pilot.aws.yaml` (or a copy of it with
your region and AWS profile under `targets.aws`).

## 5. Model provider

Set in the `llm` section of the config file (`internal/llm/llm.go`):

| `llm.provider` | Credentials | Notes |
|---|---|---|
| `claude-code` (default) | the Claude Code CLI signed in to a subscription; no API key | `llm.model` empty = Opus, the model the eval matrix recommends ([EVALS.md](../EVALS.md) §4.9) |
| `anthropic` | an Anthropic API key in the variable named by `llm.api_key_env` (default `ANTHROPIC_API_KEY`) | same model names |
| `openai-compatible` | `llm.base_url`, `llm.model` and `llm.api_key_env`; for example the local SubAPI gateway at `http://127.0.0.1:8787/v1`, which runs the same CLIs on a subscription without an API key | the two non-Claude models measured (Bedrock Qwen3 32B, Nova Pro) did not pass the triage gate |

Keep the evaluated model for triage; a different model should first pass the triage suite
(`infra-pilot eval --suite triage`).

## 6. Check before the first alarm

```sh
infra-pilot runbooks validate                                   # catalogue vs guardrails, offline
infra-pilot --config infra-pilot.aws.yaml watch orders --once   # read-only: lists the alarms it sees
infra-pilot --config infra-pilot.aws.yaml triage orders         # health checks + evidence; asks before any change
```

## Limits

- Only the runbooks in `runbooks/` can be proposed, and only for the runtimes they declare (ECS,
  Kubernetes, Lambda, LLM stack). A fix outside the catalogue is escalated with `handoff.md`, never
  executed.
- `watch` covers AWS CloudWatch alarms only. Google Cloud services use `infra-pilot triage <app>`
  without an alarm.
- The change timeline names the last infra-pilot deploy; for a service deployed by other tooling
  that entry is absent, and recent changes come from CloudTrail, ECS deployments and ECR pushes only.
- Log and metric evidence assumes the log-group and metric conventions in section 3.
- This path has been checked offline (spec validation, the Terraform outputs-only folder); it has not
  yet been run live against a service deployed outside infra-pilot.
