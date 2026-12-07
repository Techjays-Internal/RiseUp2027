# Learning log, Week 2

What I studied in public projects and docs, what I took into BOS, and what I changed and why.

| Studied | What I took | What I changed for BOS, and why |
|---|---|---|
| vLLM, OpenAI-compatible server and LoRA serving (`--enable-lora`, `--lora-modules`, `--max-lora-rank`) | One server process serves the base model and a LoRA adapter under different model names, from one copy of the weights | The adapter flag is added only if an adapter exists (`serving/docker-compose.yml`), because vLLM refuses to start on a missing LoRA path, and the first start happens before any training |
| vLLM metrics (`/metrics`: `e2e_request_latency_seconds`, `time_to_first_token_seconds`, token counters, running/waiting, KV cache usage) | The dashboard and the latency alert read vLLM's own histograms, so latency is measured where it happens | The KV-cache panel queries both metric names (`gpu_cache_usage_perc` and the newer `kv_cache_usage_perc`) because the name changed between vLLM releases |
| LiteLLM proxy: virtual keys (`/key/generate` with `models`, `rpm_limit`, `tpm_limit`, `max_budget`), Postgres-backed spend, Prometheus callback | A gateway in front of every model, so callers never hold a vendor key or the master key, and each key has its own model list, rate and budget | Two keys with different jobs: `bench` (high limits so the gateway is not the bottleneck under load) and `brain` (one model, 60 req/min, $10). Retries off (`num_retries: 0`) so measured latency and errors are the model's, not hidden by retries |
| LiteLLM's native Gemini route, `/v1beta/models/{model}:generateContent` (docs.litellm.ai/docs/generateContent) | The Brain, which speaks the Gemini API, can call any model behind the gateway by changing only its base URL and key | A third-party report says a key's model allowlist can be bypassed on this route. Rather than trust either side, `serving/brain-check.sh` tests the allowlist on both routes and the rate limit, and fails the check if either is bypassed |
| TRL `SFTTrainer` with `DataCollatorForCompletionOnlyLM`, PEFT `LoraConfig`, bitsandbytes 4-bit (QLoRA) | A single-GPU fine-tune of a 7B model with the loss on the answer only | Training uses the exact prompt the evaluation uses (`pipeline/prompt.py`), with all 77 labels in it, so the comparison measures the model and not the prompt. Chose TRL over Unsloth for pinnable versions on a one-shot GPU day (DECISIONS.md D41) |
| banking77: the authors' repository (PolyAI-LDN/task-specific-datasets) rather than the Hugging Face loader | The original CSVs and the label list, pinned to a commit | Loaded with the standard library so the data step runs on any laptop; added duplicate, leakage and conflicting-label checks; the published test split stays untouched as the held-out set (DECISIONS.md D39) |
| AWS Deep Learning Base AMI (public SSM parameter for the latest ID) | A GPU host where the NVIDIA driver, Docker and the container toolkit are already installed | The AMI is looked up, never hard-coded, and `ignore_changes = [ami]` stops a new AMI release from replacing the host mid-week |

## What surprised me

- A brand-new AWS account has a GPU quota of 0, and the increase goes to manual review. The quota
  check belonged on Monday, before any code, not on Friday after it (EXCEPTIONS.md E4).
- An IAM Identity Center *account instance* cannot give CLI access to AWS accounts; only an
  organisation instance can. For a single sandbox, a scoped IAM user with an access key was faster.
