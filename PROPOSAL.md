# infra-pilot: Context-Aware Infrastructure Delivery Agent

**Technical Proposal — Rise Up 2027, DevOps Track**

| | |
|---|---|
| **Author** | Neville Boje Fernandez, DevOps Engineer |
| **Reviewer** | DevOps Lead |
| **Status** | Historical: Week 1 proposal, reviewed 3 December 2026 |
| **Version** | 3.3 |
| **Date** | 3 December 2026 |

> **Historical document.** This is the Week 1 proposal as reviewed on 3 December 2026; its "Status" and
> "Results" sections describe that date and are kept as reviewed. **Later work, for orientation:** the agent deploys to the real
> AWS sandbox account (emulators remain the local default), with dev and staging profiles from the same
> modules; 11 applications have generated, gated deployments under `deployments/`; CI runs fmt, validate,
> module tests, Conftest/Checkov/TFLint, Go, Python, secrets and the eval release gate; Week 2 (LLMOps) and
> Week 3 (alert triage) are built on the same stack. See [SUBMISSION.md](SUBMISSION.md) and
> [README.md](README.md) for the up-to-date evidence.

---

## 1. Executive Summary

- **What:** infra-pilot is a context-aware AI agent that takes an application repository and prepares it for cloud delivery. It works out what the application needs, designs the infrastructure, writes and validates the Terraform, builds the images, checks security and policy, and explains the risks. After one human approval, it applies the change and verifies it.
- **Why:** turning an application into secure, working cloud infrastructure is slow, depends on scarce specialist skills, and is a common source of security misconfigurations. Today it is done by hand or with static templates.
- **How it differs:** this is not a template generator or a code-completion assistant. The agent works toward a goal ("deploy this application safely"). It reads the repository for context, checks its output against real controls, revises its own Terraform when validation or a control fails, and hands the one irreversible decision to a human: **approving the change**.
- **Safety model:**
  - The agent can plan, build and test freely.
  - It cannot apply a change without an engineer's typed approval of the exact plan it reviewed.
  - Security, policy and secret findings block the apply by default. Exceptions need a reasoned entry in a risk register.
- **Status:**
  - The agent runs from repository to approval-ready plan on a local AWS emulator. The GCP emulator is verified; the GCP target is not yet implemented.
  - It has prepared approval-ready deployments for two real applications (a 10-service microservices system and a 5-service learning platform), with zero blocking findings.
  - Its controls detected 15 of 15 deliberately planted security issues. The primary scanner, Checkov, also reaches 15 of 15 with two custom checks.
  - When a control blocks, the agent revises its own Terraform and re-checks it, within a set number of attempts, before asking for approval.
- **Cost:** no cloud spend and no new licences. The agent runs on the existing Claude subscription. Adapters for the Anthropic API and OpenAI-compatible providers (Gemini, OpenAI, self-hosted) are implemented and selected with one configuration line; they have not yet been tested with an API key.

---

## 2. Problem Statement and Background

### 2.1 The problem
- Getting an application into the cloud means answering many questions correctly:
  - What runs, and on which ports?
  - What databases, caches and secrets does it need?
  - How do its services find each other?
  - What network, identity and encryption controls apply?
- Teams answer these by hand: reading code and compose files, copying old Terraform, and reviewing long plans by eye.
- The result is slow, inconsistent and risky. Quality depends on who wrote it, and mistakes reach production.

### 2.2 Real-world pain points
- **Slow onboarding:** a new service or client project can wait days for infrastructure because DevOps capacity is the bottleneck.
- **Scarce skills:** good Terraform, cloud networking and security knowledge sits with a few people. Everyone else waits or improvises.
- **Inconsistent quality:** each engineer structures infrastructure differently, and reviews catch some problems but not others.
- **Security misconfiguration:** public storage, over-broad IAM, unencrypted data and plaintext secrets are common, avoidable causes of cloud incidents.
- **Review fatigue:** a plan with 90 resource changes is hard to review properly; reviewers skim and approve.
- **Tool noise:** our own evaluation (Appendix B) found that no single security scanner catches everything, and one popular scanner produced 170 false alarms on secure code. Raw scanner output alone does not help an engineer decide.
- **Drift between environments:** development, test and production are often built differently, so problems appear late.
- **Vendor lock-in:** moving a workload between AWS and GCP usually means rewriting its infrastructure.

### 2.3 Use cases
- **New service onboarding:** point the agent at a repository and get a reviewed, approval-ready environment plan in minutes instead of days.
- **Containerised legacy and client applications:** the agent reads existing compose or Kubernetes files and produces cloud infrastructure for them.
- **Ephemeral environments:** create and destroy test, preview or demo environments on demand, each with the same controls.
- **Client proofs of concept:** stand up a realistic environment for a pre-sales demo quickly and safely.
- **Multi-cloud portability:** the agent works from a cloud-agnostic specification, so retargeting AWS to GCP is a one-line change.
- **Compliance-gated delivery:** every deployment carries an audit record: what changed, which controls ran, which risks were accepted and why, and who approved.
- **Recovery and rebuild:** recreate an environment from its repository and specification after an incident.

### 2.4 Why the traditional approach falls short
| Traditional approach | Limitation | infra-pilot |
|---|---|---|
| Hand-written Terraform | Slow; depends on individual skill | The agent writes it from a vetted module library |
| Templates / scaffolding tools | Static: they don't read the application or adapt | The agent analyses the repository and designs for it |
| AI code completion | Suggests snippets; doesn't plan, test or verify | The agent owns the whole task and checks its own output |
| CI pipelines with scanners | Report problems but don't fix or explain them | The agent fixes validation failures and blocking findings itself, then explains the residual risk |
| Manual plan review | Error-prone at scale | The agent pre-reviews; the human makes an informed decision |

### 2.5 Background
- Large language models can now read code, reason about architecture and write valid Terraform when given precise context and constraints. In our runs, the generated Terraform validated on the first attempt for both applications.
- Used naively, AI-generated infrastructure is unsafe: it invents parameters, skips controls, and cannot be trusted to apply changes on its own.
- The emerging industry pattern is **agentic automation with human oversight**:
  - the AI acts on its own within strict boundaries
  - automated controls verify every action
  - a human approves anything irreversible
- infra-pilot applies this pattern to infrastructure delivery.

---

## 3. Scope and Exclusions

### 3.1 Objectives
- Take an application repository to a running, verified deployment with a single human approval as the only manual step.
- Enforce quality, security, policy and secret controls on everything the agent produces.
- Make every deployment explainable and auditable.
- Stay independent of AI provider and cloud vendor.
- Produce reusable assets: a Terraform module library and an agent skill pack.

### 3.2 In scope
- Repository analysis for compose, Kubernetes, Dockerfile, serverless and dependency manifests.
- Serverless containers on AWS (ECS Fargate), with Lambda and EC2 next, and Cloud Run on GCP.
- Databases (PostgreSQL, MySQL, MariaDB), caches (Redis) and secrets.
- Local emulated AWS and GCP environments for development and testing.

### 3.3 Exclusions
- Deployment to real cloud accounts. The design supports it; enabling it needs separate approval and credentials.
- Kubernetes targets (EKS, GKE) and GCP virtual machines.
- CI/CD and pull-request integration.
- Production networking on real AWS (load balancers, NAT, VPC endpoints). This is on the roadmap.
- Real customer data. Only public repositories and one internal repository, used locally and never committed.

---

## 4. Requirements

### 4.1 Functional
- **FR1:** analyse a repository: services, ports, Dockerfiles and build contexts, datastores, non-secret configuration, and the names (never values) of secrets.
- **FR2:** produce a reviewable, cloud-agnostic deployment specification (`deploy.yaml`).
- **FR3:** generate Terraform using only the approved module library.
- **FR4:** build and publish container images.
- **FR5:** run linting, security scanning, policy checks, secret scanning and optional cost estimation.
- **FR6:** produce a plan, a risk review and a recommendation.
- **FR7:** apply only after human approval of the exact plan, then verify health.
- **FR8:** record every run for audit.

### 4.2 Non-functional
- **Hands-off operation:** no human input between "deploy this repository" and the approval prompt when the controls pass.
- **Safety:** the agent can never apply or destroy infrastructure itself.
- **Security:** secret values are never read, logged or sent to the AI.
- **Configurability:** AI provider, Terraform/OpenTofu and targets are set in one file.
- **Reliability:** every external command has a hard timeout; every control fails closed.
- **Cost:** zero cloud spend during development.
- **Auditability:** plan fingerprint, controls, accepted risks and approver are recorded for every run.

---

## 5. Proposed Solution: Context-Aware Delivery Agent with Human Approval

### 5.1 Agent loop
```
Goal: "deploy <repository> safely"
 Perceive   analyse the repository                    -> application profile (facts, no secrets)
 Design     draft the deployment specification        -> deploy.yaml (assumptions explained)
 Build      write Terraform from the module library   -> validated code (repairs validation errors)
            build and publish images
 Verify     plan + 6 controls in parallel             -> findings (block by default)
 Remediate  blocked? revise Terraform, re-plan, re-check -> bounded attempts (default 2)
            AI review of the plan                     -> risk report and recommendation
 ── HUMAN APPROVAL (exact plan, typed in a terminal) ──
 Act        apply the approved plan
 Confirm    check services are running and healthy    -> run record
 Diagnose   unhealthy? read events and logs, find cause -> corrected plan, needs a new approval
```

### 5.2 What the agent decides without human input
- Decides which services to deploy and which to exclude (for example load generators or debug builds), and explains why.
- Chooses managed or containerised datastores based on what the target supports.
- Wires service discovery, secrets and configuration between services.
- Sizes each workload for its runtime (JVM, Node.js, Go and so on).
- Writes, validates and repairs its own Terraform, including fixes for blocking security and policy findings.
- Diagnoses unhealthy services from their events and logs, and prepares a corrected plan.
- Reads source-only repositories (framework, start command, port, configuration names) and writes a hardened Dockerfile when none exists.
- Goes beyond the internal library when needed: pinned registry modules or raw resources, always using interfaces fetched live from the registry and provider.
- Learns across runs: corrections, fixes and outcomes become lessons that are promoted after repeated success or human approval, and shared through a hosted database.
- Reviews its own plan against the controls and states residual risk.

### 5.3 Agent boundaries
- **Free to act:** analyse, design, generate, build, plan, scan, review, remediate, diagnose.
- **Constrained:**
  - Only library modules are allowed, enforced by a code parser and by policy.
  - The agent has no shell or file access; it is called as text-in / structured-JSON-out.
  - Remediation may change only the generated Terraform. Code rejects any change that removes encryption keys or touches the risk register, policies or modules.
  - Secrets are redacted from logs before the agent sees them.
- **Always human:** approving an apply or destroy.
  - Approval needs an interactive terminal and the typed confirmation `apply <app>`.
  - It is bound to a SHA-256 fingerprint of the plan and provider versions.
  - A Claude Code hook also blocks AI agents from running `terraform apply` or `destroy` directly.

### 5.4 Design principles
- **Facts before AI:** the scanner measures what can be measured (ports, build contexts, missing build inputs, configuration), so the agent never guesses facts.
- **Constrained generation:** the agent composes vetted, hardened modules instead of writing raw resources.
- **Defence in depth:** parser guard, Terraform validation, six independent controls, organisation policies, AI review, then the human.
- **Fail closed:** a control that cannot run blocks the change.
- **Explicit risk acceptance:** exceptions live in a register, each with a reason and an environment scope. Checks are never silently disabled.
- **Provider independence:** all AI calls go through one interface with swappable adapters.

### 5.5 Architecture components
| Component | Responsibility |
|---|---|
| Analyser | Repository → application profile |
| Specification | `deploy.yaml` schema and validation |
| Generator | Terraform from the module library; parser guard; validate-and-repair loop |
| Builder | Image build and push |
| Planner | Plan, summary, fingerprint |
| Validation gates | TFLint, Checkov, Trivy, gitleaks, Conftest, Infracost, run in parallel |
| Reviewer | AI risk report, overridden deterministically when blocked |
| Remediator | Fixes blocking findings within bounded attempts; diagnoses failed health checks |
| Approval | Full HTML review report and terminal views (plan, code, spec, findings); typed approval in a terminal; fingerprint check |
| Experience memory | Events → lessons → prompts; local files or shared PostgreSQL |
| Source grounding | Live Terraform Registry interfaces and provider schemas; version freshness check |
| Executor and verifier | Apply, service and HTTP health checks, run record |
| AI layer | Adapters: Claude Code (subscription), Anthropic API, OpenAI-compatible (Gemini, Ollama, vLLM) |

### 5.6 Configuration (one file)
```yaml
llm:     { provider: claude-code }   # anthropic | openai-compatible
iac:     { binary: terraform }       # or tofu
targets: { aws: { emulator: true }, gcp: { emulator: true } }
accepted_risks: [ { ids: [...], environments: [dev], reason: "..." } ]
```

### 5.7 Runtime coverage
| Runtime | AWS | GCP | Status |
|---|---|---|---|
| Serverless container | ECS Fargate | Cloud Run | AWS implemented; GCP next |
| Function | Lambda | Cloud Run functions | Next |
| Virtual machine | EC2 | Compute Engine | Next (AWS) |
| Kubernetes | EKS | GKE | Roadmap |

---

## 6. Tech Stack and Methodology

### 6.1 Tech stack
| Area | Selection | Rationale |
|---|---|---|
| Agent runtime | Go 1.27 | Single binary; HashiCorp's own Terraform libraries; the work is I/O-bound, so a lower-level language adds nothing |
| AI | Claude (Opus 5.5) via Claude Code; switchable | No added cost; strong reasoning on code and infrastructure in our trials |
| Infrastructure as Code | Terraform 1.17 (OpenTofu configurable) | Organisation standard |
| Module library | Internal, hardened: kms, network, ecs-cluster, ecs-service, database, cache, secrets | Secure defaults; verified on the emulator |
| State | S3 with native locking | No lock table needed |
| Controls | TFLint, Checkov, Trivy, gitleaks, Conftest (OPA), Infracost (optional) | Selected by measured evaluation |
| Local cloud | Floci 2.6 (AWS), Floci GCP 0.14 on Docker Desktop | Free; runs real containers and databases |
| Databases | PostgreSQL 19 default; MySQL and MariaDB supported | Latest release, with fallback to what the target supports |

### 6.2 Methodology
- **Evidence over claims:**
  - Security tools were chosen with a ground-truth test suite, not vendor claims.
  - Emulator capability was verified before design.
- **Test-driven safety:** every safety-critical behaviour has automated tests (approval, fingerprint, guard, policies, gates).
- **Small, reviewable steps:** each stage writes an artefact an engineer can read (profile, specification, Terraform, review).
- **Learn and record:** decisions are kept as decision records and mistakes as lessons, in a shared knowledge base.

---

## 7. Test Plan and Environment

### 7.1 Environment
- macOS (Apple Silicon), 16 GB RAM, Docker Desktop (11.6 GB allocated).
- Local AWS and GCP emulators, version-pinned and started from a compose file.
- No cloud accounts, no customer data.

### 7.2 Test levels
| Level | What is tested | How |
|---|---|---|
| Unit | Analyser, specification, guard, gate parsers, plan summary, fingerprint, approval, configuration, remediation, diagnosis | Go tests (9 suites) |
| Policy | Each organisation rule | `conftest verify` (10 tests) |
| Module | Whole library deployed, asserted, destroyed | `terraform test` on the emulator |
| Control effectiveness | Detection of planted security issues | Ground-truth suite (15 issues + hardened twin) |
| End to end | Repository to approval-ready plan; after approval, apply and health | Real repositories (below) |

### 7.3 Test repositories
| Repository | Shape | Purpose |
|---|---|---|
| Online Boutique (public) | 10 microservices + Redis, gRPC | Scale, service discovery, published images |
| An internal learning platform (local only) | 5 services built from source, PostgreSQL (pgvector), Redis | Image builds, secrets, specialised databases |
| Spring PetClinic (public) | Java monolith, MySQL/PostgreSQL | Virtual machine target, no Dockerfile |
| Serverless example (public) | Python functions, DynamoDB | Function target |
| TerraGoat (public) | Deliberately insecure Terraform | Control evaluation only |
| drfx, golang-gin-realworld, hackathon-starter (public) | Source code only: no Dockerfile, compose or Kubernetes files | Context from code; AI-written Dockerfiles |

---

## 8. Resources
- **People:** one DevOps engineer (author). Reviewer: DevOps lead.
- **AI:** existing Claude subscription. About 3–4 AI calls per deployment, each under a minute.
- **Compute:** existing laptop. Local emulators only.
- **Cost:** $0 cloud spend. Optional free Infracost key.
- **Licences:** Docker Desktop (eligibility to confirm). All other tools are open source.

---

## 9. Timeline and Milestones

| Milestone | Target | Status |
|---|---|---|
| M1 Foundation: environment, emulator verification, test repositories, control evaluation, analyser | 2 Dec | ✅ Complete |
| M2 Agent core: specification, generation with validation repair, build, gates, review, approval, apply, verification; module library; policies | 3 Dec | ✅ Implemented (approval, apply and verification are unit-tested; first real run in M3) |
| M3 Two applications deployed with human approval and verified healthy | 4 Dec (AM) | ⏳ Plans ready; awaiting approval |
| M4 Function and virtual machine targets; third and fourth repositories | 4 Dec | Planned |
| M5 GCP Cloud Run target | 4 Dec | Stretch |
| M6 Write-up and demonstration | 4–5 Dec | Planned |

---

## 10. Results (to date)

### 10.1 End-to-end agent runs
| Application | Agent output | Controls | Agent review |
|---|---|---|---|
| Online Boutique | 10 services + Redis; 90 resources; Terraform valid on the first attempt | 0 blocking; 37 accepted by register | Low risk, approve with caution |
| Internal learning platform | 5 services built from source, pgvector and Redis; 71 resources | 0 blocking; 31 accepted by register | Medium risk, approve with caution |
- Spec drafting takes under 1 minute, Terraform generation under 1 minute and the review about 30 seconds.
- The agent explained every exclusion and assumption (for example, an optional AI assistant that needs a cloud database was excluded with the reason given).
- The agent's reviews identified real production gaps without being asked for them: no load balancer, no NAT for image pulls, shared security groups, non-persistent container databases.

- **Source-only repositories:** three public applications with no deployment files (Django, Go/Gin, Node/Express with MongoDB) reached approval-ready plans with 0 blocking findings. Every AI-written Dockerfile built on the first attempt.
- **Beyond the library:** a load balancer, which the library does not provide, was generated from a pinned registry module plus schema-checked resources (111 resources planned).

### 10.2 Controls
- Planted security issues detected: **15 of 15** with the combined controls, and **15 of 15** with Checkov plus two custom checks (12 with built-in rules only). The root causes of the misses were found: a Checkov rule bug, rules that ignore shorthand ACL settings, and secret scanning not switched on.
- Fail-closed behaviour worked as designed: a control error blocked a plan and forced "do not approve" until the cause was fixed.

### 10.3 Quality
- 9 Go test suites and 10 policy tests pass. The module integration test passes on the emulator.

### 10.4 Self-remediation (tested)
- Test: a required encryption key was removed from one service, so policy IP-003 blocked the plan.
- The agent fixed it on the first of two attempts, changing only that line. The re-plan had 0 blocking findings.
- Health diagnosis is unit-tested; its first real use needs an applied deployment.
- Retest on the internal learning platform with two planted issues (a missing encryption key and a plain-text password): both fixed on the first attempt. The result was identical to the original code.
- The retest also exposed a blind spot: two policies could not see container settings on a first deployment. They now also check the module inputs, and policy tests rose to 19.
- Repository secret scan is clean.

### 10.5 Lessons that shaped the design
- Let code measure facts and the AI reason about them: a build context guessed by the AI failed, while one measured by the scanner succeeded.
- Give the AI enough context: name-only configuration left about 25 settings unknown, and non-secret values fixed this.
- Guard every external tool with a hard timeout (Terraform hang observed).

### 10.6 Current limits
- **Implemented:**
  - without human input: analysis, design, Terraform generation, build, plan, controls, review, and remediation of validation errors and blocking findings (bounded attempts)
  - human-approved apply and verification (implemented; first real run pending)
- **Partly implemented:** after a failed health check, the agent diagnoses the cause and prepares a corrected plan, but this needs a new human approval and has not yet run against a real failure.
- **Not yet implemented:** changes to the deployment specification are flagged for the engineer rather than made by the agent.

---

## 11. Next Steps
- Close M3: engineer approves both deployments; confirm health checks.
- Function (Lambda) and virtual machine (EC2) targets, including applications without a Dockerfile.
- GCP Cloud Run target.
- Production networking modules for real AWS: load balancer, NAT or VPC endpoints, per-tier security groups, persistent storage.
- Self-hosted model option (OpenAI-compatible adapter) and incident-triage agent built on the deployment records.
- Pull-request integration so the approval can happen in code review.

### Decisions requested
| # | Decision | Recommendation |
|---|---|---|
| D1 | Approve the scope and milestones | Approve |
| D2 | Confirm Docker Desktop free-tier eligibility | Confirm, or approve OrbStack |
| D3 | Approve registering a free Infracost API key | Recommended for cost visibility |
| D4 | Acknowledge local-only use of the internal learning platform | Acknowledge |
| D5 | Confirm where the code should live (e.g. `riseup-devops`) | Provide when available |

---

## Appendix A — Alternatives Considered
| Decision | Alternatives | Selected | Reason |
|---|---|---|---|
| Agent runtime | Rust; Python/Bash | Go | Native Terraform libraries; single binary; simplicity |
| AI integration | Claude Code skills only; Genkit; LLM gateway | Own interface, three adapters | Provider independence, no extra service |
| Terraform authoring | Free-form AI generation | Composition of a vetted module library | Accuracy, safety |
| Module base | Community modules (terraform-aws-modules) | Internal hardened library | Emulator compatibility, secure defaults |
| Security scanner | Single scanner; KICS; tfsec (deprecated); Terrascan (archived) | Checkov + Trivy + gitleaks + Conftest | Measured: complementary coverage, low noise |
| Policy engine | Checkov custom checks; CEL; Sentinel | Conftest (OPA/Rego) | Cloud-agnostic, no commercial platform |
| Terraform invocation | terraform-exec | Own runner with process-group timeouts | Terraform hang observed |
| State locking | DynamoDB; PostgreSQL backend | S3 native locking | Fewer components |
| Orchestration | Atlantis, Terramate, Spacelift | Local agent | No server or SaaS; can run in CI later |
| IaC tool | OpenTofu, Pulumi | Terraform (OpenTofu configurable) | Organisation standard |

## Appendix B — Security Control Evaluation (2 December 2026)
| | Checkov | Checkov + custom | Trivy | KICS |
|---|:-:|:-:|:-:|:-:|
| Planted issues detected (of 15) | 12 | 15 | 11 | 14 |
| Findings on hardened configuration (noise) | 26 | 26 | 20 | 170 |
| Runtime on TerraGoat (seconds) | 3.5 | — | 0.3 | 4.2 |
- gitleaks detected both planted secrets with no noise.
- Two custom Checkov checks close its gaps: privileged containers (the built-in rule has a bug) and public canned S3 ACLs.
- KICS figures use its secret scanning, which was off in the first run because of a misread flag.
- KICS is not used: 170 false alarms on secure code would hide real findings.
- Full report: `testdata/scanner-benchmark/RESULTS.md`.

## Appendix C — Environment Versions
| Tool | Version |
|---|---|
| Docker Desktop | 29.10.1 |
| Floci (AWS) / Floci GCP | 2.6.0 / 0.14.0 |
| Terraform / Go | 1.17.2 / 1.27.4 |
| TFLint / Checkov / Trivy | 0.66.0 / 3.4.11 / 0.76.2 |
| Conftest / gitleaks / Infracost | 0.71.1 / 8.30.1 / 2.22.0 |

## Appendix D — References
- Floci AWS emulator: https://github.com/floci-io/floci
- Floci GCP emulator: https://github.com/floci-io/floci-gcp
- PostgreSQL release notes: https://www.postgresql.org/docs/release/
- Amazon RDS for PostgreSQL versions: https://aws.amazon.com/about-aws/whats-new/2026/02/rds-minor-version-18-2-17-8-16-12-15-16-14-21
- HashiCorp terraform-json: https://github.com/hashicorp/terraform-json
- Open Policy Agent / Conftest: https://www.conftest.dev
- Infracost: https://github.com/infracost/infracost
- Open-source IaC security tools overview: https://appsecsanta.com/iac-security-tools/best-open-source-iac-security-tools

## Document History
| Version | Date | Changes |
|---|---|---|
| 1.0–1.2 | 2 Dec 2026 | Initial drafts |
| 2.0–2.3 | 2–3 Dec 2026 | Formal structure; emulator and scanner results; aligned with implementation |
| 3.0 | 3 Dec 2026 | Restructured (summary → problem → scope → stack → tests → resources → timeline → results → next steps); pain points and use cases; positioned as an AI agent with human approval; schedule references removed |
| 3.1 | 3 Dec 2026 | Title restored to "Context-Aware Infrastructure Delivery Agent"; claims reworded to match what is implemented and measured |
| 3.2 | 3 Dec 2026 | Self-remediation and health diagnosis added; scanner root causes and custom checks (Checkov 15/15) |
| 3.3 | 3 Dec 2026 | Source-only repositories, sources beyond the library, experience memory, review-before-approve |
