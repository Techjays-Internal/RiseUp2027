# Plan review: llm-gateway-demo (dev), 8 Dec 2026

The Week 2 serving stack: a fine-tuned open model behind an OpenAI-compatible gateway, with hosted
Amazon Bedrock models on the same gateway. This review covers **run 1** (the first deployment, 60
resources, run-1 benchmark in `EVALS.md` §4.8). The hardened **run 2** (71 resources), which produced the
reference benchmark, canary and rollback drill, is reviewed in
[llm-gateway-demo-hardened-2026-12-08.md](llm-gateway-demo-hardened-2026-12-08.md).

## Summary

| | |
|---|---|
| App | `llm-gateway-demo` (source `stacks/llm-gateway-demo`): `gateway` (LiteLLM 1.112.2, public entry, port 4000) and `model` (llama.cpp server with the fine-tuned Qwen2.5-1.5B Q4_K_M GGUF baked in, private, port 8080) |
| Environment | dev, real AWS (`<account-id>`, us-east-1) |
| Runs | `20261208T102304Z` first deploy (apply failed at the dashboard) · `20261208T103241Z` re-plan and apply of the fixed dashboard · `20261208T104731Z` destroy |
| Target | `aws / serverless-container`: ECS Fargate ARM64 behind an internet-facing ALB |
| Plan | +60 to create, 0 to change, 0 to delete (second run: +1, the dashboard) |
| Gates | Passed: 0 blocking, 15 accepted from the risk register, 0 advisory (Checkov 8, Trivy 7; TFLint, Conftest, gitleaks and the app-secrets check clean; Infracost skipped, no key) |
| Cost estimate | Built-in: about $132.76/month ($4.36/day): Fargate $72.09, NAT $32.85, ALB $22.27, EIP $3.65, KMS $1.00, Cloud Map $0.50, secret $0.40. Measured afterwards from the AWS Price List: $0.189/hour for the full stack |
| AI verdict | Medium risk, "approve with caution" (second run: low risk) |
| Approval | Approved through the delegated-approval setting I configured for the Week 2 live run, scoped to this app and "destroy after" ([`docs/approvals/`](../approvals/README.md): the committed `approval.json` records, method `delegated`) |

## Plan excerpt

From `.infra-pilot/runs/llm-gateway-demo/20261208T102304Z/plan.txt`, trimmed with `…`, account ID
redacted and tag blocks removed.

```hcl
  # module.alb.aws_lb_listener.http will be created                                   (line 533)
  + resource "aws_lb_listener" "http" {
      + port                                                                  = 80
      + protocol                                                              = "HTTP"
      …
    }

  # module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"] will be created   (line 677)
  + resource "aws_vpc_security_group_ingress_rule" "listener" {
      + cidr_ipv4              = "0.0.0.0/0"
      + description            = "Listener traffic"
      + from_port              = 80
      + ip_protocol            = "tcp"
      …
    }

  # module.gateway.aws_ecs_task_definition.this will be created                      (line 802)
      + cpu                      = "512"
      + memory                   = "1024"
          + cpu_architecture        = "ARM64"

  # module.gateway.aws_iam_role_policy.task[0] will be created                       (line 934)
  + resource "aws_iam_role_policy" "task" {
      + name        = "app-permissions"
      + policy      = jsonencode(
            {
              + Statement = [
                  + {
                      + Action   = [
                          + "bedrock:InvokeModel",
                          + "bedrock:InvokeModelWithResponseStream",
                        ]
                      + Effect   = "Allow"
                      + Resource = [
                          + "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-micro-v1:0",
                          + "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-pro-v1:0",
                          + "arn:aws:bedrock:us-east-1::foundation-model/qwen.qwen3-32b-v1:0",
                        ]
                    },
                ]
              + Version   = "2012-10-17"
            }
        )
    }

  # module.model.aws_ecs_task_definition.this will be created                        (line 1132)
                  + essential              = true
                  + logConfiguration       = { logDriver = "awslogs", … "/ecs/llm-gateway-demo/model" … }
      …
      + cpu                      = "2048"
      + memory                   = "4096"
          + cpu_architecture        = "ARM64"
```

The rest of the 60: VPC with 2 public and 2 private subnets, one NAT gateway, flow logs, KMS key,
the generated gateway key in Secrets Manager, ECS cluster, Cloud Map namespace (the gateway reaches the
model at `model.llm-gateway-demo.local:8080`), 11 CloudWatch alarms and 1 dashboard.

## What the AI review said

From `review.md` of the first run. Headline: **medium risk, approve with caution**.

| Severity | Point (quoted, shortened) |
|---|---|
| medium | "Clients send LITELLM_MASTER_KEY in plaintext over the internet, and that key can call paid Bedrock models (Nova Pro, Qwen3-32B) through the task role. Anyone who intercepts the key gets uncapped Bedrock spend." |
| medium | "The spec requires only bedrock:InvokeModel and bedrock:InvokeModelWithResponseStream on exactly three foundation-model ARNs … The plan summary does not show the policy contents, so this scoping cannot be checked here." |
| low | "The spec's service block sets the model to 2048 CPU / 4096 MB, but one note says it was sized at 1024 CPU / 4096 MB." |
| low | "The images must be built for arm64 to run on Fargate Graviton." |
| low | "Mounting litellm-config.yaml at /app/config/litellm-config.yaml replaces the whole /app/config directory." |
| low | "The health path '/' is a guess." |

The first point is the one that mattered most (change 2 below). The second it could not check from the
summary, so I checked it in `plan.txt` (excerpt above).

## My review

| # | Area | What I found | My call |
|---|---|---|---|
| 1 | Exposure | One internet-facing ALB, HTTP on port 80, **open to `0.0.0.0/0`** (plan line 677). The model service has no load balancer and no public IP; it only accepts traffic from inside the VPC. The register entries that let the open HTTP listener through (CKV_AWS_2, CKV_AWS_260, CKV_AWS_91, AWS-0053) were written on 3 Dec for a different dev test. | **Accept-with-risk** for this one run: under an hour, every call needs the 48-character gateway key, destroyed the same day. **Change** for every later run: restrict the ALB to the operator CIDR (change 2). |
| 2 | IAM | Five roles. The gateway task role has exactly `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on three foundation-model ARNs (plan line 934). The model task role has no policy. Execution roles: ECR pull, own log groups, the one secret. | **Accept**. This is the scoping I asked for (change 3). |
| 3 | Encryption | Log groups and the secret use the customer-managed key (the CKV_AWS_158 / AWS-0017 findings are the usual first-deploy false positive; the key ARN is unknown at plan time). No datastore. The listener is unencrypted (item 1). | **Accept** for dev; staging gets HTTPS through CloudFront from the environment profile. |
| 4 | Secrets | The gateway key is generated by Terraform into Secrets Manager and injected as a secret, never an environment value. gitleaks and the app-secrets check are clean. No Bedrock keys exist: the task role is the credential. | **Accept** |
| 5 | Cost | $4.36/day estimated; the NAT gateway and ALB are 41% of it. Bedrock is usage-based and capped by the $30 account budget with alerts. Measured: $0.189/hour for the stack, $0.019 per 1,000 requests at full load ($0.008 for the model task alone; hardened run). | **Accept** for a same-day run. Not a design to leave up idle (blueprint "When to use which"). |
| 6 | Blast radius | Create-only, in a new VPC. Nothing existing touched. The model image is immutable (GGUF baked in, sha256 checked), so a bad model version rolls back to the previous task definition. | **Accept** |
| 7 | Destroy | ALB deletion protection is on; infra-pilot turns it off before destroying. Log groups are in the plan; the two images live in ECR outside Terraform and are removed by infra-pilot's teardown. | **Accept**. Destroy run `20261208T104731Z` removed 60/60. |
| 8 | Will it work | Images built for arm64 (`cpu_architecture = "ARM64"` on both task definitions). The model is sized from a measurement, not the AI's guess (change 1). The config file mount replaces `/app/config`, which in this image holds only the config. Health path `/` returns 200 on LiteLLM. | **Accept**. The dashboard was the part that did not work (change 4). |

## AI changes I rejected or corrected

### 1. The model's size: "1024 CPU / 4096 MB as a guess", corrected to 2048 after measuring

The AI's spec (`deploy.ai.yaml`) sized the model service at `cpu: 1024` and said so in its note: "It is
sized at 1024 CPU / 4096 MB as a guess because the profile does not show the model size." The first
review of this app on 5 Dec repeated the warning ("On CPU-only Fargate it may start slowly or be
OOM-killed"). One vCPU was a guess for a 1.5B model whose speed is bound by CPU.

I measured before deciding: on the local Docker stack, with the model container limited to 2 CPUs, the
fine-tuned Q4 model served about 1.8 requests/s (`EVALS.md` §4.8, finding 7). I set `cpu: 2048`, memory
4096 in `deploy.yaml` (the only sizing change against `deploy.ai.yaml`) and added a note with the
reason. The live runs confirmed it: 3.27 requests/s per 2-vCPU task in the first run (0 errors in 920 requests)
and 2.81 requests/s at 97% CPU, 0.62 s p50 in AWS, on the hardened stack. At 1 vCPU the same load would have queued. The AI review of
the second run caught the leftover "1024 … as a guess" note contradicting the 2048 value; the note is
the AI's original text and stays in `deploy.ai.yaml` only.

### 2. The ALB open to `0.0.0.0/0`: rejected for anything beyond this run

The AI composed the ALB with `allowed_cidrs = ["0.0.0.0/0"]` (`terraform/main.tf`), as it does for any
dev app, and the gates passed it because the register already accepts an open HTTP ALB in dev. For a
web page that is a reasonable dev default. For this app it is not: as the AI review itself said, the
endpoint can spend money on Bedrock, and the key travels over plain HTTP.

I let it through for this one run, which was short (under an hour, deployed and destroyed the same
afternoon) and needed the key on every call. For every later run I required the ALB to accept only the
operator's CIDR, passed in at deploy time and never committed, plus the other gateway controls listed in
`docs/LLMOPS-BLUEPRINT.md` §7 (key, rate limits, model isolation, IAM scope). The register entries from
3 Dec should not be reused silently by a different app; I've noted the same problem in the static-site
review.

### 3. Hosted models: no API key, and exactly three model ARNs

The AI's draft spec planned the hosted route as an external provider with a key: "HOSTED_API_KEY,
HOSTED_API_BASE and HOSTED_MODEL configure an optional external hosted LLM provider … Add HOSTED_API_KEY
as a secret". I rejected that: Bedrock is in the same account, and the task role can be the credential, so
there is no key to store, rotate or leak.

I wrote the requirement into the spec as a note ("Grant only bedrock:InvokeModel and
bedrock:InvokeModelWithResponseStream on exactly these three model ARNs") so the generated Terraform
could not widen it to `bedrock:*` or to every model, and checked the rendered policy in `plan.txt` (line
934) because the AI review could not. The `ecs-service` module now refuses any statement with `*` or
`service:*` actions (`task_policy_statements` validation, covered by
`modules/aws/ecs-service/tests/task_policy.tftest.hcl`), so a later draft cannot loosen it either. Claude
on Bedrock is not in the list yet: the account has not submitted Anthropic's use-case form.

### 4. The dashboard module: `flatten()` broke the first apply

The first apply created 59 of 60 resources and failed on the last one:

```
Error:  CloudWatch Dashboard
  with module.dashboard.aws_cloudwatch_dashboard.this,
  on ../../../modules/aws/cloudwatch-dashboard/main.tf line 131 …
Cause: … PutDashboard … InvalidParameterInput: The dashboard body is invalid, there are 396
validation errors: [ { "dataPath": "/widgets/9/properties/metrics/0", "message": "Should be array" } …
```

The new `cloudwatch-dashboard` module (AI-assisted, written the same day) built the Bedrock and benchmark
widgets with `flatten()`. `flatten()` flattens every level, so each metric row (`["AWS/Bedrock",
"Invocations", "ModelId", …]`) became loose strings, and CloudWatch requires each entry to be an array.
`terraform validate`, `plan` and every gate passed, because the body is just a JSON string until AWS
parses it. This is a gap that only an apply could find.

I fixed it with `concat()`, which joins one level only (comment at `main.tf` line 78), and added a test
that decodes the body and checks every metrics entry is an array
(`modules/aws/cloudwatch-dashboard/tests/cloudwatch-dashboard.tftest.hcl`, "every metrics entry must be
an array, not a flattened string"). The re-plan was +1 (only the dashboard), applied cleanly, and the
deployment verified 4/4. Nothing else had to be recreated, because the failed apply left a clean state
for the other 59 resources.

## Outcome

| | |
|---|---|
| Applied | 59/60 on the first apply (dashboard failed), then +1 on run `20261208T103241Z` |
| Verify | 4/4 healthy: gateway 1/1 and HTTP 200 through the ALB, model 1/1, route check, model logs clean |
| Load test | Run 1: 920 requests, 0 errors (model 3.27 req/s, Nova Micro 13.7, Qwen3-32B 13.1). Hardened run 2: model 2.81 req/s at 97% CPU, 0 errors; hosted routes held to the gateway's rate limits (a few HTTP 429 at 16 parallel); Nova Pro capped by its 25 requests/minute quota |
| Destroyed | 8 Dec, by 4:22 PM IST, 60/60 in one pass (run `20261208T104731Z`) |
| Follow-ups | ~~fix the dashboard `flatten()`~~ (done, with a test) · ALB restricted to the operator CIDR for every later run · gateway rate limits and per-key budget · tie register exceptions to one app with an expiry · add Claude to the comparison once the use-case form is submitted |
