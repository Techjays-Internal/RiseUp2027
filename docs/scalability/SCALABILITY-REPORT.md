# infra-pilot scalability report

| | |
|---|---|
| Date | 5 December 2026 |
| Scope | Terraform module library (AWS compute and data modules) and the infra-pilot agent (Go CLI) |
| Result | Scalability score **51 / 100 before, 92 / 100 after** |
| Compatibility | No change for existing deployments: every new module input is optional, and its default keeps the earlier behaviour. dev deployments are unchanged. |
| Validation | `go vet ./...` and `go test ./...` pass, `scripts/ci-validate.sh` passes (47 roots valid), `scripts/ci-policy.sh` passes, and `make grade` passes. Evidence is in `docs/scalability/results/2026-12-05/`. |

## 1. Scope

Scalability is measured from two sides:

- **A. Deployed infrastructure (55 points).** How far the infrastructure produced by the modules can grow and absorb load. This covers ECS, RDS, ElastiCache, Lambda, EKS, ALB and CloudFront, and whether the staging profile enforces scaling.
- **B. The agent itself (45 points).** How well infra-pilot copes with many apps, large repositories and large plans: Terraform parallelism, concurrency, retries against model and AWS rate limits, timeouts, repository scan limits, state locking, isolation and disk growth.

Out of scope: real cloud load tests. No `terraform apply` or `destroy` was run. All module tests are offline `terraform test` plans that use mock providers.

## 2. Scoring method

Each criterion has a weight. Each criterion is scored 0, 0.25, 0.5, 0.75 or 1 against the evidence, and that fraction is multiplied by the weight. The weights were fixed before the current repository was scored.

### A. Deployed infrastructure (55)

| ID | Criterion | Weight |
|---|---|---|
| A1 | ECS service autoscaling (target tracking on CPU, memory and ALB request count, min and max) | 9 |
| A2 | ECS deployment safety (circuit breaker and rollback, health-check grace, deployment bounds) | 4 |
| A3 | Spread across availability zones, NAT gateway per zone | 4 |
| A4 | Staging profile enforces autoscaling (prompt, guard and gate) | 6 |
| A5 | Staging high-availability floor (replicas, Multi-AZ database) | 3 |
| A6 | RDS storage autoscaling (`max_allocated_storage`) | 5 |
| A7 | RDS read scaling and size controls (read replicas, instance class, storage type) | 3 |
| A8 | RDS Performance Insights and monitoring | 2 |
| A9 | ElastiCache sizing (replicas, failover, Multi-AZ, cluster mode) | 3 |
| A10 | Lambda concurrency controls (reserved, provisioned), dead-letter queue, asynchronous retry limits | 4 |
| A11 | EKS node group min, desired and max sizes, Cluster Autoscaler readiness | 4 |
| A12 | `eks-workload` HorizontalPodAutoscaler, PodDisruptionBudget, zone spread | 4 |
| A13 | ALB connection settings (idle timeout, deregistration delay) | 2 |
| A14 | CloudFront caching | 2 |

### B. Agent (45)

| ID | Criterion | Weight |
|---|---|---|
| B1 | Terraform `-parallelism` configurable, with the provider-crash fallback | 5 |
| B2 | Image builds and Terraform generation run concurrently | 3 |
| B3 | Gates run in parallel | 2 |
| B4 | Model calls have timeouts, plus bounded retries with backoff on 429, 5xx and dropped connections | 7 |
| B5 | Retries when AWS throttles API calls (AWS CLI and Terraform provider) | 5 |
| B6 | Timeouts on every external process | 3 |
| B7 | Limits for large repositories in the scanner | 3 |
| B8 | State locking for concurrent runs of the same app, with release of stale locks | 4 |
| B9 | Isolation per app and per environment (state key, folders, resource names) | 3 |
| B10 | Retention of run history and bounds on disk growth | 5 |
| B11 | Bounds on the experience memory | 2 |
| B12 | Run observability at scale (stage timings, token counts per call) | 3 |

## 3. Results

| ID | Before | Evidence before | After | Evidence after |
|---|---|---|---|---|
| A1 | 0 | `modules/aws/ecs-service/main.tf:165`: fixed `desired_count`, no `aws_appautoscaling_*` resources | 9 | `ecs-service/scale.tf`: target tracking on CPU (default 60 %), memory and ALB requests per target; turned on by `autoscaling_max_count` |
| A2 | 2 | `ecs-service/main.tf:173,176`: grace period hard-coded to 120 s, 50/200 % bounds, no circuit breaker | 4 | `deployment_circuit_breaker` (rollback), `health_check_grace_period_seconds`, `deployment_minimum_healthy_percent` and `deployment_maximum_percent` as inputs |
| A3 | 4 | Fargate services run in private subnets in two zones; `nat_gateway_per_az` (gate ENV-005) | 4 | unchanged |
| A4 | 0 | `internal/config/environments.go`: staging has no scaling requirement | 6 | profile fields `autoscaling_min`, `autoscaling_max`, `db_storage_autoscaling`; guard in `internal/generate/env.go`; gates ENV-009 and ENV-010 in `internal/gates/env.go` |
| A5 | 3 | min_replicas 2, Multi-AZ database (ENV-001, ENV-004) | 3 | unchanged |
| A6 | 0 | `rds-database/main.tf:27`: fixed `allocated_storage` | 5 | `max_allocated_storage` input, with a precondition that it is larger than `allocated_storage` |
| A7 | 1.5 | `rds-database/main.tf:26`: `instance_class` is the only control | 3 | `read_replica_count` (0 to 5, with the primary's protections), `replica_instance_class`, `storage_type`; output `replica_addresses` |
| A8 | 2 | `rds-database/main.tf:44`: Performance Insights on, enhanced monitoring on | 2 | plus `performance_insights_retention_days` |
| A9 | 1.5 | `elasticache-redis/main.tf:19,27`: `nodes` and automatic failover only | 3 | `multi_az`, cluster mode (`shards`, `replicas_per_shard`), `parameter_group_name` |
| A10 | 2 | `lambda-function/main.tf:76,90`: reserved concurrency and DLQ | 4 | `provisioned_concurrent_executions` on a `live` alias, `publish`, `maximum_retry_attempts`, `maximum_event_age_in_seconds` |
| A11 | 2 | `eks-cluster/main.tf:103-107`: node group sizes configurable; no autoscaler permissions | 3 | `cluster_autoscaler` (Pod Identity IAM role scoped to this cluster's node groups), `metrics_server` add-on, `node_capacity_type` (the autoscaler itself is not installed, see section 5) |
| A12 | 0 | `eks-workload/main.tf:70`: fixed replicas | 4 | `hpa_max_replicas` and related inputs (HPA autoscaling/v2), `pdb_min_available`, `spread_across_zones` |
| A13 | 1 | `alb-load-balancer/main.tf:69`: AWS defaults; no idle-timeout input | 1 | unchanged (module owned by the security workstream) |
| A14 | 2 | `cloudfront-distribution/main.tf:19-24,108`: cache policy, TTL inputs, compression | 2 | unchanged |
| **A** | **21** | | **53** | |
| B1 | 2.5 | `internal/tf/tf.go:46-50`: fixed 30; crash fallback to 8 at line 164 | 5 | `iac.parallelism` (default 30, range 1 to 256); destroy retries use the smaller of the configured value and 10; the fallback to 8 is kept |
| B2 | 3 | `internal/build/build.go:126-151` (bounded at 3); `pipeline.go` runs generate and build concurrently | 3 | unchanged |
| B3 | 2 | `internal/gates/gates.go:87`: all gates run concurrently | 2 | unchanged |
| B4 | 3.5 | `internal/llm/llm.go:51,70-77`: one retry after a claude-code timeout only; the OpenAI-compatible (SubAPI) path has no retry on 429 or 5xx | 5 | `internal/pipeline/scale.go` `WithRetries`: up to 3 retries, exponential backoff with jitter (2 s, 4 s, 8 s, capped at 60 s), no retry on permanent errors, at most one retry after a timeout, stops when the run is cancelled; `llm.retries` setting. Not yet wired into `cmd/` (section 5) |
| B5 | 2.5 | AWS CLI defaults (standard mode, 3 attempts); the Terraform provider has its own retries | 4 | `config.AWSCLIRetryEnv`: `AWS_RETRY_MODE=adaptive`, `AWS_MAX_ATTEMPTS=8` on every `aws` call in the pipeline, health and build steps (an explicit environment setting wins); the Terraform provider keeps its larger default |
| B6 | 3 | `execx` timeouts, `iac.timeout`, `llm.timeout` | 3 | unchanged |
| B7 | 1.5 | `internal/scan/scan.go:21-28`: skip directories and a 2 MiB file cap; no cap on total files | 1.5 | unchanged (package owned by the security workstream) |
| B8 | 4 | S3 native lock, `-lock-timeout=60s`, release of stale locks (`pipeline/interrupt.go:366,400`) | 4 | unchanged |
| B9 | 3 | `deployments/<app>-<env>/`, a state key per environment, resource names per environment | 3 | unchanged |
| B10 | 0 | `pipeline/pipeline.go:96`: `.infra-pilot/runs/<app>/` grows without limit | 3.75 | `runs.keep`: removes the oldest finished runs after each run. It never removes runs awaiting approval, runs with an open pull request, runs still in progress, the latest run, or the run that change detection reuses. Default 0 keeps every run (audit trail) |
| B11 | 2 | `memory` caps (`max_prompt_chars`, 50 corrections, flock) | 2 | unchanged |
| B12 | 3 | stage durations and token counts per call in `run.json` and `trace.jsonl` | 3 | unchanged |
| **B** | **30** | | **39.25** | |
| **Total** | **51** | | **92** | |

## 4. Changes made

### 4.1 Modules (new inputs in `variables_scale.tf`, logic in `scale.tf`)

| Module | New inputs (default = previous behaviour) | New outputs | Tests |
|---|---|---|---|
| `aws/ecs-service` | `autoscaling_max_count` (null), `autoscaling_min_count`, `autoscaling_cpu_target` (60), `autoscaling_memory_target`, `autoscaling_requests_per_target`, `autoscaling_alb_arn`, cooldowns, `deployment_circuit_breaker` (false), `deployment_minimum_healthy_percent` (50), `deployment_maximum_percent` (200), `health_check_grace_period_seconds` (120) | `autoscaling_enabled` | `tests/scale.tftest.hcl` (3 runs) |
| `aws/rds-database` | `max_allocated_storage` (null), `storage_type`, `performance_insights_retention_days`, `read_replica_count` (0), `replica_instance_class` | `replica_addresses`, `storage_autoscaling` | 3 runs |
| `aws/elasticache-redis` | `multi_az` (null), `shards` (null), `replicas_per_shard`, `parameter_group_name` | `address` becomes the configuration endpoint in cluster mode | 4 runs |
| `aws/lambda-function` | `provisioned_concurrent_executions` (null), `publish` (false), `alias_name`, `maximum_retry_attempts`, `maximum_event_age_in_seconds` | `alias_arn`, `alias_invoke_arn` | 2 runs (added next to the existing emulator test) |
| `aws/eks-cluster` | `cluster_autoscaler` (false), `metrics_server` (false), `node_capacity_type` (null) | `cluster_autoscaler_role_arn` | 2 runs |
| `aws/eks-workload` | `hpa_max_replicas` (null), `hpa_min_replicas`, `hpa_cpu_target` (70), `hpa_memory_target`, `pdb_min_available`, `spread_across_zones` (false) | none | 3 runs |

How "no change" was checked:
- Each test file has a `defaults_*` run that asserts no new resources are created and that the existing values are unchanged.
- The rendered `eks-workload` Deployment and StatefulSet manifests were compared before and after the change, using `terraform console`, and are byte-identical.
- Existing input and output names are unchanged, and no input was made required.

The module READMEs now have a Scaling section and regenerated Inputs and Outputs tables. `ecs-service`, `rds-database` and `elasticache-redis` had no README, so one was added to each. In `scripts/gen-module-index.py`, the list of notable inputs now includes the main scaling inputs. `skills/terraform-modules/MODULES.md` was regenerated from the module files.

### 4.2 Staging profile (environment profiles)

| Layer | Change |
|---|---|
| `internal/config/environments.go` | New profile fields `autoscaling_min`, `autoscaling_max` and `db_storage_autoscaling`. The built-in staging profile uses 2, 4 and true. These fields are validated and listed in the profile's requirements. |
| `infra-pilot.yaml`, `infra-pilot.aws.yaml` | The staging entries set the same three values. An entry in these files replaces the built-in profile, so the values had to be added here too. |
| `internal/generate/env.go` | The guard rejects a `main.tf` in which an application `ecs-service` lacks a literal `autoscaling_max_count` of at least 4 and an `autoscaling_min_count` (or `desired_count`) of at least 2, or in which an `rds-database` lacks `max_allocated_storage` greater than `allocated_storage`. The AI repairs the file within its existing repair budget. |
| `internal/gates/env.go` | **ENV-009**: every application ECS service has an `aws_appautoscaling_target` (min ≥ 2, max ≥ 4) and at least one policy. **ENV-010**: every `aws_db_instance` has storage autoscaling. Both read the plan JSON and block approval. Like every `ENV-*` finding, they cannot be accepted through the risk register. |
| `internal/prompts/generate.md`, `spec.md` | Rules for the two new requirements. |
| `docs/ENVIRONMENTS.md` | Two rows added to the "What differs" table. |

Container datastores (for example a redis container on ECS) never autoscale. The emulator is exempt from ECS autoscaling, as it already is from the CloudFront front door, because Application Auto Scaling is not confirmed to work on Floci. Storage autoscaling applies on the emulator too.

### 4.3 Agent

| Change | Files |
|---|---|
| Bounded model-call retries (`llm.retries`) for the SubAPI / OpenAI-compatible and claude-code providers. **Updated 2026-12-11:** moved into `llm.New` for every provider (the Anthropic SDK's own retries are switched off), default 2 retries = 3 attempts, about 10s then 30s apart. | `internal/llm/retry.go`, `llm.go`; `internal/pipeline/scale.go` (log only) |
| AWS CLI throttling retries (`adaptive`, 8 attempts) on the pipeline, health and build `aws` calls | `internal/config/scale.go`, `internal/pipeline/{pipeline,teardown,remediation}.go`, `internal/health/health.go`, `internal/build/build.go` |
| `iac.parallelism` (default 30) | `internal/config/{config,scale}.go`, `internal/pipeline/{pipeline,teardown,scale}.go` |
| `runs.keep` run-history retention (default 0 = keep all) | `internal/config/scale.go`, `internal/pipeline/{pipeline,scale}.go` |
| Unit tests | `internal/config/scale_test.go`, `internal/pipeline/scale_test.go`, additions to `internal/gates/env_test.go` and `internal/generate/env_test.go` |

## 5. Open items and reasons

| Item | Reason it is open | Proposed next step |
|---|---|---|
| ALB `idle_timeout` and target-group `deregistration_delay` inputs (A13) | `alb-load-balancer` is owned by the security workstream | Add `idle_timeout = 60` and `deregistration_delay = 300` inputs; both defaults keep today's AWS values |
| Model-call retries for the target choice in `cmd/infra-pilot/deploy.go:388` and for evals (`cmd/infra-pilot/eval.go:83`, `internal/eval/eval.go:66`) | Outside this workstream's files | Wrap each provider: `prov = pipeline.WithRetries(prov, c, p.Out)` before `trace.Model(...)`. Or move the wrapper into `llm.New` (owned by the security workstream) |
| Honouring `Retry-After` on 429 responses | Needs the HTTP response inside `internal/llm/providers.go` (owned by the security workstream) | Return a typed error that carries `Retry-After`; `llmRetry` would then wait at least that long |
| AWS CLI retries in `internal/triage` and `internal/target` (`sts get-caller-identity`) | Owned by others | Use `config.AWSCLIRetryEnv(env)` on their `aws` commands |
| A cap on the number of files the scanner reads (B7) | `internal/scan` is owned by the security workstream | Stop the walk after, for example, 50,000 files or 10 levels deep, with a note in the profile |
| Running the Cluster Autoscaler itself on EKS | Needs a Helm or manifest install and a decision on versions | Add an optional `eks-cluster-autoscaler` workload that uses `cluster_autoscaler_role_arn` |
| Staging autoscaling on EKS and Lambda | The staging profile shapes ECS only, as before | Add an HPA requirement for `eks-workload` once metrics-server is verified on real EKS |
| Terraform resets `desired_count` on every apply | Lifecycle `ignore_changes` cannot be made conditional without a breaking change to the resource address | Documented: set `desired_count` to the autoscaling minimum. A later major version could split the resource behind a `moved` block |
| Two runs of the same app started in the same second share a run ID | Run IDs have one-second resolution | Add a suffix when the folder already exists |
| `runs.keep` defaults to 0 | Keeping every run preserves the audit trail; deleting records by default would change behaviour | Set `runs: {keep: 50}` in `infra-pilot.aws.yaml` once the audit needs are agreed |
| Real-AWS verification of staging autoscaling | No cloud actions were allowed in this audit | Deploy `static-site` with `--env staging` and check that `application-autoscaling describe-scalable-targets` shows min 2, max 4 |

## 6. How dev and staging scale now

| | dev | staging (real AWS) | staging (emulator) |
|---|---|---|---|
| ECS tasks | fixed 1 | 2 to 4 or more, CPU target tracking at 60 % (ENV-004, ENV-009) | fixed 2 or more |
| Fargate size | 256 / 512 | at least 512 / 1024 | at least 512 / 1024 |
| NAT | one shared | one per zone | one per zone |
| RDS | single-AZ, fixed 20 GiB | Multi-AZ, storage autoscaling (ENV-001, ENV-010) | storage autoscaling (ENV-010) |
| Optional for any environment | autoscaling, circuit breaker, read replicas, Redis cluster mode, Lambda provisioned concurrency, EKS HPA, PDB, zone spread and Cluster Autoscaler permissions are all available as module inputs | same | same |

Cost note: autoscaling raises the staging ceiling from 2 to 4 tasks of 0.5 vCPU and 1 GB each, which is about $29 per month more at full scale-out. At rest, staging cost is unchanged because the minimum stays at 2 tasks. Storage autoscaling bills only for storage actually used.

## 7. Evidence

Files in `docs/scalability/results/2026-12-05/`:
- `ci-validate.txt`: all 47 roots valid, fmt clean.
- `ci-policy.txt`: conftest, Checkov (modules and deployments) and TFLint all OK.
- `grade.txt`: `make grade` RESULT: PASS.
- `module-scale-tests.txt`: 17 offline module test runs, all passed.
- `go-scale-tests.txt`: the new and updated Go tests, all passed.
