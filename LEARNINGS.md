# Learning log

What was studied, what came into BOS, what changed and why. Only sources actually read
are listed; the "still to study" list is honest about the rest.

## Week 1

### bos-v1.5 itself (studied 2026-12-02)

| File | What it taught | What the Terraform keeps |
|---|---|---|
| `docker-compose.yml`, `docker-compose.server.yml` | Services, health checks, migrations, volumes; the server file publishes Caddy alone, sets Memory to Google auth, and turns the Gmail reader on | 80/443 only; data on the root disk; the reader and auth-mode conditions in the staging review |
| `docs/DEV-SERVER.md` | Dev: t4g.small + 4 GB swap, SSM only, its own prefix, weekday hours, $25 budget, `local/server.env` | All of it, in `envs/bos/dev` |
| `docs/AWS-ACCESS.md` | Prod: DLM daily keep 7 + 4-hourly keep 12, status-check alarm through SNS, "at least 4 GB", "Elastic IP", "SSM instead of SSH" | `aws-ebs-snapshots`, `aws-host-alarms`, staging sizing |
| `deploy/aws/env-from-ssm.py` | The 14 required parameters, `unset` placeholder, `BRAIN_MODEL` as a plain parameter | `aws-ssm-secrets` generated/manual/plain split |
| `deploy/aws/iam/*.json` | OIDC roles trust one exact subject; may only `SendCommand` on one instance | `aws-github-deploy-role` (wildcards fail validation) |
| `deploy/aws/salesops-v15-alerts.py` | Disk alert at 85% | CloudWatch disk alarm at the same threshold |
| `scripts/init-env.sh` | Secrets are 24 random bytes as hex | Generated secrets: 48 random characters |

### Public repos (studied 2026-12-03; files fetched from their default branches)

#### terraform-aws-modules: `ec2-instance` (variables.tf, main.tf, outputs.tf), `vpc` (variables.tf), `security-group` (README)

| What they do | What we took | What we changed or kept, and why |
|---|---|---|
| Every variable typed and described; a `create` flag on each module | Already our rule (every variable has a description, CI checks it) | No `create` flag: our roots use `count` on the module call where something is optional (the deploy role) |
| ec2-instance outputs nearly everything (ids, ARNs, AZ, volumes, role, SG) | **Added** `security_group_id`, `role_arn`, `availability_zone`, `root_volume_id` to `aws-compose-host`: a snapshot restore needs the volume and its AZ | Kept the output list short otherwise; each output has a stated use |
| `ignore_ami_changes` is a variable, default false | | **Kept AMI and user_data changes always ignored.** The host holds Postgres; a new AMI must never replace it in a routine plan. Rebuilding is a deliberate act |
| vpc manages the default SG with no rules (`manage_default_security_group = true`) | Same: `aws_default_security_group` with no rules | |
| vpc flow logs off by default, traffic `ALL`, retention and KMS configurable | | **On by default, `REJECT` only, 30 days:** cheap evidence of who probes the host (lead accepted the KMS/retention findings) |
| security-group offers named rules ("https-443-tcp") | | We use explicit `aws_vpc_security_group_ingress_rule` resources, one per port, each with a description, so the plan review shows every opening |

#### Cloud Posse `terraform-null-label` (README, variables.tf)

| What they do | What we took | What we didn't |
|---|---|---|
| ids built from namespace, tenant, environment, stage, name, attributes; `id_length_limit` because AWS caps names | **Added** name validation to `aws-compose-host` (2-31 characters): the longest derived name, `<name>-host`, must fit IAM's 64 | Full label context: two names (`<app>-<env>`) plus `default_tags` cover our scale; the context object adds a concept every reader must learn |
| Labels become tags automatically | Same effect through the provider's `default_tags` (project, env, managed-by, program, repo) | |

#### Langfuse (`docker-compose.yml`)

| What they do | Lesson for BOS |
|---|---|
| Web and worker from the same release tag, worker starts after its dependencies are `service_healthy` | BOS does the same (`depends_on: condition: service_healthy` throughout) |
| Every internal service bound to 127.0.0.1; only the web port is meant to be reachable | **Confirms D18:** BOS's local mode on our hosts binds everything to 127.0.0.1 and we reach Mission Control through SSM. Verified from outside: every port closed |
| Secrets have insecure defaults marked `# CHANGEME` | The trap our generated, write-only SSM secrets avoid: there is no default to forget to change |

#### Dify (`docker/docker-compose.yaml`)

| What they do | Lesson for BOS |
|---|---|
| One image runs as `api`, `worker` or `beat` (`MODE`); only the api runs migrations (`MIGRATION_ENABLED`) | Exactly one migrator per database. BOS follows it: a one-off `memory-migrate` job, and SalesOps migrates before it serves; the reader and worker never migrate. Keep it that way in Week 3 runbooks |
| A one-off `init_permissions` job before the services | Same shape as `memory-migrate` (`restart: "no"`). One-off jobs must not use `restart: unless-stopped` (BOS's server file notes this too) |

#### checkov

Used as the gate: built-in AWS checks, plus our own in Python (a provider check) and YAML
(resource checks), with a self-test fixture that must fail.

## Week 2

Studied 2026-12-10 from shallow clones of the default branches:
vllm-project/production-stack at `405a2fa7`, BerriAI/litellm at `2eb14218`. Nothing was
copied; the patterns below were rewritten for BOS in `llmops/gateway/gateway.py`.

### vLLM production-stack (`src/vllm_router/`, `helm/values.yaml`)

| What they do | Where | What we took, or why not |
|---|---|---|
| Router picks a backend by a routing mode (round-robin, session hash ring, least-QPS, prefix-aware, KV-aware); Helm default is round-robin | `routers/routing_logic.py` (`RoutingLogic`, `RoundRobinRouter`, `SessionRouter`, `PrefixAwareRouter`) | Not needed yet: one replica per model. Our routing is by **model name** only. If BOS ever runs two replicas of a model, session routing matters most (a rep's conversation keeps its KV cache) |
| Backends are discovered (static, Kubernetes watch) and dropped when unhealthy; the health check sends a **real minimal request**, not just a ping | `service_discovery.py` (`_check_pod_ready`), `utils.is_model_healthy()` | Took the split: `/health` says the gateway is up; `/health/ready` asks every model's server. We check llama-server's `/health`, which is honest for llama.cpp (it answers 503 while loading) |
| Router metrics: QPS, average latency, tokens in and out, errors, a latency histogram, healthy backends; plus each engine's queue (`num_requests_waiting`) scraped every 15 s | `services/metrics_service/__init__.py`, `stats/engine_stats.py`, `stats/request_stats.py` | Took the per-request set (latency, tokens, errors) and a latency histogram on `/metrics`. Our in-flight gauge stands in for their queue metric; llama-server's own `/metrics` gives the engine side |
| **No inbound auth and no rate limit** in the router; the API key is only sent onward to the engines | `service_discovery.py`, `services/request_service/request.py` | The gap we had to fill ourselves: BOS's gateway sits on a network others share, so keys and limits are in the gateway |
| Model pods sized in Helm (example: 6 CPU, 16 GiB, 1 GPU); router 400m CPU, 1 GiB | `helm/values.yaml` | Same idea in Terraform: the serving host size is one variable (`instance_type`), with the reason in DECISIONS.md D25 |

### LiteLLM proxy (`litellm/proxy/`)

| What they do | Where | What we took, or why not |
|---|---|---|
| Keys are stored **hashed** (SHA-256); the master key compared in constant time | `auth/user_api_key_auth.py`, `utils.py` `hash_token()`, `schema.prisma` | Took it: the gateway holds only SHA-256 hashes (`GATEWAY_KEYS`) and compares with `hmac.compare_digest` |
| Per-key limits return **429 with `retry-after`**; counters per minute in a cache; a newer limiter (rpm, tpm, parallel per key, team, model) is marked "not yet ready for production" | `hooks/parallel_request_limiter.py`, `hooks/parallel_request_limiter_v3.py` | Took 429 + `retry-after`, per-key rpm and a per-model concurrency cap (our CPU models need the cap more than an rpm). Token bucket instead of fixed minutes, so a burst at :59 and :00 isn't doubled |
| `/health/liveness`, `/health/readiness` (public), `/health` runs real calls per model (authenticated) | `health_endpoints/_health_endpoints.py`, `health_check.py` | Took liveness vs readiness. We don't make paid model calls in health checks (Gemini routes are "not checked") |
| Cost per request from a price table, written to a spend log per key, team, user | `litellm/cost/entry.py`, `model_prices_and_context_window.json`, `hooks/proxy_track_cost_callback.py`, `db/db_spend_update_writer.py` | Took the price-table idea (`routes.yaml`, with the date the prices were read) and per-request cost; sent to CloudWatch instead of a database, so the dashboard and spend alarm need nothing else |
| Prometheus metrics (requests, spend, latency, tokens, remaining quota) | `litellm/integrations/prometheus.py` | Took the metric set, smaller. Older docs called this an enterprise feature; at this commit there is no licence check in the code (docs not verified) |
| **Accepts Gemini-native requests** (`/v1beta/models/{model}:generateContent`) and translates them to OpenAI-style providers | `google_endpoints/endpoints.py`, `litellm/google_genai/adapters/` | The key finding: LiteLLM could have been BOS's gateway. Why we didn't: DECISIONS.md D28. Our translation does the same job and is tested for the Brain's tool calls |

### llama.cpp

Read the server's options (`llama-server --help` in the pinned image): `--parallel` (slots
that decode together, sharing `--ctx-size`), `--jinja` (the model's own chat template, needed
for tool calls), `--metrics`, `--alias`. The converter and quantiser come from the same
project's tools image, pinned by digest, so the GGUF files are reproducible.

### What changed in BOS's kit this week

`modules/aws-compose-host` gained one output (`private_ip`); a new module
`aws-llm-dashboard`; a new root `envs/bos/staging-model`; `llmops/` (pipeline, gateway,
benchmark). A first `emf_listener` option on the host module was removed again when
CloudWatch's embedded metric format never arrived (DECISIONS.md D29).

## Week 3

Studied 2026-12-16 from shallow clones: robusta-dev/holmesgpt at `07e57dca`, k8sgpt-ai/k8sgpt at
`26751366`. Nothing copied; patterns rewritten for BOS in `agentops/`.

### HolmesGPT

| What they do | Where | What we took, or why not |
|---|---|---|
| Tools grouped in toolsets; each tool has name, description, parameters and a command template; parameters are `shlex.quote`d, templates render in a sandboxed Jinja, a ulimit wraps the command | `holmes/core/tools.py` (`Toolset`, `YAMLTool`, `sanitize_params`), `holmes/plugins/toolsets/docker.yaml` | Our tools are fixed Python functions with typed parameters, not templates: the agent never builds a command string. Its docker toolset (ps, inspect, logs, events) is the evidence set we capture |
| One tool result gets at most 15% of the context (25 k tokens); bigger results spill to a file and the model gets a pointer | `holmes/core/llm.py`, `core/tools_utils/tool_context_window_limiter.py` | Took a hard cap per tool result, with a note saying what was cut |
| An identical repeated tool call is blocked; at most `max_steps`; tools withheld on the last step so the model must answer | `holmes/core/safeguards.py`, `holmes/core/tool_calling_llm.py` | Took all three |
| Tools can require approval: the loop pauses on `APPROVAL_REQUIRED` and resumes on a decision | `Tool._get_approval_requirement`, `tests/test_approval_workflow.py` | Took the idea, made it stricter: the agent has **no** action tool. It can only propose; a separate command, run by a person, approves and executes |
| Bash commands checked against allow and deny lists, parsing pipes and chains, blocking dangerous arguments | `holmes/plugins/toolsets/bash/validation.py` | Not needed: no free-form commands at all |
| Answer as root cause plus evidence quoting the exact reason, and impact sorted into Affected / Checked healthy / Changed for another reason / Not checked; no confidence number | `holmes/plugins/prompts/generic_ask.jinja2` | Took the four impact sections; added a confidence and, per hypothesis, what would confirm or rule it out (the brief asks for both) |
| Runbooks ("skills") as markdown with a description used for matching, loaded on demand | `holmes/plugins/skills/` | Our runbooks are YAML with parameters, preconditions, dry run and rollback, because they execute |
| Evals: 294 YAML cases with setup and teardown, scored by an LLM judge; tools run live, no replay | `tests/llm/fixtures/test_ask_holmes/`, `tests/llm/utils/classifiers.py` | Took YAML cases. We replay recorded evidence instead (neither project does), and score root cause by category, not by a judge |

### K8sGPT

| What they do | Where | What we took, or why not |
|---|---|---|
| Analyzers in Go return short failure strings, not raw objects; the log analyzer keeps the last 100 lines matching error/exception/fail | `pkg/common/types.go`, `pkg/analyzer/log.go` | Took the pre-filter: our log tool can grep and always tails |
| `--anonymize` masks sensitive values with random strings, unmasks them in the reply | `pkg/analysis/analysis.go`, `pkg/util/util.go` | Took masking (one way): keys and tokens are masked on the host before evidence leaves it |
| No write actions at all; one LLM call per finding, "Error / Solution" in 280 characters | `pkg/server/mcp.go`, `pkg/ai/prompts.go` | Too shallow for us: BOS incidents need deploy history, metrics and logs correlated |
