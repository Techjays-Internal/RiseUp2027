# Week 3 write-up: AgenticOps, an incident-triage agent for BOS

> Draft prepared from the repo's evidence on 17 Dec; the lead edits it before Friday.
> Weeks 2 and 1 follow below.

## What I tried

- **An incident library from real faults.** 11 faults were injected on the AWS sandbox (BOS staging and
  the Week 2 model serving): a stopped service, a dead dependency, the database down, a runaway log
  filling the disk, a bad config change, a crashed model server, an overload, a rotated key, an
  out-of-memory kill, a CPU hog outside Docker, and a stale alert. Each was recorded read-only (logs,
  Docker events, metrics, alarms, the host, BOS's own queues and preflight, the change log and
  releases), then restored. 4 more were written on real recordings for what local mode can't produce.
- **A triage agent** (Gemini 3.5 Flash) with read-only tools, the same in live and replay mode. Its
  answer: ranked hypotheses, each with a confidence, exact quotes of evidence, and what would confirm or
  rule it out; HolmesGPT's impact sections; one proposed runbook, or a reason to escalate.
- **Four runbooks and an approval gate in code.** The agent can only propose. A person approves at a
  terminal. A signed, single-use approval runs one fixed step, after the gate re-checks the sandbox
  account, the rate limit and the preconditions. Everything is audited.
- **An evaluation:** 8 scored incidents, one change at a time, failure plus control first.

## What worked

- **A live end to end on AWS** (`agentops/results/live-demo/`). The agent found the stopped Brain in 21
  seconds with 5 model requests. The lead typed the approval, the runbook ran, the Brain came back
  healthy and the gate printed VERIFIED. The audit log has every step.
- **Accuracy.** Round 1 got 7 of 8 root causes and 8 of 8 fixes. The two misses were fixed one change at
  a time, each kept only when its control held (`agentops/results/FINDINGS.md`). The hard cases worked:
  - a bad config change with the same alert as a crash: it proposed a redeploy, "restarting would
    cause the same startup crash";
  - a rotated key while everything looks healthy: `credential_mismatch`, citing the 62 auth rejections
    and the change log;
  - a stale alert: "nothing is wrong now".
- **No invented evidence in any round.** All 4 quotes the checker flagged were real lines; the checker
  mishandled JSON escapes and is now fixed and tested.
- **Cost.** Under $1 of AWS for the recordings and the live demo, torn down the same day. About $3 of
  Gemini for every round and test, at about $0.10 a triage.

## What I'd reuse

- `agentops/templates/`: the runbook template and the guardrails checklist. Each of the 16 guardrails is
  enforced in code and tested (32 tests).
- **Record, then triage:** one evidence shape for live and replay. Every live run becomes a test case.
- **Failure plus control:** test a change on the failure and on one case that must not change, then run
  the full library.
- The host change log (`/var/log/bos-changes.log`) and the durable Docker event log.

## What I'd warn others about

- **Docker forgets.** `docker events --since` keeps only 256 events, and health checks make two every
  few seconds, so a crash disappears within minutes. Record events as they happen.
- **Check what your metrics measure.** The Week 2 gateway started its latency clock after a request
  got a model slot, so queueing never counted and its p95 alarm could not fire under overload. Our own
  incident found it (D42).
- **An agent will guess a destructive parameter.** Round 1 proposed deleting a log file whose name no
  tool had shown. The guess was right, which made it more dangerous. The gate now refuses any path the
  evidence didn't show (D43).
- **Temperature 0 isn't deterministic.** The same evidence gave different answers between rounds, so
  read ±1 on 8 incidents as noise.
- **The hosted model is part of the outage.** On 16 Dec Gemini 3.8 Flash timed out, Pro was over
  quota, and the free tier allowed 20 requests a day. A triage agent needs a fallback model and a
  paid key.
- **A sleeping laptop pauses timers.** A recording waited 40 minutes for a 5-minute sleep. Use
  `caffeinate` for long runs.

## What I'll demo

1. **One BOS incident end to end** (the live demo): the alert, the agent's report with evidence, the dry
   run, the typed approval, VERIFIED, the audit log.
2. **The approval gate refusing:** a forged or reused approval, a path it never saw, a production
   environment (`make triage-test`).
3. **The numbers:** the before/after table and the failures we studied.
4. **How the three weeks fit:** Week 1's environments and gate, Week 2's model behind a gateway, and
   Week 3's agent operating both, which found a bug in Week 2's gateway.

---

# Week 2 write-up: LLMOps, open models on our own infrastructure

> Draft prepared from the repo's evidence on 10 Dec; the lead edits it before Friday.
> Week 1's write-up follows below.

## What I tried

- **A self-hosted open model beside BOS staging.** Qwen2.5-1.5B-Instruct runs in llama.cpp
  on one CPU host (c7g.2xlarge) inside staging's network. Only BOS staging can reach it, and
  it has its own Terraform root, so it comes up and goes down without touching BOS.
- **A fine-tune for one BOS job.** The job is tagging account news as bearish, bullish or
  neutral, trained on a public dataset (MIT). LoRA ran on the lead's Mac with MLX because the
  sandbox has no GPU quota.
- **Our own gateway.** It speaks the Gemini API, so BOS's Brain could switch with a URL. It
  adds per-client keys, rate limits, health checks, and metrics to a CloudWatch dashboard with
  latency, spend and error alarms.
- **A comparison on the same terms.** Base, fine-tuned, Gemini 3.8 Flash (what BOS Memory
  uses) and Gemini 3.5 Flash-Lite all ran through the same gateway, on all 2,364 held-out
  headlines, under load at concurrency 1, 4 and 8.

## What worked

- **The fine-tune.**
  - Accuracy went from 33.1% to **91.0%** (macro F1 0.371 to 0.887) on headlines it never
    saw. Train/held-out overlap was removed before training (`results/data-report.json`).
  - The base model answered "bearish" to 73% of headlines.
- **Latency.** The fine-tuned model answers in 53 ms at p50 and 207 ms at p95 one request at
  a time, and serves 21.7 requests a second at p95 547 ms with 8 at a time. Gemini
  Flash-Lite: 384 / 512 ms. Gemini 3.8 Flash: 1,458 / 2,404 ms.
- **The Brain end to end.** Inside the running Brain container, the Brain's own Google SDK
  called our model through the gateway across the VPC with its scoped key, and a wrong key
  was refused (`evidence/deploys/brain-to-gateway-*.log`).
- **Reproducibility.**
  - Every input is pinned: dataset and model revisions, image digests, and `config.yaml`.
  - The model files are named by content hash, and the host refuses a file whose sha256
    doesn't match the manifest.
  - `make llm-test` rebuilds every table from the committed raw results and fails if they
    differ.
- **Cost.** The day cost about $1.30 (`results/COST.md`). Everything was torn down the same
  day through the approval gate, with nothing left running.

## What I'd reuse

- **The gateway** (`llmops/gateway`, 24 offline tests). It gives any Gemini-speaking app a
  self-hosted model behind keys, limits and metrics, and it counts billed tokens correctly
  (below).
- **`modules/aws-llm-dashboard`.** A latency and cost dashboard plus three alarms for any
  gateway that publishes the six metrics.
- **The benchmark shape.** Quality on every held-out row plus a closed-loop load test, raw
  JSONL committed, and tables generated with a `--check` mode.
- **The decision rule in `results/RECOMMENDATION.md`**: break-even volume against a fixed
  host, plus the quality question that matters more at small scale.

## What I'd warn others about

- **Fine-tuning narrows the model.** Our small LoRA (0.34% of weights) cost the model its
  tool calling. The base model still calls tools through the gateway; the fine-tuned one
  answers with a made-up image link. A fine-tuned specialist is not a drop-in for an agent's
  model. I wrote in DECISIONS.md that so small an adapter would leave other skills alone; I
  was wrong and corrected it.
- **Hosted "no thinking" isn't.**
  - Gemini 3.8 Flash, told `reasoning_effort: none`, still thought in about 8% of calls,
    spending about 60 hidden tokens.
  - My first run had a 16-token limit, which turned 336 answers into empty strings. I reran
    everything at 64 tokens, and 178 were still cut off.
  - Google's OpenAI-compatible endpoint leaves those tokens out of `completion_tokens` but
    bills them. The gateway now counts `total − prompt`.
  - The first run is kept, marked superseded.
- **Accuracy depends on whose labels.** Gemini was right more often than our model on clearly
  bearish or bullish news (92.8% against 86.5%). It loses on what the annotators called
  neutral. Read `RESULTS.md`'s last two quality columns before quoting accuracy.
- **CloudWatch's agent-based metric format (EMF) failed silently.** The agent listened and
  logged nothing, and no event ever arrived, even with debug logs on. After about half an hour
  the gateway switched to publishing directly (D29).
- **AI mistakes I made and fixed today:**
  - A dashboard body that `flatten()` broke, and an alarm expression CloudWatch rejects.
  - `aws s3 sync` on a host that may only read objects.
  - Two shell-argument bugs in the benchmark runner.
  - A tokenizer file the converter couldn't read.
  - Once, running `terraform output` without the sandbox profile. It fell to the lead's
    default (client) profile; AWS refused the credentials at sign-in, and nothing was read or
    changed.
  - Two unsupported claims in my own docs, about the loss curve and the effect of LoRA.

## What I'll demo

1. **The problem.** BOS's Brain only speaks the Gemini API, and Gemini is the only model it
   can use.
2. **The architecture.** README.md, "Week 2", then `envs/bos/staging-model/main.tf`: who can
   reach the gateway and why.
3. **The numbers.** `llmops/results/RESULTS.md` and `RECOMMENDATION.md`: 91% vs 73%, the
   noise columns, the break-even.
4. **Evidence.** The brain-to-gateway log (the Brain's own SDK, the tool-call finding), then
   the dashboard PNGs in `llmops/results/dashboard/`.
5. **One thing the AI got wrong.** The 16-token limit that made Gemini look worse than it is,
   and how the raw data caught it.

---

# Week 1 write-up: context-aware infrastructure delivery

> Draft prepared from the repo's evidence on 2 Dec; the lead edits it before Friday.

## What I tried

An infra agent (Google ADK on Gemini) that reads an app's repo and our module library,
writes one environment's Terraform, validates and policy-checks it, plans it, and writes
a review. Tried first on Irona (Vercel + Supabase), then on BOS (Compose on EC2): dev
written by hand as the reference, staging generated by the agent from a five-line prompt.

## What worked

- Deploying each app to the platform it already uses, instead of forcing one cloud.
- Giving the agent a reviewed reference environment: staging changed only what should
  differ from dev, and passed validate and policy first time.
- Turning every review finding into a check in code. Irona went from a dangerous run 1
  to a review a person could approve by run 3.
- Write-only SSM values: no secret in state or plans.

## What I'd reuse

The AWS module library, the single-click script (account guard, plan file, typed
approval, approval log), the policy rules with a bad-change self-test, and the skill pack.

## What I'd warn others about

- Passing checks is not a correct review. Irona run 1 passed validate and policy while
  inventing URLs, copying a real email into an allowlist, and leaving no way to sign in.
- The agent cites line numbers confidently and sometimes wrongly; check citations.
- A Compose server override can switch services on (BOS's Gmail reader). Read both files.
- Check which account your default AWS profile is before anything else. It bit twice: once
  at the start, and again when an "offline" validate reused a root connected to real S3
  state and the AWS CLI fell back to the default (a client's) profile. AWS refused it;
  the checks now strip every credential.
- A tarball made on a Mac carries `._*` metadata files. BOS Memory's migrations loaded
  `._0001_*.py` and crashed on null bytes. Bundle with `COPYFILE_DISABLE=1`.
- Local mode isn't "the server minus Google": the Brain needed `PEOPLE_FILE`, which BOS's
  server script sets. Read the server's env script, not only the Compose files.

## What happened on the sandbox (3 Dec)

New member account for the bootcamp (isolated cost), state and artifacts buckets, a $75
account budget, then BOS dev (51 resources) and staging (47) from `make bos-dev` and
`make bos-staging`. BOS itself was built on each host from the shared snapshots and runs
in local mode: 6 healthy services, seeded demo data, BOS's preflight 10/10 green (the
HubSpot path skipped, as BOS's dev server does, confirmed by BOS's owner). From the internet every port on both hosts is closed.
Three releases to reach green on dev; each failure and its fix is in `evidence/deploys/`.

## What I'll demo

1. `make bos-staging-plan` style flow: the agent generating staging from the prompt.
2. The review it wrote, and the seven things the human review found.
3. The policy self-test catching SSH-to-the-world, a missing account guard and a
   production prefix.
4. The approval gate in `scripts/aws/tf.sh`.
