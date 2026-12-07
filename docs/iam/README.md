# Least-privilege IAM for the infra-pilot pipeline

This folder defines the AWS permissions a CI pipeline needs to run infra-pilot against a real
account. Engineers run it today with the `infra-pilot` CLI profile, which signs in through
`aws login` and has broad rights in the sandbox. The policies below replace those rights for an
unattended pipeline. Every account ID is the placeholder `<account-id>`. The state bucket is
`infra-pilot-state-<account-id>-use1`: infra-pilot derives this name at run time (see
"State bucket" below).

## Roles and policies

| Role (suggested name) | Assumed by | Attach | Purpose |
|---|---|---|---|
| `infra-pilot-pipeline-plan` | Pull-request and branch workflows ([pipeline-plan-trust-policy-github-oidc.json](pipeline-plan-trust-policy-github-oidc.json)) | [pipeline-plan-policy.json](pipeline-plan-policy.json) | `terraform plan` (refreshes state), the gates, the read-only checks |
| `infra-pilot-llmops` | The engineer or a scheduled job running `llmops/pipeline` (Week 2) | [llmops-role-policy.json](llmops-role-policy.json) | Fine-tuning data and results in the Week 2 bucket, SageMaker training jobs, benchmark calls to three named Bedrock models, price lookups, benchmark metrics |
| `infra-pilot-pipeline-apply` | Only the GitHub environment that holds the approval, e.g. `staging` ([pipeline-trust-policy-github-oidc.json](pipeline-trust-policy-github-oidc.json)) | plan + [pipeline-build-policy.json](pipeline-build-policy.json) + [pipeline-apply-policy.json](pipeline-apply-policy.json) + [pipeline-apply-data-edge-policy.json](pipeline-apply-data-edge-policy.json) | Image build and push, `terraform apply` and destroy of the exact approved plan, verification, the destroy hardening and the triage runbooks |

The apply permissions are split across two documents because one customer-managed policy may
hold at most 6,144 characters. `pipeline-apply-policy.json` covers network, compute, load
balancing, IAM, KMS, logs and state. `pipeline-apply-data-edge-policy.json` covers databases,
caches, secrets, serverless, queues, Kubernetes, CloudFront and application buckets.

Use a separate apply role per environment (`...-apply-dev`, `...-apply-staging`), each trusted
only by its own GitHub environment. The pipeline then cannot touch staging from a dev run.

## How the action list was derived

- **Terraform resources.** The list follows the resource types declared in
  `modules/aws/*/main.tf` and their companion files: VPC, subnets, route tables, NAT and internet
  gateways, Elastic IPs, flow logs, security groups and rules, VPC endpoints, ALB, target groups,
  listeners, ECS cluster, service and task definition, ECR repository and lifecycle policy, RDS
  instance and subnet group, ElastiCache replication and subnet groups, CloudWatch log groups,
  KMS key and alias, IAM roles, role policies, attachments and instance profiles, Secrets Manager,
  Lambda, API Gateway v2, SQS, SNS, DynamoDB, EKS cluster, node group, add-ons and access entries,
  Cloud Map namespaces and services (these create Route 53 private zones), CloudFront distribution,
  cache, headers and OAC policies, S3 buckets, and the `aws_ec2_managed_prefix_list` lookup.
- **AWS CLI calls the agent makes itself** (`grep -rn '"aws"\|awsCLI\|b.aws(\|e.aws(' internal/`):
  - Calls that change something:
    - state bootstrap: `s3api create-bucket/put-bucket-versioning/put-public-access-block/put-bucket-encryption/put-bucket-policy`
      (SSE-KMS with the AWS managed key and a TLS-only bucket policy; on an existing bucket only when
      `get-bucket-encryption`/`get-bucket-policy` show they are missing);
    - cost guard: `budgets create-budget`;
    - image build: `ecr create-repository/get-login-password`, plus the docker push;
    - destroy hardening: `elbv2 modify-load-balancer-attributes`, `rds modify-db-instance`,
      `ecr delete-repository`;
    - Service Connect refresh and triage runbooks: `ecs update-service/register-task-definition/stop-task`,
      `lambda update-function-configuration`.
  - Read-only calls: `sts get-caller-identity` (resolves the account ID at run time),
    `elbv2 describe-*`, `rds describe-db-instances`, `ecr describe-*`, `ecs describe/list-*`,
    `ecs wait`, `logs filter-log-events/tail`, `cloudwatch get-metric-statistics`,
    `lambda get-function-configuration`, `budgets describe-budget`.

## What each policy allows, and why

### pipeline-plan-policy.json (read-only, plus the state lock)
- **ReadDeployedResources:** `Describe*`, `Get*` and `List*` on the services above only. Terraform
  refreshes every managed resource during `plan`, and verification and triage read ECS, logs and
  metrics. There is no `s3:GetObject` on arbitrary buckets: only bucket-level `GetBucket*`
  configuration reads.
- **ReadAppSecretsForRefresh / DecryptAppSecretsViaSecretsManager:** refreshing
  `aws_secretsmanager_secret_version` reads the secret value. This is limited to secrets tagged
  `managed-by=infra-pilot`, and decryption only through Secrets Manager with the app's tagged key.
  *Trade-off:* the plan role can read the deployed apps' generated secrets. Terraform cannot refresh
  those resources without it.
- **StateBucketList / StateRead / StateLockOnly:** read state, and create or delete only the
  `*.tflock` lock objects (S3 native locking). The plan role can never overwrite state.
- **ReadBudget:** the cost guard check.

### pipeline-build-policy.json (image build and push)
- **RegistryLogin:** `ecr:GetAuthorizationToken`. This action has no resource-level permissions.
- **AppRepositories:** create, push and pull only in repositories named `<app>/<service>`
  (`repository/*/*`), which is the only naming scheme the build step uses.
- **RepositoryEncryptionGrant:** the KMS grant that ECR needs for `encryptionType=KMS`, allowed only
  through ECR (`kms:ViaService`).

### pipeline-apply-policy.json and pipeline-apply-data-edge-policy.json (write)
- **CreateOnlyTaggedResources:** create actions are allowed only when the request carries
  `managed-by=infra-pilot` (`aws:RequestTag`). The generated `providers.tf` sets this tag on every
  resource through `default_tags`, so the pipeline cannot create untagged or foreign resources.
  The `ec2:CreateTags`-style tagging actions follow the same rule.
- **ChangeOnlyInfraPilotResources:** modify and delete actions are allowed only on resources that
  already carry `managed-by=infra-pilot` (`aws:ResourceTag`). The pipeline cannot change or delete
  anything it did not create, such as other teams' VPCs, databases or load balancers. The destroy
  path turns off deletion protection on staging ALBs and RDS instances. It finds them by the
  `app` tag and is covered by this statement.
- **AttachOnlyKnownManagedPolicies:** `iam:AttachRolePolicy` only for the eight AWS-managed policies
  the modules attach (EKS, ECR read-only, EBS CSI, Lambda VPC, RDS monitoring, SSM), and only to
  tagged roles. `AdministratorAccess` cannot be attached.
- **PassRolesOnlyToWorkloadServices:** `iam:PassRole` only for tagged roles, and only to the
  services that run the workloads (ECS tasks, Lambda, EKS, EC2, VPC flow logs, RDS monitoring, EKS
  pods).
- **ServiceLinkedRoles:** only the service-linked roles of the services in use.
- **ActionsWithoutResourceTags:** a short list of actions that AWS does not let you scope by tag.
  These are ECS task definition deregistration, the Route 53 private hosted zone that Cloud Map
  creates for `<app>.local`, SNS unsubscribe and the budget.
- **CloudFrontPolicies / KmsAliases:** cache, response-headers and origin-access-control policies,
  and KMS aliases, cannot carry tags. They are limited to their resource types in this account.
- **AppBuckets:** bucket management for the `s3-bucket` module. S3 bucket APIs do not support
  resource-tag conditions, so this statement is scoped to buckets in general and the state bucket
  is protected by a Deny (below). *Recommended hardening:* give app buckets a fixed name prefix
  and narrow the resource to `arn:aws:s3:::<prefix>-*`.
- **StateReadWrite / BootstrapStateBucket:** read and write state objects. The bootstrap statement
  lets the pipeline create the bucket on first use: versioned, public access blocked, SSE-KMS
  (`aws/s3` managed key, bucket key on) and a bucket policy that denies any request without TLS
  (`aws:SecureTransport = false`). If you create the bucket out of band, apply the same settings
  and drop this statement.
- **CloudWatchAlarms / CloudWatchDashboards / CloudWatchList:** the `alarms` module and the Week 2
  dashboard: `PutMetricAlarm`, `DeleteAlarms`, `DescribeAlarms` and alarm tagging on alarm ARNs in this
  account and region, `PutDashboard`, `DeleteDashboards`, `GetDashboard` on dashboard ARNs, and the two
  list calls that AWS evaluates only on `"*"` (`ListDashboards`, `DescribeAlarms` without a name).
  The plan role reads the same resources (`DescribeAlarms`, `GetDashboard`, `ListDashboards`,
  `ListTagsForResource`) to refresh them.

### Explicit denies (in the plan and apply policies)
- **DenyStateBucketDestruction:** no role may delete the state bucket, delete its policy, or change its
  lifecycle or ownership controls. `PutBucketPolicy` is allowed only to the apply role's bootstrap (the
  TLS-only policy); the bucket's public access block stops any public policy.
- **DenyIdentityAndAccountChanges:** no IAM users, access keys, login profiles, policy versions or
  OIDC providers. No Organizations or account changes, and no stopping or altering CloudTrail.
- **DenyChangingPipelineRoles:** the pipeline cannot edit its own roles (`infra-pilot-pipeline-*`).

## Deliberately excluded
- No `*:*`, no `iam:*`, and no `iam:CreatePolicy`, `CreateUser` or access keys.
- No access to objects in buckets that infra-pilot does not manage, and no state writes from the
  plan role.
- No changes to resources that lack the `managed-by=infra-pilot` tag. This includes the default
  VPC, shared networking and other applications.
- No Route 53 public zones, ACM, WAF or Organizations: the modules do not use them. Add them
  when a domain exists. The staging accepted-risk entry records the production requirement.
- No console sign-in permissions. The roles are for automation only.

## Known limits and next steps
- **Inline role policies (`iam:PutRolePolicy`) on tagged roles cannot be limited by content.** A
  compromised pipeline could add broad inline permissions to a role it created. The strongest fix
  is a permissions boundary: add a `permissions_boundary` input to the modules that create roles,
  then require it with `"Condition": {"StringEquals": {"iam:PermissionsBoundary": "arn:aws:iam::<account-id>:policy/infra-pilot-workload-boundary"}}`
  on `iam:CreateRole` and `iam:PutRolePolicy`.
- **Verify before production.** Every document here passes IAM Access Analyzer policy validation
  with no errors (results and the reviewed warnings: [access-analyzer-validation.md](access-analyzer-validation.md)).
  Then run a staging deploy and destroy with the role and refine the policies from CloudTrail
  (`AccessDenied` events). Some AWS create APIs evaluate `aws:RequestTag` differently, for example
  CloudFront distributions created without tags.
- **Region.** The policies name `us-east-1`. Change it or use `*` for another region.

### llmops-role-policy.json (Week 2 LLMOps pipeline)
- **Week2BucketList / Week2BucketObjects:** list, read and write objects only in
  `infra-pilot-week2-<account-id>` (training data, code bundles, SageMaker output, results). No delete.
- **Week2KeyThroughS3Only:** the bucket's customer-managed key, only through S3
  (`kms:ViaService`) and only for this bucket (`kms:EncryptionContext:aws:s3:arn`).
- **StartBoundedTrainingJobs / WatchTrainingJobs:** create, tag, describe and stop training jobs named
  `ip-week2-*` (the launcher's naming scheme); creation only with `MaxRuntimeInSeconds <= 3600`.
- **PassOnlyTheTrainingRole:** `iam:PassRole` for exactly `infra-pilot-week2-sagemaker-training`, and
  only to SageMaker (`iam:PassedToService`). The pipeline cannot hand any other role to any service.
- **InvokeNamedModelsOnly:** `bedrock:InvokeModel` and `InvokeModelWithResponseStream` (the Converse
  API uses the same permissions) on the three foundation-model ARNs the benchmark compares. Policy
  IP-016 enforces the same rule on generated Terraform.
- **PriceListRead:** `pricing:GetProducts` (the Price List API has no resource-level permissions).
- **BenchmarkMetricsWrite / LatencyMetricsRead:** `PutMetricData` only into the `InfraPilot/LLMBench`
  and `InfraPilot/LLMCanary` namespaces, plus the metric and load balancer reads of the latency report.

## Trust policies (GitHub Actions OIDC)
- **Prerequisite:** an IAM OIDC identity provider for `token.actions.githubusercontent.com` with
  audience `sts.amazonaws.com`.
- **Apply role:** `pipeline-trust-policy-github-oidc.json` trusts only
  `repo:<github-org>/<deployments-repo>:environment:<environment>`. Protect that GitHub
  environment with required reviewers. Its approval then matches infra-pilot's fingerprint-bound
  PR approval (`approval.mode: pr`).
- **Plan role:** `pipeline-plan-trust-policy-github-oidc.json` trusts pull requests and branches
  of the same repository.

## State bucket
`deployments/<app>/terraform/backend.hcl` holds only the key, region, locking and encryption. No
bucket name or account ID is committed. infra-pilot passes `-backend-config=bucket=<name>` at
`terraform init`. The name comes from the first of these that is set:
1. `INFRA_PILOT_STATE_BUCKET`;
2. `targets.aws.state_bucket`;
3. `infra-pilot-state-<account-id>-<region code>`, with the account ID read at run time by
   `aws sts get-caller-identity`.

The derived name is the one earlier versions committed, so existing state is still found.
