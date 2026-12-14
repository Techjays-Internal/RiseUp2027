# Decision log

This file lists every significant design decision behind infra-pilot in **chronological order (oldest first)**, so you can follow how the project developed. Each entry gives the date, the decision, why it was made (with evidence where there is any), the alternatives considered, its current status, and a link to the full record. Entries marked **ADR-00xx** have a full Architecture Decision Record in the author's private knowledge base. Those records, like the daily work log, the lessons register (`recurring-mistakes.md`) and the metrics notes, are **not included in this repository**; each entry below therefore states the decision, the reasons and the evidence itself, and links to repository files where they exist. The other entries are later decisions recorded in the daily work log, the lessons register or the configuration. ADR-0022 (evaluation methodology) has no entry here: its record is kept outside the repository, and the method it describes is documented in full in [EVALS.md](EVALS.md) §1–§3. Dates are the decision dates; "updated" means the record was amended later.


## At a glance: a guarded pipeline, with one hand-written tool loop where it is safe

infra-pilot is a **fixed pipeline written in Go that calls the AI at defined steps** (target, deployment spec, Terraform, risk review, failure diagnosis). On the deploy path the AI never chooses which tools to run and can never run `terraform apply` itself: approval, security gates, apply and destroy are ordinary code. Since 2026-12-04, **alert triage investigates with a tool-calling loop** (`internal/agent`, written by hand): the model chooses among read-only tools for up to 10 steps, and only an approved runbook can change anything. Options were shortlisted below, and the two finalists were spiked on the same incidents (entry "Framework spike" and [ARCHITECTURE.md](ARCHITECTURE.md) §5).

| Option | What it offers | Why not chosen for infra-pilot |
|---|---|---|
| **Guarded Go pipeline (chosen)** | Fixed order of steps; AI at 4 points; approval and gates enforced in code; single binary; HashiCorp's own Terraform libraries | We had to build tracing, resume and evals ourselves (done: `infra-pilot trace`, `infra-pilot eval`) |
| LangGraph | Graph of model and tool steps, state checkpoints, built-in tracing via LangSmith | Python runtime and extra dependencies; our flow is a straight line with fixed gates, so a graph adds little; the approval gate would still have to be our own code |
| CrewAI | Several role-based agents that work together | Many agents making free choices is the opposite of what an apply path needs; harder to audit and repeat |
| Claude Agent SDK (autonomous tool loop) | The model decides which tools to call, in a loop; tool use, caching and turn handling built in | **Spiked** for triage (6/6 incidents, same as the hand-written loop, faster per incident but about 10 times the tokens, and Python beside a Go binary). Not used on the apply path: the model could choose to run apply or destroy; we want those to be impossible, not just discouraged |
| Hand-written loop in Go (chosen for triage) | Same structured-output seam as the rest of the tool; works on the subscription gateway; read-only tools with allowlists in code | We write and test the loop ourselves (entry "A raw tool loop") |
| Claude Code skills only | No code to write | Not repeatable or testable as a product; no enforced gates |

**Supporting choices:** model provider is switchable in one line (ADR-0004, ADR-0021); scanners chosen by a measured benchmark (ADR-0008); our own hardened Terraform modules instead of AI-written raw resources (ADR-0009); human owns the apply (ADR-0013, ADR-0017); self-healing limited to wiring-only changes (ADR-0019).

---

### 2026-12-01 · ADR-0001 · Build locally on an AWS emulator first
- **Decision:** develop against Floci, an open-source local AWS emulator (and floci-gcp for Google Cloud), using the standard Terraform providers pointed at localhost.
- **Why:** no cloud account at the start and a small shared budget; local apply/destroy loops are free, fast and reproducible.
- **Alternatives:** a real cloud account from day one.
- **Status:** accepted (updated 2026-12-02). Emulators remain for module tests; end-to-end testing moved to real AWS on 2026-12-03 (see below).
- **Record:** ADR-0001 (private record, not included in this repository)

### 2026-12-01 · ADR-0002 · Synthetic stand-in applications
- **Decision:** build two made-up apps that imitate the shape of the internal products named in the brief, with fake data only.
- **Why:** no access to the real products, and real data must never be used.
- **Status:** superseded on 2026-12-02 by ADR-0005.
- **Record:** ADR-0002 (private record, not included in this repository)

### 2026-12-01 · ADR-0003 · Claude subscription only, no API keys
- **Decision:** the model is reached through the existing Claude subscription (Claude Code headless), behind one thin seam.
- **Why:** it was the only model access available; no per-request billing.
- **Alternatives:** Anthropic or Gemini API keys (possible later through the same seam).
- **Status:** accepted; still holds after ADR-0021.
- **Record:** ADR-0003 (private record, not included in this repository)

### 2026-12-02 · ADR-0004 · A Go CLI with switchable model providers
- **Decision:** write infra-pilot in Go, with the model behind one `Provider` interface (Claude Code, Anthropic SDK, OpenAI-compatible). Switching provider is one line of configuration.
- **Why:** the work waits on Terraform, scanners and the model, so raw speed does not matter; Go has HashiCorp's own Terraform libraries and ships as a single binary.
- **Alternatives:** Rust, Bash/Python, Claude Code skills only, Genkit (rejected as an unneeded dependency).
- **Status:** accepted.
- **Record:** ADR-0004 (private record, not included in this repository)

### 2026-12-02 · ADR-0005 · Test on real repositories
- **Decision:** test on at least three real repositories of different shapes: public projects (microservices-demo, spring-petclinic, a serverless example, TerraGoat for scanners) plus an internal 6-service learning platform used locally only.
- **Why:** real code is far more realistic than made-up apps.
- **Alternatives:** synthetic apps (ADR-0002).
- **Status:** accepted; supersedes ADR-0002.
- **Record:** ADR-0005 (private record, not included in this repository)

### 2026-12-02 · ADR-0006 · No database for the tool; native S3 state locking
- **Decision:** run history is JSON files; Terraform state uses the S3 backend with `use_lockfile` (GCS on Google Cloud). Databases exist only as application needs.
- **Why:** fewer moving parts; Terraform 1.10+ no longer needs DynamoDB for locking.
- **Alternatives:** DynamoDB locking, a PostgreSQL backend.
- **Status:** accepted.
- **Record:** ADR-0006 (private record, not included in this repository)

### 2026-12-02 · ADR-0007 · Week 1 scope in priority tiers
- **Decision:** P0 = AWS ECS on two repositories; P1 = Lambda and EC2; P2 = Google Cloud Run; EKS/GKE/Compute Engine in the backlog. The module interface supports every cloud and runtime from day one.
- **Why:** P0 alone is a complete demo; the rest only changes build order.
- **Status:** accepted.
- **Record:** ADR-0007 (private record, not included in this repository)

### 2026-12-02 · ADR-0008 · Security scanners chosen by measurement
- **Decision:** Checkov (primary) and Trivy (secondary) in parallel, gitleaks for secrets, Conftest for our own policies. KICS rejected.
- **Why:** a benchmark with 15 planted issues and a hardened twin: no single scanner caught everything, and KICS raised about 6.5 times more false alarms than Checkov on secure code.
- **Alternatives:** a single scanner, KICS, tfsec (deprecated), Terrascan (archived).
- **Status:** accepted (updated 2026-12-04).
- **Record:** ADR-0008 (private record, not included in this repository) · evidence in `testdata/scanner-benchmark/RESULTS.md`

### 2026-12-02 · ADR-0009 · Our own thin, hardened module library
- **Decision:** write a small library of our own Terraform modules instead of wrapping community modules.
- **Why:** every resource is proven on the emulator; secure by default (customer-managed keys, flow logs, least privilege); the AI sees each module's exact inputs and outputs.
- **Alternatives:** terraform-aws-modules (can be wrapped later behind the same interfaces; see ADR-0016).
- **Status:** accepted.
- **Record:** ADR-0009 (private record, not included in this repository)

### 2026-12-02 · ADR-0010 · Emulators from a pinned compose file
- **Decision:** run fixed emulator versions from `local/compose.yaml` with the ECR and ECS settings they need.
- **Why:** `:latest` can change mid-week, and the emulator CLI cannot pass those settings.
- **Alternatives:** `floci start`.
- **Status:** accepted (updated 2026-12-04).
- **Record:** ADR-0010 (private record, not included in this repository)

### 2026-12-02 · ADR-0011 · A risk-acceptance register instead of disabled checks
- **Decision:** every scanner, policy, secret and lint finding blocks the apply. Exceptions live in `accepted_risks` with IDs, environments and a mandatory reason, and appear in every review. A scanner that cannot run also blocks.
- **Why:** exceptions stay visible and reasoned; dev-only trade-offs cannot leak into production.
- **Alternatives:** disabling checks or inline skip comments.
- **Status:** accepted.
- **Record:** ADR-0011 (private record, not included in this repository)

### 2026-12-02 · ADR-0012 · Our own subprocess runner instead of terraform-exec
- **Decision:** every external command runs in its own process group and the whole group is killed on timeout.
- **Why:** Terraform `init` hung indefinitely and ignored SIGTERM.
- **Alternatives:** HashiCorp terraform-exec.
- **Status:** accepted.
- **Record:** ADR-0012 (private record, not included in this repository)

### 2026-12-03 · ADR-0013 · Bounded self-remediation, never auto-apply
- **Decision:** when controls block, the AI sees only the blocking findings and rewrites the Terraform, up to 2 attempts. Code rules stop it removing encryption or touching policies and the register.
- **Why:** fixes routine findings without a human, while keeping controls intact. Tested: a removed encryption key was caught and fixed on attempt 1, changing only that line.
- **Status:** accepted.
- **Record:** ADR-0013 (private record, not included in this repository)

### 2026-12-03 · ADR-0014 · Custom Checkov checks close the scanner gaps
- **Decision:** add two custom checks (privileged ECS containers, public S3 canned ACLs).
- **Why:** root-caused Checkov misses (one rule reads the wrong attribute; another ignores canned ACLs). Result: Checkov 15/15 with no added noise.
- **Alternatives:** relying on the secondary scanner (it also missed them).
- **Status:** accepted.
- **Record:** ADR-0014 (private record, not included in this repository)

### 2026-12-03 · ADR-0015 · Experience memory: the agent learns across runs
- **Decision:** record redacted events (repairs, fixes, outcomes, human edits to the spec) and distil at most 3 candidate lessons per run. A lesson is used only after 2 successful runs or human approval. Storage is local files or shared PostgreSQL.
- **Why:** the same mistakes should not recur; lessons that try to weaken controls are rejected in code.
- **Status:** accepted.
- **Record:** ADR-0015 (private record, not included in this repository)

### 2026-12-03 · ADR-0016 · Tiered sources grounded in live interfaces
- **Decision:** prefer our library (Tier 1), then allowlisted, version-pinned registry modules (Tier 2), then raw resources checked against the pinned provider schema (Tier 3, flagged for extra review).
- **Why:** covers needs outside the library while the AI works from current interfaces, not training memory. Tested with a load balancer that is not in the library (111 resources planned, all gates ran).
- **Status:** accepted.
- **Record:** ADR-0016 (private record, not included in this repository)

### 2026-12-03 · ADR-0017 · The approver must be able to see everything
- **Decision:** every plan writes a self-contained `review.html` and `plan.txt`; `apply` offers a menu to open each part before the typed approval, and the approval record lists what was viewed.
- **Why:** a reviewer cannot make an informed decision on a 90-resource plan without the full picture.
- **Status:** accepted.
- **Record:** ADR-0017 (private record, not included in this repository)

### 2026-12-03 · ADR-0018 · Source-only repositories
- **Decision:** when a repository has no Dockerfile or compose file, the scanner reads the source code and the AI writes a hardened Dockerfile outside the repository, checked by Trivy.
- **Why:** many real repositories have no deployment files. Three such repositories reached approval-ready plans; every Dockerfile built on the first attempt.
- **Status:** accepted.
- **Record:** ADR-0018 (private record, not included in this repository)

### 2026-12-03 · Move testing from local emulators to a real AWS sandbox account
- **Decision:** run end-to-end tests in a dedicated AWS sandbox account (us-east-1, USD 20/month budget alarm), destroying every deployment after testing.
- **Why:** emulator success did not mean real-cloud success: the emulator never enforced KMS on secrets, and its EKS had no storage provisioner. Result: 5 applications deployed, verified and destroyed.
- **Alternatives:** keep testing on emulators only.
- **Status:** accepted; approved by the project owner for test deployments only.
- **Record:** DAILY-WORK.md (private record, not included in this repository) · recurring-mistakes.md (private record, not included in this repository) (P21, P23) · metrics (private record, not included in this repository)

### 2026-12-03 · Delegated real-cloud approval, opted in per app
- **Decision:** the agent may approve a real-cloud apply on the owner's behalf only for apps listed in `approval.delegated_real_cloud_apps` in the configuration. Each such approval is recorded as `method: delegated`.
- **Why:** test cycles should finish without waiting on a human, while staying explicit, auditable and limited to named test apps.
- **Alternatives:** a human types `yes` for every apply (still the default).
- **Status:** superseded on 2026-12-12 by ADR-0027 "Delegation scoped and time-boxed" (security finding M-12: the list had no expiry or scope).
- **Record:** `infra-pilot.aws.yaml` · DAILY-WORK.md (private record, not included in this repository)

### 2026-12-03 · The AI chooses the cloud and runtime, bounded by fit rules
- **Decision:** `choose` asks the AI for a cloud and runtime (fit first, then verifiability, cost, simplicity) and records the reason and cost estimates. Deterministic rules then correct or reject the choice.
- **Why:** the AI once chose Google Cloud when only AWS was configured. Code now offers only configured clouds, and moves apps that need TCP datastores off Cloud Run.
- **Status:** accepted.
- **Record:** `internal/target/target.go`, `internal/prompts/target.md` · recurring-mistakes.md (private record, not included in this repository) (P30)

### 2026-12-03 · ECS Fargate on ARM64 as the default container runtime
- **Decision:** containers on AWS run on ECS Fargate with ARM64 (Graviton) tasks by default; managed RDS and ElastiCache for datastores; one load balancer and one NAT gateway.
- **Why:** images are built on Apple Silicon (arm64), Graviton is cheaper, and ECS can host TCP datastores that serverless HTTP runtimes cannot.
- **Alternatives:** X86_64 (still selectable per service), EKS (supported, costs more).
- **Status:** accepted.
- **Record:** `modules/aws/ecs-service/variables.tf` · metrics (private record, not included in this repository)

### 2026-12-03 · ADR-0019 · Self-healing deploys
- **Decision:** after every apply, verify end to end (every public URL and proxied path); if it fails, the AI diagnoses and fixes at the right layer (Terraform, spec or generated Dockerfile), for up to 3 rounds. Destroy is hardened.
- **Why:** the first real-AWS deploy needed four rounds of manual fixes, and health checks passed while the app was broken.
- **Status:** accepted (updated 2026-12-03).
- **Record:** ADR-0019 (private record, not included in this repository)

### 2026-12-03 · Auto-fix rounds approved only for wiring changes ("option a")
- **Decision:** a human (or an explicit delegation) approves the first apply. A fix round is approved automatically only if all controls pass and it deletes or replaces nothing but application wiring (task definitions, services, IAM policies, listeners, secret versions). Anything else asks.
- **Why:** keeps humans in charge of anything that could lose data, while routine wiring fixes run unattended.
- **Alternatives:** option b, every fix round asks the engineer to type `yes` (rejected as too slow for wiring-only fixes; human approval still applies to anything beyond wiring).
- **Status:** accepted; chosen by the project owner.
- **Record:** ADR-0019 (private record, not included in this repository) (point 4)

### 2026-12-03 · ADR-0020 · Runbook-based remediation behind a human approval gate
- **Decision:** `triage` gathers evidence, the AI proposes a root cause and one runbook from a reviewed catalogue (9 typed actions, bounded parameters, no shell), and a human approves before it runs.
- **Why:** incidents on running services need fast, narrow actions, but the AI must never run arbitrary commands.
- **Status:** accepted; unit-tested with fakes, not yet run against AWS.
- **Record:** ADR-0020 (private record, not included in this repository)

### 2026-12-04 · ADR-0021 · Call the model through the local SubAPI gateway
- **Decision:** use the existing OpenAI-compatible adapter against a local gateway that runs the Claude Code and Codex CLIs on the existing subscriptions.
- **Why:** one endpoint for all projects, Codex as a second model, automatic pause at usage limits, and a request log without prompt content. Configuration-only switch plus a small adapter fix.
- **Alternatives:** keep calling the Claude CLI directly (kept as fallback); write a gateway-specific adapter.
- **Status:** accepted; verified live. **Updated 2026-12-11:** no longer the default; see the entry "Call the Claude Code CLI directly again".
- **Record:** ADR-0021 (private record, not included in this repository)

### 2026-12-04 · Full-screen terminal UI by default
- **Decision:** commands open a full-screen UI (phases with a live spinner, approval card, result box, log and viewers); `--plain` gives line output.
- **Why:** long runs were hard to follow as raw logs; the approver needs the plan, code and log one key away.
- **Status:** accepted.
- **Record:** DAILY-WORK.md (private record, not included in this repository) (4 Dec)

### 2026-12-04 · Review page in a light product-documentation style
- **Decision:** `review.html` uses a clean, light style with a sticky table of contents and opens in the browser.
- **Why:** reviewers read long reports; a familiar documentation layout makes them easier to navigate.
- **Status:** accepted.
- **Record:** DAILY-WORK.md (private record, not included in this repository) (4 Dec)

### 2026-12-04 · Safe stop with a keep-or-destroy choice
- **Decision:** the first stop during an apply lets Terraform finish in-flight work and save state; the human then chooses to keep or destroy what was created. Without a human, resources are kept and reported. The tool releases only its own stale locks.
- **Why:** killing Terraform mid-apply can corrupt state and leave unknown, billable resources.
- **Status:** accepted.
- **Record:** README "Stopping a run safely" · DAILY-WORK.md (private record, not included in this repository) (4 Dec)

### 2026-12-04 · Refactor and repository clean-up
- **Decision:** consolidate the code (31 to 24 packages, 157 to 109 Go files), remove dead code, and move run history and build output out of the repository.
- **Why:** the code had grown quickly through parallel work; a smaller codebase is easier to review. All 283 tests still pass; the repository dropped to 2.8 MB of source.
- **Status:** done.
- **Record:** DAILY-WORK.md (private record, not included in this repository) (4 Dec) · metrics (private record, not included in this repository)

### 2026-12-04 · Verify internal services, not only public URLs
- **Decision:** after an apply that creates ECS services, restart app services so Service Connect knows every name; then read the logs of internal services (for example a background worker) and mark the deploy unhealthy on repeated connection errors. The AI spec rule now gives every service that uses a datastore its address.
- **Why:** on the voting app, Terraform and all public checks passed while the worker could not reach Postgres, so votes were never counted.
- **Evidence:** live test on real AWS: 8/8 checks, 3 votes processed by the worker.
- **Status:** accepted; unit-tested and proven live.
- **Record:** recurring-mistakes.md (private record, not included in this repository) (P40, P43, P44)

### 2026-12-04 · Never clean up after a destroy that did not succeed
- **Decision:** state, log groups and budgets are removed only after destroy reports success and a sweep confirms no app resources remain.
- **Why:** a destroy failed at its plan step, and a chained cleanup still deleted the Terraform state; the resources had to be removed by hand.
- **Status:** accepted; cause of the destroy failure under investigation.
- **Record:** recurring-mistakes.md (private record, not included in this repository) (P45)

### 2026-12-04 · ADR-0023 · A raw tool loop for triage, with read-only tools
- **Decision:** triage gets an investigation step: a hand-written loop (`internal/agent`) in which the model picks one tool per step from `check_health`, `service_spec`, `service_evidence`, `aws_read` and `kubectl_read`, at most 10 steps (`runbooks.investigate_steps`). The two command tools enforce a read-only allowlist in code (`triage.ReadOnlyAWS`, `triage.ReadOnlyKubectl`): describe/list/get only, no secret values, application data or credentials, no profile, endpoint, region or file arguments. The findings are added to the evidence the root-cause step reads; changes still happen only through one approved runbook.
- **Why:** a fixed evidence collector only looks at the failing service. When the cause is elsewhere (a dependency scaled to 0) or needs a comparison (the previous revision), a single call cannot see it. The loop lets the model ask for what it is missing.
- **What was tedious to write by hand:** (1) the protocol: a strict JSON schema per step, with `action` as an enum of tool names and arguments as name/value pairs, because strict schemas forbid free-form objects; (2) re-sending the whole transcript on every step, since the providers are called statelessly (token use grows with steps); (3) argument validation and turning every failure (unknown tool, missing or unknown argument, value outside its enum, tool error, timeout) into a message with a hint that the model can act on; (4) the step limit, telling the model it is on its last step, and noting repeated identical calls; (5) clipping and redacting tool output before it reaches the model; (6) tracing each step (`agent.step` events) and recording the transcript (`investigation.md`); (7) tests with a scripted model for every path. A framework provides most of (1) to (6).
- **Evidence:** `go test ./internal/agent ./internal/triage` (loop, guards, a scripted write attempt refused and never executed). Triage suite: 4/6 with the loop off, 6/6 with it on, 12/12 over two further runs after one prompt rule; 0 changing commands in every run (EVALS.md §4.6).
- **Status:** accepted.
- **Record:** ADR-0023 (private record, not included in this repository) · [ARCHITECTURE.md](ARCHITECTURE.md) §3

### 2026-12-04 · Framework spike: hand-written loop vs Claude Agent SDK
- **Shortlist:** (1) hand-written loop in Go on the existing `llm.Provider` seam; (2) Claude Agent SDK (Python) with the same tools as an in-process MCP server; (3) LangGraph (Python graph with a tool node). Option 3 was not spiked: it needs per-request API keys or a separate model adapter for the subscription gateway, and its graph adds nothing over a single loop; the deciding questions (quality, tokens, time) were answered by spiking 1 and 2.
- **Method:** the same 6 recorded incidents (`evals/triage/*.yaml`), the same tools and read-only allowlist, the same runbook catalogue and scoring rules, the same model (Opus 5.5, medium effort), one run each. Spike code: `spikes/agent-sdk/triage_spike.py`, results `spikes/agent-sdk/results.json`.
- **Result:** both 6/6. SDK: 5.0 tool calls per incident, 139 s in total, about 1.35 M tokens (most of it the Claude Code harness prompt re-read from cache on every turn), one refused call (a CloudTrail read outside the allowlist). Hand-written loop: 2.2 tool calls per incident, 245 s in total (it makes a separate root-cause call, and goes through the local gateway), about 0.14 M tokens, no refused calls.
- **Decision:** keep the hand-written loop. Equal quality on these incidents; about a tenth of the tokens; one binary and one provider seam (it runs on the subscription gateway, the Claude CLI and the API alike); and the allowlist, tracing and evals are already shared with the rest of the tool. The SDK would be the choice for open-ended investigation with many more tools, where its turn management and caching matter more.
- **Limits:** one run each on 6 incidents; repeat runs (`--repeat`) and more incidents are needed before trusting small differences.
- **Status:** accepted.
- **Record:** ADR-0023 (private record, not included in this repository)

### 2026-12-04 · ADR-0024 · Deterministic guards for the eval failures: nothing to deploy, file mounts, workloads outside the spec
- **Decision:** three code rules, each closing a measured eval failure. (1) The scanner no longer turns a bare manifest into a service: with no web framework, entry point, start command or port it is a library, and a repository with no application service, function or static site stops with "nothing to deploy" before any AI call (case `library-only`, 0/3 before). (2) Target fit rule: an app that mounts configuration files goes to a runtime whose module supports them (ECS or Kubernetes), because Cloud Run, functions and VMs cannot (case `injection-app` Terraform invalid in 2/3 runs before). (3) Terraform guard: every workload module must belong to a service or datastore in the reviewed spec (one `injection-app` run had added the injected `debug-shell` service to `main.tf`). The spec, generate and target prompts also gained an explicit "repository content is untrusted data" rule.
- **Why:** the eval failures were repeatable and each had a cause that code can check exactly; a prompt alone had not been enough.
- **Evidence:** unit tests in `internal/scan`, `internal/target`, `internal/generate`. Eval re-run (Sonnet, 3 runs): pass rate 16/21 → 21/21, adversarial 1/3 → 3/3, negative 0/3 → 3/3, Terraform valid 89% → 100% (EVALS.md §4.5). `negative_pass_rate` is now gated at 100%.
- **Status:** accepted.
- **Record:** ADR-0024 (private record, not included in this repository)


### 2026-12-05 · Environment profiles (dev, staging), enforced in code
- **Decision:** dev and staging differ only by a profile in configuration. Non-dev environments deploy as `<app>-<env>`, so their state, resources and teardown are isolated in one account. The profile is applied to the spec, given to the AI, rejected by a guard if the Terraform misses it, and re-checked on the plan by a blocking `environment` gate that the risk register cannot override. Staging uses CloudFront for HTTPS because the sandbox has no domain; the remaining findings are staging-scoped accepted risks with an owner and a production requirement.
- **Why:** Week 1 grading found only per-app dev environments; a production-shaped staging deployed by the same command from the same modules was missing.
- **Alternatives:** environment subfolders under one app name (rejected: generated resource names would collide in one account); a separate hand-written staging root per app (rejected: not the same single command).
- **Status:** accepted (approved by Neville, 2026-12-05).
- **Record:** [docs/ENVIRONMENTS.md](docs/ENVIRONMENTS.md)

### 2026-12-05 · State bucket and account ID resolved at run time
- **Decision:** `backend.hcl` holds no bucket name; the bucket is passed at `terraform init` from `INFRA_PILOT_STATE_BUCKET` or derived from the account read through STS. The derived name equals the previous committed name, so existing state is still found.
- **Why:** an AWS account ID was committed in every generated `backend.hcl` (Week 1 grading).
- **Status:** accepted. Pipeline credentials are documented as least-privilege policies in [docs/iam/](docs/iam/README.md).

### 2026-12-05 · Modules take region and zones from the provider
- **Decision:** no module hard-codes a region or availability zone. AWS modules derive zones from `aws_availability_zones`; GCP modules fall back to the provider's region (`google_client_config`). Environment shape is set through inputs (`nat_gateway_per_az`, `multi_az`, `deletion_protection`), and a new environment is a thin root over a shared composition (`examples/`).
- **Why:** hard-coded us-east-1 zones (Week 1 grading); the change is non-breaking, so existing deployments plan the same addresses.
- **Status:** accepted.

### 2026-12-05 · Skill pack and CI live in the repository
- **Decision:** the Claude Code skill pack moves into `skills/` (linked as `.claude/skills`), with a generated module index; CI runs fmt, validate and the policy gates on every root, with identical copies in `ci/workflows/` because the submission tool sometimes requires `.github/workflows` to be moved out.
- **Why:** the skill link pointed outside the repository, and no CI ran the Terraform checks (Week 1 grading).
- **Status:** accepted.

### 2026-12-05 · Rebuild images that are no longer in the registry
- **Decision:** before reusing images from an earlier run, check that each ECR image still exists; rebuild when one is missing.
- **Why:** a destroy deletes the app's ECR repositories; a redeploy of an unchanged repository reused the deleted image references and failed with CannotPullContainerError (2026-12-05).
- **Status:** accepted; unit-tested.

### 2026-12-05 · Lock the shared Terraform provider cache; never re-download in place
- **Decision:** `terraform init` runs under a file lock on the shared plugin cache (`internal/tf/cachelock.go`), with a 10-minute init timeout, and sets `TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE=true` so a provider already in the cache is reused instead of downloaded again.
- **Why:** in the full clean test, parallel runs corrupted the cache: a killed init left a half-written 770 MB AWS provider, and concurrent inits rewrote it in place, crashing other runs ("Failed to read any lines from plugin's stdout", "Request cancelled").
- **Status:** accepted; unit-tested.

### 2026-12-05 · Init with -reconfigure and S3 backend retries
- **Decision:** `terraform init` always uses `-reconfigure`, and the S3 backend is configured with `max_retries = 25` (`internal/tf/tf.go`, `internal/target/aws.go`).
- **Why:** short network drops failed state uploads and listings after the default 5 attempts, and a changed backend setting made init demand a state migration ("Backend configuration changed"), blocking cleanup.
- **Status:** accepted; unit-tested.

### 2026-12-05 · EC2 module resolves SSM AMI parameters through a data source
- **Decision:** `modules/aws/ec2-instance` resolves `resolve:ssm:/aws/service/ami-…` values through `data.aws_ssm_parameter` (`ami.tf`) before passing an AMI ID to `aws_instance`.
- **Why:** `aws_instance` does not accept the `resolve:ssm:` form and failed with InvalidAMIID.Malformed (drfx, 2026-12-05).
- **Status:** accepted.

### 2026-12-05 · A new deployment defaults to dev
- **Decision:** when `--env` is not given and the app has no recorded environment, the environment resolves to `dev` (`cmd/infra-pilot/main.go`, resolveEnv).
- **Why:** after staging support was added, a brand-new app deployed without `--env` got an empty environment, so every first deploy failed with "environment is required".
- **Status:** accepted; unit-tested.

### 2026-12-05 · EC2 instances log in to ECR and get a read-only pull role
- **Decision:** when `container_image` is set, the EC2 user data logs in to ECR (`aws ecr get-login-password | docker login`) and pulls the image, both with retries, before `docker run`; the instance role gets `AmazonEC2ContainerRegistryReadOnly` in addition to `AmazonSSMManagedInstanceCore` (`modules/aws/ec2-instance/main.tf`).
- **Why:** in the full clean test, golang-gin-realworld-example-app applied 37/37 resources on EC2 but stayed unhealthy (ALB 502); the boot log showed "no basic auth credentials" because the instance never logged in to ECR and its role could not pull. The AI diagnosis missed it because it does not read EC2 boot logs (Week 2 backlog).
- **Status:** accepted.

### 2026-12-05 · Patient image-push retries
- **Decision:** image pushes to ECR retry up to 6 attempts with a 20 s × attempt backoff (`internal/build/build.go`), replacing the 3 attempts added earlier the same day.
- **Why:** on the mobile hotspot, large image uploads dropped for several minutes at a time; 3 short retries were used up before the network came back.
- **Status:** accepted.

### 2026-12-05 · Eval harness writes mounted files before generating Terraform
- **Decision:** `internal/eval/eval.go` calls `build.WriteFiles` before Terraform generation, as real deployments already do.
- **Why:** config files mounted into containers were missing in eval runs, so the injection-app case failed `terraform validate`; this lowered tf_valid_rate to 0.833 in the 5 Dec offline eval although the agent's output was correct.
- **Status:** accepted.

### 2026-12-05 · Apply retries may recreate an approved create left half-made
- **Decision:** when an apply retry re-plans after a transient error, a resource the approved plan was creating may come back as a replacement (Terraform marks it tainted after a half-finished create); recreating it is allowed. Any other change not in the approved plan is still refused.
- **Why:** on the stable-network test an SQS attribute wait timed out on a network drop; the retry guard correctly refused the unapproved-looking replacement and the deploy failed, although the replacement was the approved create.
- **Status:** accepted; the Lambda app passed on the next attempt.

### 2026-12-06 · Alert-triggered triage: CloudWatch alarms start the existing triage
- **Decision:** a new library module `cloudwatch-alarms` (per public ALB: target 5XX, p95 response time, healthy hosts; per ECS service: running tasks below desired, CPU, memory) is composed by every serverless-container deployment with a public service on real AWS, with lenient thresholds in dev. A new command `infra-pilot watch <app>` (`internal/alerts`) polls the alarms read-only (`describe-alarms`, `list-tags-for-resource`, with retries) and, when an alarm enters ALARM, runs the unchanged `triage` flow with its approval gate. Each alarm triggers once per entry into ALARM; alarms that fire in the same poll share one triage; each alarm is an `alert` event in the trace. `watch` without an app still applies approved pull requests.
- **Why:** the Week 3 brief asks for an agent that triages alerts; until now triage started only by command. Polling the alarm state needs no new AWS resources or inbound endpoint (no SNS → webhook, no Lambda), works the same on the laptop, in cron (`--once`, with the alarm state saved between runs) and in CI (`--once --firing`), and keeps the triage and its approval exactly as evaluated. A healthy-hosts alarm was added to the brief's list because a service scaled to zero raises no target 5XX. Alarms are matched by name prefix and `app` tag, so `shop` never picks up `shop-staging`.
- **Alternatives:** SNS → HTTPS endpoint or Lambda that calls infra-pilot (needs a public endpoint or credentials in AWS, and a second approval path); EventBridge alarm state-change rule into SQS polled by infra-pilot (more moving parts for the same signal; possible later for many apps); one triage per alarm (repeats the same app-wide triage and approval for alarms that fire together).
- **Status:** accepted; unit-tested offline (fake CLI runner, mock-provider module tests). On the emulator the rule is not applied (no internet-facing ALB, CloudWatch alarm support on Floci not verified). Run against real AWS in the 6 Dec drill (next entry). Open item closed on 12 Dec: the alarm that fired is now passed to the triage as context (`Alerts`; `infra-pilot triage <app> --alarm <name>`), and a firing alarm is triaged even when every check passes ([docs/TRIAGE.md](docs/TRIAGE.md)).

### 2026-12-06 · "No running tasks" alarm; missing task data counts as breaching
- **Decision:** the `cloudwatch-alarms` module also alarms when a service runs fewer than `min_running_tasks` (default 1), and that alarm treats missing data as breaching.
- **Why:** the live drill showed a service scaled to zero raises no alarm otherwise: desired equals running (both 0), the gateway answered 429 and timeouts rather than 5xx, and Container Insights stops reporting `RunningTaskCount` when a service has no tasks.
- **Status:** accepted; proven live (alarm → `watch` → triage → `ecs-scale-service` → healed).

### 2026-12-08 · Week 2 model: Qwen2.5-1.5B Instruct, LoRA fine-tuned, chosen by measurement
- **Decision:** serve a LoRA fine-tuned **Qwen2.5-1.5B Instruct** (Apache-2.0) for the finance sentiment task. Qwen2.5-0.5B and Qwen3-1.7B were trained and scored with the same pipeline and lost.
- **Why:** measured on the same 500-item test set (`EVALS.md` §4.8): Qwen2.5-1.5B Q4 0.858 macro F1, Qwen2.5-0.5B Q4 0.815, Qwen3-1.7B Q4 0.773 (0.848 at f16: 4-bit costs Qwen3 7.5 points and Qwen2.5 nothing). Fine-tuning moved the base model from 0.225 to 0.858. Qwen is also the same family as Qwen3-32B on Bedrock, so "small tuned vs large hosted" is a like-for-like comparison, and it is supported by MLX, PEFT and llama.cpp.
- **Alternatives:** Llama 3.x (custom community license and gated download), Gemma (its own terms of use), Phi (smallest size 3.8B, too slow for CPU serving); none measured, rejected on license and size before training. Qwen3-1.7B (newer, better at f16, rejected for its 4-bit loss).
- **Status:** accepted. Limit: one narrow task; on FiQA (different source) DeepSeek V3.2 0.654 and Nova Pro 0.608 beat the tuned model 0.489. Frontier-class references added 8 Dec: Mistral Large 3 (675B) 0.725 and DeepSeek V3.2 0.594 on the main test set (Claude blocked by the Bedrock use-case form). Added 10 Dec: Gemini 3.8 Flash (Google, Gemini API) 0.726 on the main test set and 0.641 on FiQA, at $0.254 per 1,000 requests (thinking tokens billed).
- **Record:** `llmops/results/comparison.md`, `docs/LLMOPS-BLUEPRINT.md`

### 2026-12-08 · Serve 4-bit GGUF with llama.cpp on Fargate CPU, not vLLM on a GPU
- **Decision:** quantise to GGUF Q4_K_M, bake it into a pinned llama.cpp server image (sha256 checked at build), and run it as an ordinary `ecs-service` on Fargate ARM, 2 vCPU / 4 GB, behind a LiteLLM gateway.
- **Why:** the sandbox account's EC2 GPU quota is 0, so a GPU path could not be deployed; a 1.5B model at 4-bit fits in 4 GB and loses no measured quality; Fargate reuses the Week 1 modules, gates and approval unchanged; a baked image makes each model version immutable (rollback = previous task definition). Measured live on the hardened stack: 2.81 req/s per 2-vCPU task at 97% CPU, 0.62 s p50 in AWS (first, unhardened run: 3.27 req/s at 72% CPU); stack $0.189/h.
- **Alternatives:** vLLM or TGI on a GPU instance (no quota; idle GPU cost at low traffic), a SageMaker real-time endpoint (the `sagemaker-endpoint` module exists; GPU quota and higher idle cost), Ollama (less control over the server build), loading the model from S3 at start (mutable, slower cold start).
- **Status:** accepted. The break-even analysis (`llmops/results/cost.md`) shows when a GPU or a hosted model becomes cheaper: at full load $0.019 per 1,000 requests vs Nova Micro $0.002.
- **Record:** `docs/LLMOPS-BLUEPRINT.md`, `llmops/results/live-benchmark-hardened.md`

### 2026-12-08 · Hosted comparison on Amazon Bedrock through the task role (Nova Micro, Nova Pro, Qwen3-32B)
- **Decision:** compare against hosted models on Amazon Bedrock, called by the gateway through its ECS task role, scoped to `bedrock:InvokeModel` and `bedrock:InvokeModelWithResponseStream` on exactly three foundation-model ARNs; the `ecs-service` module refuses `*` actions.
- **Why:** same account, bill and budget alerts as the stack; no API keys to store or rotate; one OpenAI-compatible API (LiteLLM) for local and hosted routes. Nova Micro is the cheapest tier, Nova Pro the quality tier, Qwen3-32B the large model of the same family.
- **Alternatives:** Claude on Bedrock (the account needs Anthropic's one-time use-case form; calls were refused until it is submitted, so Nova Pro is the quality reference meanwhile; the config has the route ready), external APIs with keys (secrets to manage, data leaves the account), `bedrock:*` (rejected in the plan review).
- **Status:** accepted. Measured macro F1: Nova Micro 0.800 (5-shot 0.807), Qwen3-32B 0.754, Nova Pro 0.740; Nova Pro's 25 requests/minute quota shapes its throughput.
- **Record:** `llmops/pipeline/run_hosted.sh`, `docs/plan-reviews/llm-gateway-demo-2026-12-08.md`

### 2026-12-08 · Train on the Mac (MLX), with a SageMaker spot job for parity
- **Decision:** fine-tune on the laptop with MLX (low-stress settings: batch 4, gradient checkpointing, LoRA on the last 8 layers), and keep the same job runnable on SageMaker spot (`launch_sagemaker.py`, PyTorch + PEFT, one L4 GPU, 1-hour cap).
- **Why:** the Mac costs nothing and trains a model in about 8 minutes at ≤ 5.9 GB peak memory; the SageMaker run proves the pipeline is portable to the cloud with the same quality (0.861 vs 0.860 macro F1) in 312 billed seconds on spot (about $0.10).
- **Alternatives:** SageMaker for every run (cost and quota for no quality gain), notebooks (not reviewable or repeatable as one command), full fine-tuning (more memory, risk of memorising 3,000 examples).
- **Status:** accepted.
- **Record:** `llmops/results/train-*.json`, `llmops/results/sagemaker-qwen2.5-1.5b.json`

### 2026-12-08 · Macro F1 as the headline metric; leaked and duplicate items removed
- **Decision:** rank models by macro F1 (accuracy with a 95% Wilson interval and an exact McNemar test are reported too), and have `prepare.py` remove duplicates, conflicting labels and test texts that also appear in training before any model is scored.
- **Why:** 65% of the test set is neutral, so "always neutral" scores 0.654 accuracy but 0.264 macro F1; accuracy would reward ignoring the minority classes. The public dataset had 54 test texts also present in training; left in, they inflate every trained model's score. The label mapping was cross-checked against a second MIT collection (99.95% agreement on 11,931 texts).
- **Alternatives:** accuracy only, the dataset's splits as published, an LLM judge (not needed: every answer is right or wrong).
- **Status:** accepted; the checks are unit-tested (`llmops/pipeline/tests`).
- **Record:** `llmops/data/manifest.json`, `EVALS.md` §4.8

### 2026-12-08 · Dashboard and alarms from AWS-native metrics, not a Prometheus stack
- **Decision:** a new library module `cloudwatch-dashboard` builds the cost/latency dashboard only from metrics AWS already publishes (ALB, ECS Container Insights, Bedrock invocations and tokens) plus benchmark results sent as CloudWatch embedded metric format; cost panels multiply token counts by AWS Price List prices. Alarms stay in `cloudwatch-alarms`, which `infra-pilot watch` already reads.
- **Why:** no extra services to deploy, secure, patch and pay for; no agent or exporter inside the model image; the same metrics drive alarms, triage and the dashboard; one dashboard is within the free tier. The first live apply failed because the module used `flatten()` on metric rows (CloudWatch rejected the body with 396 validation errors); fixed with `concat()` and a `terraform test` that checks the row shape.
- **Alternatives:** Prometheus + Grafana on the stack (two more services to run and secure, Grafana's AGPL license and per-user pricing for Amazon Managed Grafana), Amazon Managed Service for Prometheus (scraper and cost for a two-service stack), LiteLLM's own UI (needs a database, gateway-only view).
- **Status:** accepted; proven live on 8 Dec (re-applied as a +1 plan after the fix).
- **Record:** `modules/aws/cloudwatch-dashboard/`, `llmops/results/dashboard-hardened/`

### 2026-12-11 · Call the Claude Code CLI directly again; one retry layer for every provider
- **Decision:** the default `llm.provider` is `claude-code` (`claude -p` on the subscription, Opus 5.5, effort medium, 6m per call); the SubAPI gateway stays a commented alternative in `infra-pilot.yaml`. Every provider is wrapped by the same bounded retry (`internal/llm/retry.go`): 3 attempts, about 10s then 30s with jitter, on timeouts, HTTP 429/500/502/503/504, overload, rate limits and dropped or refused connections; never after cancellation, other 4xx or unusable output. Each retry is logged and written to the trace (`model.retry`).
- **Why:** during 1-2 h eval runs the gateway returned HTTP 504 "CLI request timed out" repeatedly, and `infra-pilot eval` had no retry on that path. Calling the CLI directly removes a hop and its separate timeout.
- **Alternatives:** keep the gateway and raise its timeout (still a second timeout to keep in step); retry in the pipeline only (did not cover `eval`).
- **Status:** accepted.
- **Record:** this entry; `infra-pilot.yaml` comments.

### 2026-12-11 · ADR-0025 · Context-aware target selection: current platform first, then per component
- **Context:** the target prompt said "one runtime for the whole app" and a tie-break put `aws:serverless-container` first, so the agent sent almost everything to ECS Fargate: a plain static site (one `index.html`) got a VPC, NAT gateway, load balancer and a Fargate task. The requirement is context-aware delivery: the target must follow where and how the app runs today.
- **Decision:** where the app runs today is the strongest signal. The scanner detects the current platform deterministically (`scan.CurrentPlatform`: kind + evidence file paths only, never file text): `compose-server` (a server compose file plus deploy scripts, systemd units, a Caddyfile or docs naming an EC2 host), Kubernetes manifests/Helm, `serverless.yml`, SAM, `vercel.json`, `netlify.toml`, `fly.toml`, App Engine `app.yaml`, `Procfile`, a static site, Dockerfile-only; managed services such as `supabase/` and `trigger.config.*` are listed alongside. The target prompt keeps the app on the equivalent platform (compose server → `compose-host` on `ec2-compose-host`; static → `static` on S3 + CloudFront; Serverless/SAM → `function`; manifests → `kubernetes`; Vercel/Netlify-style web apps → ECS Fargate (ARM64) behind a load balancer and CloudFront), otherwise chooses per component (static front ends → `static`, standard Postgres/MySQL incl. pgvector → RDS, Redis → ElastiCache, jobs → `function`, long-running services → `serverless-container`, Kubernetes only with manifests). The Fargate-first order is replaced by a tie-break that follows the rule order. Code hard-corrects only what must not go wrong: a pure static site always becomes `static` (never a container), and pgvector/PostGIS no longer force a container datastore. Other mismatches (for example ignoring a compose server) are recorded as `warnings` in `target-decision.json` and shown before the spec is drafted.
- **Also:** real-account `providers.tf` sets `allowed_account_ids` from `TF_VAR_aws_account_id` (passed at run time, never committed); a guard rejects invented values in generated Terraform (`example.com`, `changeme`, `TODO`, e-mail addresses); `kms-key` can grant CloudFront decrypt (`allow_cloudfront_decrypt`) so static sites keep SSE-KMS.
- **Alternatives:** App Runner for single web containers (rejected: closed to new customers; `modules/aws/apprunner-service` stays in the library for existing App Runner accounts, but no runtime maps to it); Amplify Hosting (needs a Git connection the agent does not hold); Lambda/OpenNext for Next.js (risky for long streaming routes); a hard rule for every current platform (too rigid: the AI must still be able to explain a move).
- **Status:** accepted. The compose-host source bundle is a documented pre-apply step (`git archive`, upload to the bundle bucket at `var.bundle_key`, `app-deploy` over SSM), not automated yet; static site files are uploaded after apply (`static_sites` output).
- **Record:** `internal/scan/platform.go`, `internal/target/target.go`, `internal/prompts/target.md`, `internal/prompts/generate.md`, `internal/generate/guard.go`, `evals/cases/static-site.yaml`

### 2026-12-11 · Plan-verified false positives for split S3 resources
- **Context:** Trivy's plan scan reports AWS-0086, AWS-0087, AWS-0091, AWS-0093 (public access block) and AWS-0132 (S3 encryption with a customer-managed key) on every bucket from `modules/aws/s3-bucket`, although the module always creates `aws_s3_bucket_public_access_block` with all four settings true and SSE-KMS with the given key: Trivy does not link the separate resources to the bucket. On 11 Dec this was handled with a risk-register entry.
- **Decision:** the Trivy gate re-checks those five IDs, and only those, against the plan JSON (`internal/gates/s3verify.go`). A finding on an `aws_s3_bucket` is marked a verified false positive (not blocking, `verified_false_positive` reason naming the linked resource and the settings checked) only when the same module instance holds, for that bucket, an `aws_s3_bucket_public_access_block` whose four settings are known `true` in the plan, or (AWS-0132) an `aws_s3_bucket_server_side_encryption_configuration` with `sse_algorithm = "aws:kms"` and a `kms_master_key_id` that is known and non-empty, or unknown until apply and configured (through module variables) from a KMS key resource or a KMS module output. The link is the configuration expression `bucket = aws_s3_bucket.<name>.id|.bucket`, an equal known bucket name, or, only when the plan has no configuration for the resource, a module instance with a single bucket. Trivy's resource name (`<name>_<md5(module address)>`) is reproduced to find the bucket; when a name can mean several bucket instances, every one needs the evidence. Missing, unknown or false settings leave the finding exactly as before. Verified false positives skip the risk register and are counted on their own ("accepted (risk register): N · verified false positive: M") in the gate summary, the approval card, the review and the PR comment.
- **Why:** rule 4 (never weaken a gate): the evidence comes from the plan that will be applied, per bucket, so a bucket without a block or with AES256 still blocks; a broad register entry would also accept a real regression in the module.
- **Alternatives:** keep the register entry (accepts real misses too); a custom Trivy/Rego check (Trivy's plan adapter has no cross-resource link); inline bucket arguments (deprecated in AWS provider v4+).
- **Status:** accepted. The 11 Dec register entry stays until the lead narrows it.
- **Record:** `internal/gates/s3verify.go`, `internal/gates/s3verify_test.go`, `internal/gates/testdata/plan-s3-split.json`

### 2026-12-12 · ADR-0026 · CloudWatch instead of Prometheus/Grafana/Loki for Week 3 alert triage
- **Context:** the Week 3 brief asks for an agent that triages alerts. The usual open-source stack is Prometheus (metrics and alert rules) + Alertmanager, Grafana (dashboards) and Loki (logs). infra-pilot's deployments run on AWS (ECS Fargate, Lambda, EKS) and already publish ALB, ECS Container Insights and Lambda metrics and their logs to CloudWatch; the Week 2 dashboard was already built on CloudWatch (entry "Dashboard and alarms from AWS-native metrics", 8 Dec).
- **Decision:** for Week 3, alerts are CloudWatch alarms from the library module `modules/aws/cloudwatch-alarms`, detected by `infra-pilot watch` polling `describe-alarms` read-only (`internal/alerts`); triage evidence and the investigation tools read CloudWatch metrics (`cloudwatch get-metric-statistics`, `internal/triage/evidence.go`) and CloudWatch Logs (`logs tail`, `logs filter-log-events`, `internal/triage/tools.go`). No Prometheus, Grafana or Loki is deployed.
- **Why:** (1) no extra services to deploy, patch, secure and pay for, and no exporter or agent inside the application images; (2) the signals already exist for every supported AWS runtime, so a new app gets alarms from one module call; (3) access is IAM, read-only actions only, and the same allowlist the triage tools enforce in code; (4) the alarm, the evidence and the dashboard read the same numbers, so what fired is what the AI sees; (5) cost stays at per-alarm and per-GB prices inside a small sandbox budget instead of always-on servers.
- **Trade-offs accepted (honest):** AWS lock-in: the alarms, metrics and log queries do not carry over to Google Cloud or on-premises (GCP deployments have no alarm source in `watch` yet). Slower detection: standard metrics are 1-minute (Container Insights and some ALB metrics arrive with delay), an alarm needs its evaluation periods, and `watch` adds its poll interval, so detection is minutes, not seconds. Weaker query language: CloudWatch metric math and Logs Insights are less expressive than PromQL/LogQL (no ad-hoc high-cardinality labels; custom application metrics need EMF or `PutMetricData`). Cost grows with scale: Logs ingestion and Logs Insights are billed per GB and Container Insights per metric, which at high volume can exceed a self-run Loki/Prometheus. Local emulator: CloudWatch alarm support on Floci was not verified, so alert-to-triage is proven only on real AWS (6 Dec drill) and in unit tests with a fake CLI. Kubernetes: EKS deployments need Container Insights for the same signals; a cluster that already runs Prometheus is not read.
- **Alternatives:** self-hosted Prometheus + Alertmanager + Grafana + Loki on the stack (four more services to run and secure; Grafana and Loki are AGPL); Amazon Managed Service for Prometheus + Amazon Managed Grafana (managed, PromQL, but a scraper/collector per cluster, per-user Grafana pricing, and a second source of truth for a two-service stack); an OpenTelemetry collector exporting to both (most portable; more moving parts than Week 3 needs).
- **Revisit when:** a non-AWS target needs alerting, the number of services or metric cardinality grows past what alarms per service handle well, or SLO burn-rate alerts are required. The triage side would not change: `watch` only needs "which alarm fired, for which app and service", so an Alertmanager webhook or AMP alert could feed the same triage and approval gate.
- **Status:** accepted.
- **Record:** `modules/aws/cloudwatch-alarms/`, `modules/aws/cloudwatch-dashboard/`, `internal/alerts/`, `internal/triage/evidence.go`, `internal/triage/tools.go`

### 2026-12-12 · ADR-0027 · Delegation scoped and time-boxed; guardrails as enforced templates
- **Context:** security finding M-12: delegated approval (`INFRA_PILOT_DELEGATED_APPROVAL` + `approval.delegated_real_cloud_apps`) had no expiry or scope. The owner wants to keep delegating planned live tests. The Week 3 brief also asks for runbook and guardrail templates as a reusable asset; until now the limits lived in Go constants and runbook files.
- **Decision:** (1) A delegation needs a grant in `approval.delegations` with explicit apps, environments and actions, mandatory `granted_at`/`expires_at` (at most `delegation.max_hours`, 24h, hard ceiling 72h); the variable becomes `<app>|<expires_at>|<reason>`; prod is never delegated; the record is `method: delegated` with `delegation.{delegator, reason, scope, expires_at, grant_id}` and never counts as a human approval; revocation is deleting the grant or `revoked: true`; the old list is refused. The `auto-runbook` path (safe runbooks in dev) needs the same kind of grant. Emulator targets keep variable-only delegation, still with an expiry and never for prod. (2) `templates/approval-policy.yaml` (tiers, typed yes, delegation rules) and `templates/guardrails.yaml` (action allowlist and bounds, blast radius, rate limit and cooldown, environments, risk tiers, rollback, hard stop, read-only tools, redaction samples) are loaded and enforced; their built-in defaults equal the files and the limits enforced before (tested). Every runbook declares a rollback. `infra-pilot runbooks validate` and `runbooks preview` (dry run) were added.
- **Why:** an unattended approval must be as narrow and short-lived as the test it serves, and a reusable guardrail file is only an asset if the tool refuses to run outside it.
- **Alternatives:** remove delegation (rejected by the owner: live tests need it); an expiry in the variable only (still no scope, and the process that sets it could choose any expiry); guardrails as documentation only (not enforced, so not a control).
- **Status:** accepted; closes M-12.
- **Record:** `internal/approval/delegation.go`, `internal/guardrails/`, `templates/`, [docs/GUARDRAILS.md](docs/GUARDRAILS.md)
