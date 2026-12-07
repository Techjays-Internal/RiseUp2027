# Week 2 shared AWS resources (`llmops/infra`)

Terraform root for the resources shared by the Week 2 LLMOps work: a cost guardrail, the S3 bucket for
data, models and results, and the SageMaker training role. Built from the repository's module library
(`modules/aws/s3-bucket`, `modules/aws/kms-key`) where a module fits. Applied by hand with the
engineer's approval; destroyed at the end of Week 2.

## Resources and monthly cost (us-east-1)

| Resource | Purpose | Approx. cost / month |
|---|---|---|
| Budget `infra-pilot-week2` ($30, account-wide) | Alerts at 50%, 80%, 100% actual and 100% forecast | $0 (budgets without actions are free) |
| SNS topic `infra-pilot-week2-budget` | Receives the budget alerts; subscribe an email to it. TLS-only policy, KMS-encrypted | $0 (first 1,000 emails free) |
| KMS key `alias/infra-pilot-week2-budget` | Encrypts the topic; its policy lets AWS Budgets publish (the AWS-managed `alias/aws/sns` key cannot) | $1.00 |
| KMS key `alias/infra-pilot-week2` (module `kms-key`) | Encrypts the bucket (SSE-KMS, bucket key on) and the training log group; rotation on | $1.00 + requests (cents) |
| S3 bucket `infra-pilot-week2-<account>` (module `s3-bucket`) | `data/`, `models/`, `results/`: private, owner-enforced, TLS only, versioned; objects expire after 30 days, old versions after 3 | ~$0.023 per GB (a few GB: < $0.25) |
| Log group `/aws/sagemaker/TrainingJobs` | Training job logs, 1-day retention, KMS-encrypted | $0.50 per GB ingested (cents per run) |
| IAM role `infra-pilot-week2-sagemaker-training` | Least-privilege SageMaker execution role: this bucket and key, the DLC image, its log group | $0 |

Total: about **$2-3 per month** while it exists, almost all of it the two KMS keys.

Why the topic is not `modules/aws/sns-topic`: the module owns the topic policy and allows only its
TLS-deny statement, while AWS Budgets needs an Allow for `budgets.amazonaws.com` in that same policy.
The topic stays a plain resource with the module's TLS-deny statement copied in.

## Usage

Region and credentials come from the environment (no region default in the code):

```bash
export AWS_PROFILE=infra-pilot AWS_REGION=us-east-1   # the live resources are in us-east-1
terraform init
terraform plan -out=tfplan        # review: never a destroy or replace
terraform apply tfplan            # engineer approves
aws sns subscribe --topic-arn "$(terraform output -raw budget_topic_arn)" \
  --protocol email --notification-endpoint <your email>
```

End of Week 2 teardown (the bucket keeps `force_destroy = false` the rest of the time):

```bash
terraform apply -var force_destroy=true    # records the flag in state, no resource change
terraform destroy -var force_destroy=true
```

Checks run on this root: `terraform fmt -check`, `terraform validate`, `tflint` with
`policies/tflint/aws.hcl`, and `checkov -d llmops/infra` with the risk-register skips.

## State

State is **local** (`terraform.tfstate`, git-ignored) on purpose: this is a bootstrap root with a single
operator, its resources are short-lived (Week 2 only), and the state is backed up before every
change. It does not depend on the agent's state bucket, so it can be applied before or after it.

To move it to the shared S3 state bucket (native locking, same pattern as `deployments/*/terraform`):
uncomment `backend "s3" {}` in `versions.tf`, then run

```bash
terraform init -migrate-state -backend-config=backend.hcl \
  -backend-config=bucket=infra-pilot-state-<account-id>-<region code>
```

Terraform copies the local state to S3 and asks for confirmation; keep the local file as a backup.

## History

- 2026-12-08: moved the bucket into `modules/aws/s3-bucket` (`moved` blocks, no replacement), switched
  the bucket and log group to a customer-managed KMS key, encrypted the budget topic with a key AWS
  Budgets can use, added a TLS-only statement to the topic policy, turned `force_destroy` off and
  removed the hard-coded region.
