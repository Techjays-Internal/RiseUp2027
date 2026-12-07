# Plan review: static-site (dev), 4 Dec 2026

## Summary

| | |
|---|---|
| App | `static-site`: a plain HTML page with images, no build step |
| Environment | dev, real AWS (`<account-id>`, us-east-1) |
| Runs | `20261204T101657Z` first deploy · `20261204T102958Z` self-healing fix · `20261204T103706Z` and `20261204T104018Z` destroy |
| Target | Asked for `aws / function`; the spec switched it to `serverless-container` (ECS Fargate ARM64 behind a public ALB) |
| Plan | 37 to create, 0 to change, 0 to delete |
| Gates | Passed: 0 blocking, 11 accepted from the risk register, 0 advisory (Checkov 6, Trivy 5, everything else clean; Infracost skipped, no key) |
| Cost estimate | About $67.48/month: NAT $32.85, ALB $22.27, Fargate $7.21, EIP $3.65, KMS $1.00, Cloud Map $0.50 |
| AI verdict | Low risk, "approve with caution" |
| Approval | Approved by me, through the delegated-approval setting I use for test runs. The fix round was a wiring-only change, which my config allows to go through automatically |

## Plan excerpt

From `.infra-pilot/runs/static-site/20261204T101657Z/plan.txt`, trimmed with `…`, account ID
redacted and tag blocks removed.

```hcl
  # module.alb.aws_lb.this will be created                                    (lines 33-76)
  + resource "aws_lb" "this" {
      …
      + drop_invalid_header_fields                                   = true
      + enable_deletion_protection                                   = true
      …
      + internal                                                     = false
      + load_balancer_type                                           = "application"
      + name                                                         = "static-site-web"
      …
    }

  # module.alb.aws_lb_listener.http will be created                           (lines 78-120)
  + resource "aws_lb_listener" "http" {
      …
      + port                                                                  = 80
      + protocol                                                              = "HTTP"
      …
    }

  # module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"] will be created   (lines 222-239)
  + resource "aws_vpc_security_group_ingress_rule" "listener" {
      + cidr_ipv4              = "0.0.0.0/0"
      + from_port              = 80
      + ip_protocol            = "tcp"
      + to_port                = 80
    }

  # module.network.aws_nat_gateway.this[0] will be created                    (lines 512-545)
  + resource "aws_nat_gateway" "this" {
      + connectivity_type                  = "public"
      …
    }

  # module.network.aws_security_group.services will be created                (lines 637-701)
  + resource "aws_security_group" "services" {
      + description            = "Workloads of static-site: ingress from inside the VPC only"
      + egress                 = [
          + { cidr_blocks = ["0.0.0.0/0"],    description = "HTTPS to the internet (registries, APIs)", from_port = 443, to_port = 443 … },
          + { cidr_blocks = ["10.40.0.0/16"], description = "All TCP to inside the VPC",                from_port = 0,   to_port = 65535 … },
        ]
      + ingress                = [
          + { cidr_blocks = ["10.40.0.0/16"], description = "All TCP from inside the VPC",              from_port = 0,   to_port = 65535 … },
        ]
    }

  # module.web.aws_cloudwatch_log_group.this will be created                  (lines 902-924)
      + kms_key_id                  = (known after apply)
      + name                        = "/ecs/static-site/web"
      + retention_in_days           = 365

  # module.web.aws_ecs_task_definition.this will be created                   (lines 976-1040)
  + resource "aws_ecs_task_definition" "this" {
      …
                  + image                  = "<account-id>.dkr.ecr.us-east-1.amazonaws.com/static-site/web:d4bfe79376d2"
                  + portMappings           = [{ containerPort = 80, name = "main", protocol = "tcp" }]
                  + privileged             = false
                  + secrets                = []
      …
      + cpu                      = "256"
      + memory                   = "512"
    }

  # module.web.aws_iam_role_policy.execution will be created                  (lines 1122-1129)
  + resource "aws_iam_role_policy" "execution" {
      + name        = "pull-log-secrets"
      + policy      = (known after apply)
      …
    }
```

## What the AI review said

From `review.md` in the same run. Its headline was **low risk, approve with caution**, and it was
upfront that "the whole spec is a guess, because the repository scan found no services or
sources." Its main points:

| Severity | Point (quoted, shortened) |
|---|---|
| medium | "It assumes static files at the repo root, a generated nginx Dockerfile, port 80, and an index.html for the '/' health check. If any of these is wrong, the ECS service will fail its health checks and keep restarting tasks." |
| low | "The spec asked for the 'function' runtime, but the plan deploys a Fargate container behind an ALB with a NAT gateway. For a static site, this costs much more than S3 + CloudFront." |
| low | "The plan creates no ECR repository, but the task definition needs an image built from the generated Dockerfile." |
| low | "The log groups are not CMK-encrypted (accepted findings) … If nothing needs the key or the namespace, consider dropping them." |

The first warning turned out to be right: the health checks did fail (see change 2 below).

## My review

| # | Area | What I found | My call |
|---|---|---|---|
| 1 | Exposure | One public ALB on plain HTTP port 80, open to the world. The tasks sit in private subnets and only accept traffic from inside the VPC. The register entries that let the HTTP listener through (CKV_AWS_2, CKV_AWS_260, CKV_AWS_91, AWS-0053) were written on 3 Dec for a different short-lived test, not for this app. | **Accept-with-risk** for this test only: no domain or certificate, a public page, torn down the same day. **Change** for the register: entries should name the app and have an expiry, so they don't quietly get reused. Production needs HTTPS. |
| 2 | IAM | The execution policy only shows as "known after apply", so I read the module (`modules/aws/ecs-service/main.tf`, lines 64-97). It gives `ecr:GetAuthorizationToken` on `*` (AWS requires that), logs only on its own log group, and ECR pull on every repository in the account. The task role has no permissions at all. | **Accept-with-risk** for dev. **Change** for later: limit ECR pull to this app's repository. |
| 3 | Encryption | Both log groups do get the customer-managed key (plan lines 333-356 and 902-924). The CKV_AWS_158 / AWS-0017 findings are the usual first-deploy false positive, because the key ARN isn't known at plan time. There's no datastore. The listener is unencrypted (item 1). | **Accept** |
| 4 | Secrets | No secrets in the plan, and gitleaks and the app-secrets check both came back clean. | **Accept** |
| 5 | Cost | About $67/month, and $55 of that is the NAT gateway and ALB. The target decision itself estimated about $1/month for S3 + CloudFront. | **Accept-with-risk** for a same-day demo. **Change** for anything that stays up (change 1 below). |
| 6 | Blast radius | Create-only, in a brand new VPC. Nothing existing is touched. The fix round only replaced the task definition and updated the service. | **Accept** |
| 7 | Destroy | The ALB has deletion protection, which infra-pilot turns off before destroying. The first destroy stopped halfway: the AWS provider stopped responding, and the retry failed with `Invalid index` on `var.images["web"]`, because a destroy run doesn't build images (lessons P46, P47). The second destroy cleared the remaining 17 resources. | **Accept**. Both bugs are fixed in code now. |
| 8 | Will it work | The spec was a guess, since the scanner found nothing to go on. The generated Dockerfile was the obvious risk, and it did fail. | **Change**, which self-healing handled (change 2 below). |

## AI changes I rejected or corrected

### 1. Fargate + ALB + NAT for a static page: fine for the demo, wrong for anything real

The AI's spec (`deploy.ai.yaml`, line 12) set `runtime: serverless-container`, and its own note
on line 27 said: "On AWS, a static site is usually cheaper as an S3 bucket behind a CloudFront
CDN." The target decision (`target-decision.json`) recommended S3 + CloudFront at about $1/month,
against about $58/month for containers. The plan's real estimate was $67.48/month, and the AI
review flagged the same thing.

I didn't edit the spec for this run (`deploy.yaml` is identical to `deploy.ai.yaml`). I kept the
container design for the 4 Dec demo on purpose, because it exercises the whole pipeline: build,
load balancer, verify and self-healing. For any environment that stays up, though, I'm rejecting
it. A static page needs no compute, and the NAT gateway and load balancer are about 80% of the
cost while adding a public HTTP listener for no benefit. It should be S3 + CloudFront.

### 2. The generated Dockerfile: nginx couldn't start on port 80

The AI wrote a Dockerfile on top of `nginxinc/nginx-unprivileged`. That image runs nginx as a
normal (non-root) user on port 8080, and the AI changed it to listen on port 80 instead. Linux
doesn't let a non-root program use a port below 1024, so nginx crashed on start:
`bind() to 0.0.0.0:80 failed (13: Permission denied)` (`diagnosis.md`). Verify showed 0/2
healthy and HTTP 503.

Self-healing kept port 80 and gave the nginx program a special permission to use low ports
(`setcap cap_net_bind_service`), still running as the non-root user (`build/web/Dockerfile`,
lines 13-18 and 29). Run `20261204T102958Z` swapped the image (`d4bfe79376d2` →
`b27c7cb88973`) and verify passed 2/2.

I accepted that fix for the run because it worked and kept the safe non-root user. For the next
deploy I'm switching to the simpler option: leave nginx on its default port 8080, set
`web.port: 8080` in `deploy.yaml`, and regenerate the Dockerfile without the port change or the
extra permission. The load balancer still listens on 80 for users and forwards to 8080. That way
there's nothing special to install or grant inside the image. The AI diagnosis actually
suggested this itself: "Alternative that may be simpler: use nginx-unprivileged's default port,
8080."

### 3. "Drop the KMS key": rejected

The AI review said the log groups weren't encrypted with the key and suggested dropping it. That's
wrong. Both log groups take `kms_key_id` from the key (plan lines 333-356 and 902-924, and
`main.tf` passes `module.kms.key_arn` on lines 31 and 77). The accepted findings it pointed to are
the known first-deploy false positive, not proof the key is unused. The key stays. So does the
Cloud Map namespace: it's part of the standard network module and costs $0.50/month.

### 4. The 5 Dec re-run: the AI blamed the wrong thing

I redeployed the same app on 5 Dec (run `20261205T043234Z`) and verify failed with
`CannotPullContainerError … static-site/web:b27c7cb88973 … not found`. The AI's diagnosis guessed
the Docker build had failed because files were missing from the build context.

That wasn't it. `run.json` shows the build was skipped ("repository unchanged; images reused from
run 20261204T102958Z"). The image itself was gone, because the 4 Dec teardown deletes the app's
ECR repositories, and infra-pilot only checked whether the code had changed before reusing it.
This was a gap in infra-pilot, not in the Dockerfile. It's fixed now: before reusing an image,
infra-pilot checks that it still exists in ECR and rebuilds it if not (lesson P48).

## Outcome

| | |
|---|---|
| Applied | 37/37 resources, then 3 changes in the fix round |
| Verify | First deploy failed (0/2, HTTP 503); after self-healing, 2/2 healthy |
| Destroyed | 4 Dec, in two passes (provider crash, then the `Invalid index` bug, both fixed since). The 5 Dec re-run was destroyed the same day |
| Follow-ups | Move static sites to S3 + CloudFront · use port 8080 instead of the setcap permission · scope ECR pull to the app's repository · tie register exceptions to one app with an expiry · ~~check images still exist before reusing them~~ (done, P48) |
