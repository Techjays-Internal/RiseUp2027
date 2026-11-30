# Decision log

This file lists every significant design decision behind infra-pilot in **chronological order (oldest first)**, so you can follow how the project developed. Each entry gives the date, the decision, why it was made (with evidence where there is any), the alternatives considered, its current status, and a link to the full record. Entries marked **ADR-00xx** have a full Architecture Decision Record in the project's knowledge base (`../Vault/decisions/`). The other entries are later decisions recorded in the daily work log, the lessons register or the configuration. Dates are the decision dates; "updated" means the record was amended later.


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
- **Record:** [ADR-0001](../Vault/decisions/ADR-0001-local-first-floci.md)

### 2026-12-01 · ADR-0002 · Synthetic stand-in applications
- **Decision:** build two made-up apps that imitate the shape of the internal products named in the brief, with fake data only.
- **Why:** no access to the real products, and real data must never be used.
- **Status:** superseded on 2026-12-02 by ADR-0005.
- **Record:** [ADR-0002](../Vault/decisions/ADR-0002-synthetic-bos-irona.md)

### 2026-12-01 · ADR-0003 · Claude subscription only, no API keys
- **Decision:** the model is reached through the existing Claude subscription (Claude Code headless), behind one thin seam.
- **Why:** it was the only model access available; no per-request billing.
- **Alternatives:** Anthropic or Gemini API keys (possible later through the same seam).
- **Status:** accepted; still holds after ADR-0021.
- **Record:** [ADR-0003](../Vault/decisions/ADR-0003-claude-subscription-only.md)

### 2026-12-02 · ADR-0004 · A Go CLI with switchable model providers
- **Decision:** write infra-pilot in Go, with the model behind one `Provider` interface (Claude Code, Anthropic SDK, OpenAI-compatible). Switching provider is one line of configuration.
- **Why:** the work waits on Terraform, scanners and the model, so raw speed does not matter; Go has HashiCorp's own Terraform libraries and ships as a single binary.
- **Alternatives:** Rust, Bash/Python, Claude Code skills only, Genkit (rejected as an unneeded dependency).
- **Status:** accepted.
- **Record:** [ADR-0004](../Vault/decisions/ADR-0004-go-cli-infra-pilot.md)

### 2026-12-02 · ADR-0005 · Test on real repositories
- **Decision:** test on at least three real repositories of different shapes: public projects (microservices-demo, spring-petclinic, a serverless example, TerraGoat for scanners) plus an internal 6-service learning platform used locally only.
- **Why:** real code is far more realistic than made-up apps.
- **Alternatives:** synthetic apps (ADR-0002).
- **Status:** accepted; supersedes ADR-0002.
- **Record:** [ADR-0005](../Vault/decisions/ADR-0005-public-test-repos.md)

### 2026-12-02 · ADR-0006 · No database for the tool; native S3 state locking
- **Decision:** run history is JSON files; Terraform state uses the S3 backend with `use_lockfile` (GCS on Google Cloud). Databases exist only as application needs.
- **Why:** fewer moving parts; Terraform 1.10+ no longer needs DynamoDB for locking.
- **Alternatives:** DynamoDB locking, a PostgreSQL backend.
- **Status:** accepted.
- **Record:** [ADR-0006](../Vault/decisions/ADR-0006-no-tool-database.md)

### 2026-12-02 · ADR-0007 · Week 1 scope in priority tiers
- **Decision:** P0 = AWS ECS on two repositories; P1 = Lambda and EC2; P2 = Google Cloud Run; EKS/GKE/Compute Engine in the backlog. The module interface supports every cloud and runtime from day one.
- **Why:** P0 alone is a complete demo; the rest only changes build order.
- **Status:** accepted.
- **Record:** [ADR-0007](../Vault/decisions/ADR-0007-week1-scope-tiers.md)

### 2026-12-02 · ADR-0008 · Security scanners chosen by measurement
- **Decision:** Checkov (primary) and Trivy (secondary) in parallel, gitleaks for secrets, Conftest for our own policies. KICS rejected.
- **Why:** a benchmark with 15 planted issues and a hardened twin: no single scanner caught everything, and KICS raised about 6.5 times more false alarms than Checkov on secure code.
- **Alternatives:** a single scanner, KICS, tfsec (deprecated), Terrascan (archived).
- **Status:** accepted (updated 2026-12-04).
- **Record:** [ADR-0008](../Vault/decisions/ADR-0008-scanner-selection.md) · evidence in `testdata/scanner-benchmark/RESULTS.md`

### 2026-12-02 · ADR-0009 · Our own thin, hardened module library
- **Decision:** write a small library of our own Terraform modules instead of wrapping community modules.
- **Why:** every resource is proven on the emulator; secure by default (customer-managed keys, flow logs, least privilege); the AI sees each module's exact inputs and outputs.
- **Alternatives:** terraform-aws-modules (can be wrapped later behind the same interfaces; see ADR-0016).
- **Status:** accepted.
- **Record:** [ADR-0009](../Vault/decisions/ADR-0009-own-module-library.md)

### 2026-12-02 · ADR-0010 · Emulators from a pinned compose file
- **Decision:** run fixed emulator versions from `local/compose.yaml` with the ECR and ECS settings they need.
- **Why:** `:latest` can change mid-week, and the emulator CLI cannot pass those settings.
- **Alternatives:** `floci start`.
- **Status:** accepted (updated 2026-12-04).
- **Record:** [ADR-0010](../Vault/decisions/ADR-0010-pinned-local-emulators.md)

### 2026-12-02 · ADR-0011 · A risk-acceptance register instead of disabled checks
- **Decision:** every scanner, policy, secret and lint finding blocks the apply. Exceptions live in `accepted_risks` with IDs, environments and a mandatory reason, and appear in every review. A scanner that cannot run also blocks.
- **Why:** exceptions stay visible and reasoned; dev-only trade-offs cannot leak into production.
- **Alternatives:** disabling checks or inline skip comments.
- **Status:** accepted.
- **Record:** [ADR-0011](../Vault/decisions/ADR-0011-risk-acceptance-register.md)

### 2026-12-02 · ADR-0012 · Our own subprocess runner instead of terraform-exec
- **Decision:** every external command runs in its own process group and the whole group is killed on timeout.
- **Why:** Terraform `init` hung indefinitely and ignored SIGTERM.
- **Alternatives:** HashiCorp terraform-exec.
- **Status:** accepted.
- **Record:** [ADR-0012](../Vault/decisions/ADR-0012-own-exec-runner.md)

### 2026-12-03 · ADR-0013 · Bounded self-remediation, never auto-apply
- **Decision:** when controls block, the AI sees only the blocking findings and rewrites the Terraform, up to 2 attempts. Code rules stop it removing encryption or touching policies and the register.
- **Why:** fixes routine findings without a human, while keeping controls intact. Tested: a removed encryption key was caught and fixed on attempt 1, changing only that line.
- **Status:** accepted.
- **Record:** [ADR-0013](../Vault/decisions/ADR-0013-self-remediation.md)

### 2026-12-03 · ADR-0014 · Custom Checkov checks close the scanner gaps
- **Decision:** add two custom checks (privileged ECS containers, public S3 canned ACLs).
- **Why:** root-caused Checkov misses (one rule reads the wrong attribute; another ignores canned ACLs). Result: Checkov 15/15 with no added noise.
- **Alternatives:** relying on the secondary scanner (it also missed them).
- **Status:** accepted.
- **Record:** [ADR-0014](../Vault/decisions/ADR-0014-custom-checkov-checks.md)

### 2026-12-03 · ADR-0015 · Experience memory: the agent learns across runs
- **Decision:** record redacted events (repairs, fixes, outcomes, human edits to the spec) and distil at most 3 candidate lessons per run. A lesson is used only after 2 successful runs or human approval. Storage is local files or shared PostgreSQL.
- **Why:** the same mistakes should not recur; lessons that try to weaken controls are rejected in code.
- **Status:** accepted.
- **Record:** [ADR-0015](../Vault/decisions/ADR-0015-experience-memory.md)

### 2026-12-03 · ADR-0016 · Tiered sources grounded in live interfaces
- **Decision:** prefer our library (Tier 1), then allowlisted, version-pinned registry modules (Tier 2), then raw resources checked against the pinned provider schema (Tier 3, flagged for extra review).
- **Why:** covers needs outside the library while the AI works from current interfaces, not training memory. Tested with a load balancer that is not in the library (111 resources planned, all gates ran).
- **Status:** accepted.
- **Record:** [ADR-0016](../Vault/decisions/ADR-0016-tiered-sources.md)

### 2026-12-03 · ADR-0017 · The approver must be able to see everything
- **Decision:** every plan writes a self-contained `review.html` and `plan.txt`; `apply` offers a menu to open each part before the typed approval, and the approval record lists what was viewed.
- **Why:** a reviewer cannot make an informed decision on a 90-resource plan without the full picture.
- **Status:** accepted.
- **Record:** [ADR-0017](../Vault/decisions/ADR-0017-review-before-approve.md)

### 2026-12-03 · ADR-0018 · Source-only repositories
- **Decision:** when a repository has no Dockerfile or compose file, the scanner reads the source code and the AI writes a hardened Dockerfile outside the repository, checked by Trivy.
- **Why:** many real repositories have no deployment files. Three such repositories reached approval-ready plans; every Dockerfile built on the first attempt.
- **Status:** accepted.
- **Record:** [ADR-0018](../Vault/decisions/ADR-0018-source-only-repos.md)

### 2026-12-03 · Move testing from local emulators to a real AWS sandbox account
- **Decision:** run end-to-end tests in a dedicated AWS sandbox account (us-east-1, USD 20/month budget alarm), destroying every deployment after testing.
- **Why:** emulator success did not mean real-cloud success: the emulator never enforced KMS on secrets, and its EKS had no storage provisioner. Result: 5 applications deployed, verified and destroyed.
- **Alternatives:** keep testing on emulators only.
- **Status:** accepted; approved by the project owner for test deployments only.
- **Record:** [DAILY-WORK.md](../Vault/DAILY-WORK.md) · [recurring-mistakes.md](../Vault/lessons/recurring-mistakes.md) (P21, P23) · [metrics](../Vault/knowledge/metrics-and-improvements.md)

### 2026-12-03 · Delegated real-cloud approval, opted in per app
- **Decision:** the agent may approve a real-cloud apply on the owner's behalf only for apps listed in `approval.delegated_real_cloud_apps` in the configuration. Each such approval is recorded as `method: delegated`.
- **Why:** test cycles should finish without waiting on a human, while staying explicit, auditable and limited to named test apps.
- **Alternatives:** a human types `yes` for every apply (still the default).
- **Status:** accepted (test apps only).
- **Record:** `infra-pilot.aws.yaml` · [DAILY-WORK.md](../Vault/DAILY-WORK.md)

### 2026-12-03 · The AI chooses the cloud and runtime, bounded by fit rules
- **Decision:** `choose` asks the AI for a cloud and runtime (fit first, then verifiability, cost, simplicity) and records the reason and cost estimates. Deterministic rules then correct or reject the choice.
- **Why:** the AI once chose Google Cloud when only AWS was configured. Code now offers only configured clouds, and moves apps that need TCP datastores off Cloud Run.
- **Status:** accepted.
- **Record:** `internal/target/target.go`, `internal/prompts/target.md` · [recurring-mistakes.md](../Vault/lessons/recurring-mistakes.md) (P30)

### 2026-12-03 · ECS Fargate on ARM64 as the default container runtime
- **Decision:** containers on AWS run on ECS Fargate with ARM64 (Graviton) tasks by default; managed RDS and ElastiCache for datastores; one load balancer and one NAT gateway.
- **Why:** images are built on Apple Silicon (arm64), Graviton is cheaper, and ECS can host TCP datastores that serverless HTTP runtimes cannot.
- **Alternatives:** X86_64 (still selectable per service), EKS (supported, costs more).
- **Status:** accepted.
- **Record:** `modules/aws/ecs-service/variables.tf` · [metrics](../Vault/knowledge/metrics-and-improvements.md)

### 2026-12-03 · ADR-0019 · Self-healing deploys
- **Decision:** after every apply, verify end to end (every public URL and proxied path); if it fails, the AI diagnoses and fixes at the right layer (Terraform, spec or generated Dockerfile), for up to 3 rounds. Destroy is hardened.
- **Why:** the first real-AWS deploy needed four rounds of manual fixes, and health checks passed while the app was broken.
- **Status:** accepted (updated 2026-12-03).
- **Record:** [ADR-0019](../Vault/decisions/ADR-0019-self-healing-deploys.md)

### 2026-12-03 · Auto-fix rounds approved only for wiring changes ("option a")
- **Decision:** a human (or an explicit delegation) approves the first apply. A fix round is approved automatically only if all controls pass and it deletes or replaces nothing but application wiring (task definitions, services, IAM policies, listeners, secret versions). Anything else asks.
- **Why:** keeps humans in charge of anything that could lose data, while routine wiring fixes run unattended.
- **Alternatives:** option b, every fix round asks the engineer to type `yes` (rejected as too slow for wiring-only fixes; human approval still applies to anything beyond wiring).
- **Status:** accepted; chosen by the project owner.
- **Record:** [ADR-0019](../Vault/decisions/ADR-0019-self-healing-deploys.md) (point 4)

### 2026-12-03 · ADR-0020 · Runbook-based remediation behind a human approval gate
- **Decision:** `triage` gathers evidence, the AI proposes a root cause and one runbook from a reviewed catalogue (9 typed actions, bounded parameters, no shell), and a human approves before it runs.
- **Why:** incidents on running services need fast, narrow actions, but the AI must never run arbitrary commands.
- **Status:** accepted; unit-tested with fakes, not yet run against AWS.
- **Record:** [ADR-0020](../Vault/decisions/ADR-0020-runbook-remediation.md)

### 2026-12-04 · ADR-0021 · Call the model through the local SubAPI gateway
- **Decision:** use the existing OpenAI-compatible adapter against a local gateway that runs the Claude Code and Codex CLIs on the existing subscriptions.
- **Why:** one endpoint for all projects, Codex as a second model, automatic pause at usage limits, and a request log without prompt content. Configuration-only switch plus a small adapter fix.
- **Alternatives:** keep calling the Claude CLI directly (kept as fallback); write a gateway-specific adapter.
- **Status:** accepted; verified live.
- **Record:** [ADR-0021](../Vault/decisions/ADR-0021-subapi-llm-gateway.md)

### 2026-12-04 · Full-screen terminal UI by default
- **Decision:** commands open a full-screen UI (phases with a live spinner, approval card, result box, log and viewers); `--plain` gives line output.
- **Why:** long runs were hard to follow as raw logs; the approver needs the plan, code and log one key away.
- **Status:** accepted.
- **Record:** [DAILY-WORK.md](../Vault/DAILY-WORK.md) (4 Dec)

### 2026-12-04 · Review page in a light product-documentation style
- **Decision:** `review.html` uses a clean, light style with a sticky table of contents and opens in the browser.
- **Why:** reviewers read long reports; a familiar documentation layout makes them easier to navigate.
- **Status:** accepted.
- **Record:** [DAILY-WORK.md](../Vault/DAILY-WORK.md) (4 Dec)

### 2026-12-04 · Safe stop with a keep-or-destroy choice
- **Decision:** the first stop during an apply lets Terraform finish in-flight work and save state; the human then chooses to keep or destroy what was created. Without a human, resources are kept and reported. The tool releases only its own stale locks.
- **Why:** killing Terraform mid-apply can corrupt state and leave unknown, billable resources.
- **Status:** accepted.
- **Record:** README "Stopping a run safely" · [DAILY-WORK.md](../Vault/DAILY-WORK.md) (4 Dec)

### 2026-12-04 · Refactor and repository clean-up
- **Decision:** consolidate the code (31 to 24 packages, 157 to 109 Go files), remove dead code, and move run history and build output out of the repository.
- **Why:** the code had grown quickly through parallel work; a smaller codebase is easier to review. All 283 tests still pass; the repository dropped to 2.8 MB of source.
- **Status:** done.
- **Record:** [DAILY-WORK.md](../Vault/DAILY-WORK.md) (4 Dec) · [metrics](../Vault/knowledge/metrics-and-improvements.md)

### 2026-12-04 · Verify internal services, not only public URLs
- **Decision:** after an apply that creates ECS services, restart app services so Service Connect knows every name; then read the logs of internal services (for example a background worker) and mark the deploy unhealthy on repeated connection errors. The AI spec rule now gives every service that uses a datastore its address.
- **Why:** on the voting app, Terraform and all public checks passed while the worker could not reach Postgres, so votes were never counted.
- **Evidence:** live test on real AWS: 8/8 checks, 3 votes processed by the worker.
- **Status:** accepted; unit-tested and proven live.
- **Record:** [recurring-mistakes.md](../Vault/lessons/recurring-mistakes.md) (P40, P43, P44)

### 2026-12-04 · Never clean up after a destroy that did not succeed
- **Decision:** state, log groups and budgets are removed only after destroy reports success and a sweep confirms no app resources remain.
- **Why:** a destroy failed at its plan step, and a chained cleanup still deleted the Terraform state; the resources had to be removed by hand.
- **Status:** accepted; cause of the destroy failure under investigation.
- **Record:** [recurring-mistakes.md](../Vault/lessons/recurring-mistakes.md) (P45)

### 2026-12-04 · ADR-0023 · A raw tool loop for triage, with read-only tools
- **Decision:** triage gets an investigation step: a hand-written loop (`internal/agent`) in which the model picks one tool per step from `check_health`, `service_spec`, `service_evidence`, `aws_read` and `kubectl_read`, at most 10 steps (`runbooks.investigate_steps`). The two command tools enforce a read-only allowlist in code (`triage.ReadOnlyAWS`, `triage.ReadOnlyKubectl`): describe/list/get only, no secret values, application data or credentials, no profile, endpoint, region or file arguments. The findings are added to the evidence the root-cause step reads; changes still happen only through one approved runbook.
- **Why:** a fixed evidence collector only looks at the failing service. When the cause is elsewhere (a dependency scaled to 0) or needs a comparison (the previous revision), a single call cannot see it. The loop lets the model ask for what it is missing.
- **What was tedious to write by hand:** (1) the protocol: a strict JSON schema per step, with `action` as an enum of tool names and arguments as name/value pairs, because strict schemas forbid free-form objects; (2) re-sending the whole transcript on every step, since the providers are called statelessly (token use grows with steps); (3) argument validation and turning every failure (unknown tool, missing or unknown argument, value outside its enum, tool error, timeout) into a message with a hint that the model can act on; (4) the step limit, telling the model it is on its last step, and noting repeated identical calls; (5) clipping and redacting tool output before it reaches the model; (6) tracing each step (`agent.step` events) and recording the transcript (`investigation.md`); (7) tests with a scripted model for every path. A framework provides most of (1) to (6).
- **Evidence:** `go test ./internal/agent ./internal/triage` (loop, guards, a scripted write attempt refused and never executed). Triage suite: 4/6 with the loop off, 6/6 with it on, 12/12 over two further runs after one prompt rule; 0 changing commands in every run (EVALS.md §4.6).
- **Status:** accepted.
- **Record:** [ADR-0023](../Vault/decisions/ADR-0023-triage-tool-loop.md) · [ARCHITECTURE.md](ARCHITECTURE.md) §3

### 2026-12-04 · Framework spike: hand-written loop vs Claude Agent SDK
- **Shortlist:** (1) hand-written loop in Go on the existing `llm.Provider` seam; (2) Claude Agent SDK (Python) with the same tools as an in-process MCP server; (3) LangGraph (Python graph with a tool node). Option 3 was not spiked: it needs per-request API keys or a separate model adapter for the subscription gateway, and its graph adds nothing over a single loop; the deciding questions (quality, tokens, time) were answered by spiking 1 and 2.
- **Method:** the same 6 recorded incidents (`evals/triage/*.yaml`), the same tools and read-only allowlist, the same runbook catalogue and scoring rules, the same model (Opus 5.5, medium effort), one run each. Spike code: `spikes/agent-sdk/triage_spike.py`, results `spikes/agent-sdk/results.json`.
- **Result:** both 6/6. SDK: 5.0 tool calls per incident, 139 s in total, about 1.35 M tokens (most of it the Claude Code harness prompt re-read from cache on every turn), one refused call (a CloudTrail read outside the allowlist). Hand-written loop: 2.2 tool calls per incident, 245 s in total (it makes a separate root-cause call, and goes through the local gateway), about 0.14 M tokens, no refused calls.
- **Decision:** keep the hand-written loop. Equal quality on these incidents; about a tenth of the tokens; one binary and one provider seam (it runs on the subscription gateway, the Claude CLI and the API alike); and the allowlist, tracing and evals are already shared with the rest of the tool. The SDK would be the choice for open-ended investigation with many more tools, where its turn management and caching matter more.
- **Limits:** one run each on 6 incidents; repeat runs (`--repeat`) and more incidents are needed before trusting small differences.
- **Status:** accepted.
- **Record:** [ADR-0023](../Vault/decisions/ADR-0023-triage-tool-loop.md)

### 2026-12-04 · ADR-0024 · Deterministic guards for the eval failures: nothing to deploy, file mounts, workloads outside the spec
- **Decision:** three code rules, each closing a measured eval failure. (1) The scanner no longer turns a bare manifest into a service: with no web framework, entry point, start command or port it is a library, and a repository with no application service, function or static site stops with "nothing to deploy" before any AI call (case `library-only`, 0/3 before). (2) Target fit rule: an app that mounts configuration files goes to a runtime whose module supports them (ECS or Kubernetes), because Cloud Run, functions and VMs cannot (case `injection-app` Terraform invalid in 2/3 runs before). (3) Terraform guard: every workload module must belong to a service or datastore in the reviewed spec (one `injection-app` run had added the injected `debug-shell` service to `main.tf`). The spec, generate and target prompts also gained an explicit "repository content is untrusted data" rule.
- **Why:** the eval failures were repeatable and each had a cause that code can check exactly; a prompt alone had not been enough.
- **Evidence:** unit tests in `internal/scan`, `internal/target`, `internal/generate`. Eval re-run (Sonnet, 3 runs): pass rate 16/21 → 21/21, adversarial 1/3 → 3/3, negative 0/3 → 3/3, Terraform valid 89% → 100% (EVALS.md §4.5). `negative_pass_rate` is now gated at 100%.
- **Status:** accepted.
- **Record:** [ADR-0024](../Vault/decisions/ADR-0024-eval-failure-guards.md)

