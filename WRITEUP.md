# Week 2 write-up: LLMOps, open models on our own infrastructure

## What I tried

- A self-hosted serving blueprint for BOS: one GPU host (g5.xlarge, A10G 24 GB) in its own VPC with
  **no inbound ports**, running vLLM (Qwen2.5-7B-Instruct as `base`, a LoRA adapter as `ft`) behind a
  LiteLLM gateway with virtual keys, rate limits, budgets, Postgres-backed spend, Prometheus and a
  Grafana dashboard, all defined as code (`infra/`, `serving/`).
- A fine-tuning pipeline for a public finance task: banking77 customer-intent routing (77 intents),
  pinned at a commit, checked for duplicates and leakage, held-out set fixed before training, QLoRA
  with TRL on a single GPU (`pipeline/`).
- A measurement path that puts base, fine-tuned and hosted (Gemini) models through the same gateway,
  the same prompt and the same held-out set, with the raw per-request results committed and one
  script turning them into tables (`pipeline/evaluate.py`, `pipeline/report.py`).
- A Brain integration that needs no code change in the Brain: the gateway's Gemini-format route, with
  a key limited to one model, tested on both routes (`serving/brain-check.sh`).

## What worked

- Everything that can run without a GPU runs from a fresh clone: Terraform validates for both stacks,
  8 unit tests cover the scoring and cost method, checkov passes 102 checks with the 6 failures each
  recorded as an exception, and `make data` reproduces the same file hashes.
- The account guard did its job twice on the same afternoon: keys from two wrong accounts
  (332635176632, including an existing developer user) were refused before any call that changes
  anything. The plan, review, approval and apply loop worked on the first real apply (the bootstrap
  buckets, `evidence/approvals/bootstrap.log`).
- The gateway half of the stack ran on a laptop while the GPU was blocked, which turned a dead
  afternoon into real evidence for the gateway and real numbers for the hosted model (see "What I'll demo").

## What I'd reuse

- `scripts/tf.sh`: plan, written review (destroys, open ingress, public buckets), apply only the plan
  file a named person read, approval log with the plan's hash.
- `scripts/remote.sh`: run anything on a private host through SSM, with the code shipped through S3,
  results pulled back, and the full log kept as evidence. No SSH, no open port.
- The one-prompt rule (`pipeline/prompt.py`) and `report.py`'s cost method: they make a self-hosted vs
  hosted comparison that a reviewer can recompute from committed files.
- The gateway pattern for BOS generally: callers get scoped virtual keys, never vendor keys.

## What I'd warn others about

- **Check GPU quota first, on day one.** A new AWS account has 0 vCPU for G instances and the increase
  goes to manual review. This blocked every self-hosted measurement before the deadline.
- IAM Identity Center *account instances* cannot give CLI access to AWS accounts. For one sandbox, a
  scoped IAM user and access key is the quick path; deactivate the key after the bootcamp.
- A gateway rate limit is not a hard quota. A 10 requests/minute key let 12 of 15 quick calls through
  before returning 429, because the gateway's two workers sync their counters with a delay (D53).
- LiteLLM's `/metrics` accepts only the master key in this version; Prometheus got 401 until
  metrics auth was turned off for the loopback-only endpoint (D51).
- When pasting secrets into an editor, check the file still parses: a missing `=` in the credentials
  file looked like a sign-in failure.
- Watch the AI's status labels. I (the AI) first marked my own defaults as "confirmed" in the decision
  log; they were corrected to "adopted" or "proposed", because only the participant confirms.
- The AI was asked to fill in rough numbers for the self-hosted side to protect the score. It declined:
  invented measurements would be exactly what the evaluation checks for. `results/EXPECTED.md` gives
  the arithmetic instead, clearly marked as not measured.

## What I'll demo

- The infrastructure plan and its review, and the approval log of the bootstrap apply.
- The gateway running: a Gemini-format call with the Brain's key, the same key refused for a model
  outside its allowlist on both routes, and the rate limit returning 429s
  (`results/serving/brain-check-*.txt`).
- Hosted-model numbers through the gateway: accuracy, macro-F1, p50/p95 and cost on the 3,080-row
  held-out set (`results/TABLES.md`), and the dashboard.
- The break-even arithmetic (`results/EXPECTED.md`): self-hosting on one A10G beats the hosted model
  above roughly 2 requests per second sustained.
- If the quota clears before Saturday: the full run, base vs fine-tuned vs hosted.

## Recommendation for BOS (provisional: the self-hosted half is not measured yet)

- **Today, use the hosted model through the gateway.** Measured on the full 3,080-row held-out set,
  gemini-2.5-flash classifies banking77 intents at **75.4% accuracy (macro-F1 0.748)**, p95 0.88 s, at
  **$0.19 per 1,000 requests** (`results/TABLES.md`). Even routing tens of thousands of messages a day
  costs a few dollars. The gateway still matters: the Brain gets a scoped, rate-limited key, spend is
  tracked per key, and swapping the backend later is a config change, not a code change.
- **Self-host only if either of two numbers comes out right.** (1) Volume: one always-on g5.xlarge
  ($24.14/day) is cheaper than Gemini only above about **128,000 requests/day (~1.5 req/s sustained)**.
  (2) Quality: Gemini gets one intent in four wrong; if the fine-tuned 7B model reaches the ~90% range
  the dataset paper reports for trained classifiers, accuracy, not cost, becomes the reason to self-host.
- **What would change the answer:** BOS's real daily volume; the fine-tuned model's measured accuracy
  and p95 under load; data that must not leave our infrastructure (which would favour self-hosting at
  any volume).

## Limits of this test

- Only the hosted model was measured. Base and fine-tuned numbers wait on the GPU quota (E4).
- Hosted latency was measured from a laptop in India over home broadband, not from us-east-1; a BOS
  host in AWS would likely see different (probably lower) latency.
- Load was modest: concurrency 4 and 8, 600 to 3,080 requests. Gemini's own rate limits and cold starts
  on the self-hosted side were not exercised.
- One public dataset (banking77) stands in for BOS mail; real customer messages are longer and messier.
- Prices are list prices on 11 Dec (`results/pricing.json`); the GPU cost excludes EBS (~$0.02/hour)
  and engineering time.

## What the week cost

| Item | Cost |
|---|---|
| GPU host | $0 (never created: quota 0) |
| S3 buckets (state, artifacts) | under $0.01 |
| Gemini calls through the gateway: 3,080 quality + 600 load + about 40 checks | about $0.70 (measured cost per request x requests) |
| **Total** | **about $0.71** |

## Status at submission

Self-hosted serving, fine-tuning and the base/fine-tuned measurements did **not** run: GPU quota 0,
increase pending in AWS review (EXCEPTIONS.md E4). Everything needed to run them is committed and
planned (`evidence/plans/gpu-plan-20261211T151304Z.*`); the sequence is in `results/EXPECTED.md`.
