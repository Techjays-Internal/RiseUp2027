# Infrastructure-as-Code Scanner Evaluation

| | |
|---|---|
| **Date** | 2 December 2026 (revised 3 December 2026) |
| **Author** | Neville Boje Fernandez |
| **Tools evaluated** | Checkov 3.4.11 (built-in, and with infra-pilot custom checks) · Trivy 0.76.2 · KICS 2.2.1 · gitleaks 8.30.1 · Conftest 0.71.1 (infra-pilot policies) |
| **Reproduce** | `python3 -I run.py <path-to-terragoat>` (Conftest needs the local AWS emulator for planning) |

## 1. Objective

Select the security controls for infra-pilot's validation stage on measured accuracy, find out why each tool misses what it misses, and close every gap.

## 2. Method

| Target | Purpose |
|---|---|
| `insecure/` | 15 planted misconfigurations, one per labelled block (`bad01`–`bad15`), covering the services in scope. Measures **detection**. |
| `secure/` | Hardened twin with every planted issue fixed. Any finding here is **noise** (best-practice advice or false positive). |
| TerraGoat (`terraform/aws`) | Public, deliberately vulnerable project. Measures volume on a larger codebase. |

- A planted issue counts as detected when a finding lands on the labelled resource, or on a line inside its block for line-based secret scanners, and the rule matches the issue.
- Every miss was investigated in the tool's own rule list and source code.
- Each tool was also checked against the **resolved Terraform plan** (planned on the local emulator), not only the source.

## 3. Results

| Planted issue | Checkov | **Checkov + custom** | Trivy | KICS | gitleaks | Conftest | **infra-pilot stack** |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| bad01 S3 ACL grants public read | – | ✓ | ✓ | ✓ | – | ✓ | ✓ |
| bad02 S3 public access block disabled | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad03 SSH open to 0.0.0.0/0 | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad04 All ports open to 0.0.0.0/0 | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad05 IAM wildcard administrator policy | ✓ | ✓ | – | ✓ | – | – | ✓ |
| bad06 RDS publicly accessible | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad07 RDS storage unencrypted | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad08 RDS backups disabled | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad09 EC2 allows IMDSv1 | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad10 EC2 root volume unencrypted | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad11 ECR scan on push disabled | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| bad12 Hard-coded AWS credentials | – | ✓ | – | ✓ | ✓ | – | ✓ |
| bad13 Secret in Lambda environment | ✓ | ✓ | – | ✓ | ✓ | – | ✓ |
| bad14 Privileged ECS container | – | ✓ | – | – | – | ✓ | ✓ |
| bad15 ElastiCache without in-transit encryption | ✓ | ✓ | ✓ | ✓ | – | – | ✓ |
| **Detected (of 15)** | **12** | **15** | **11** | **14** | 2 | 2 | **15** |
| **Noise on hardened configuration** (lower is better) | 26 | **26** | 20 | 170 | 0 | 0 | 46 |
| Findings on TerraGoat (AWS) | 158 | 162 | 115 | 155 | 2 | n/a | — |

- **Checkov + custom** means Checkov with the `terraform` and `secrets` frameworks plus infra-pilot's custom checks (`policies/checkov`).
- **infra-pilot stack** means Checkov + custom, Trivy, gitleaks and Conftest: the controls in the validation gate.
- Gitleaks and Conftest are specialist controls (secrets and organisation policy), so their low detection counts are expected.

## 4. Root causes of misses

| Tool | Missed | Root cause | Type |
|---|---|---|---|
| Checkov | bad01 | CKV_AWS_375 (`aws_s3_bucket_acl`) only inspects explicit `access_control_policy` grants to AllUsers. A canned `acl = "public-read"` is never evaluated. | Rule gap |
| Checkov | bad12 | Hard-coded keys are detected by Checkov's **secrets** framework (CKV_SECRET_2). Our original run enabled only `--framework terraform`. | Configuration |
| Checkov | bad14 | CKV_AWS_334 ("ECS containers should run as non-privileged") reads the key `privilege`, but ECS uses `privileged`, so it never fires on source or plan. | Tool bug |
| Trivy | bad05 | The IAM wildcard check did not fire for `Action "*"`/`Resource "*"` in any of three syntaxes tested (`jsonencode`, heredoc JSON, `aws_iam_policy_document`). | Rule gap |
| Trivy | bad12, bad13 | `trivy config` runs misconfiguration rules only. Trivy's **secret** scanner (`trivy fs --scanners secret`) detects both. | Scope |
| Trivy | bad14 | No privileged-container rule for ECS task definitions. | Rule gap |
| KICS | bad12, bad13 | The original run passed `--disable-secrets false`, which KICS reads as *disable secrets*. With secrets enabled, KICS detects both. | Configuration (our error) |
| KICS | bad14 | No query detected a privileged container inside `jsonencode(...)` container definitions. | Rule gap |

**Plan JSON vs source:**
- The custom checks detect bad01 and bad14 in both source and resolved-plan scans, with no findings on the hardened twin.
- In plan JSON, hard-coded secrets (bad12) appear as redacted sensitive values, so in the pipeline **gitleaks on the generated source owns secret detection**.

## 5. What was added

| Addition | Covers |
|---|---|
| `policies/checkov/ecs_privileged_container.py` (**CKV_IP_1**) | Privileged ECS containers. Parses `container_definitions` from source or plan; replaces the inert CKV_AWS_334. |
| `policies/checkov/s3_public_canned_acl.py` (**CKV_IP_2**) | Public canned ACLs on `aws_s3_bucket_acl` / `aws_s3_bucket`. |
| Checkov `secrets` framework in the benchmark | Hard-coded credentials (CKV_SECRET_2). |
| Gate wiring | `checkov --external-checks-dir policies/checkov` on every plan. |
| Benchmark fixes | KICS secrets queries enabled; gitleaks, Conftest and combined-stack columns. |

Regression check: on the real microservices-demo plan (90 resources), the custom checks pass all 11 task definitions and add **no new findings** (23 Checkov failures, unchanged).

## 6. Decision

| Control | Tool | Covers |
|---|---|---|
| Security scanning (primary) | **Checkov + custom checks** | 15/15 planted issues on its own; deepest Terraform rule set |
| Security scanning (secondary) | **Trivy** | Independent second opinion; lowest noise; image scanning for the build stage |
| Secret scanning | **gitleaks** | Hard-coded credentials in generated code (plan JSON redacts sensitive values) |
| Organisation policy | **Conftest** | Team rules (KMS everywhere, library-only modules, no secrets in env, stateful deletes) |
| Not adopted | KICS | 14/15 with secrets enabled, but 170 findings on hardened code against Checkov's 26; adds no detection the stack lacks |

**Result: the infra-pilot control stack detects 15 of 15 planted issues, and Checkov with custom checks alone also detects 15 of 15.**

## 7. Limitations

- The ground-truth suite covers the AWS services in scope. GCP rules will be evaluated when GCP modules are built.
- Detection matching uses rule keywords; every miss and every new detection was confirmed by hand.
- Noise counts include legitimate best-practice advice (logging, versioning). Accepted items are managed in the risk register.
- CKV_IP_1 should be retired if a future Checkov release fixes CKV_AWS_334.
