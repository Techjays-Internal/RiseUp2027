# Learnings log

Public repos/projects studied this week, what we took into BOS, and what we
changed and why. Attribution kept for anything copied or closely adapted.

---

## Week 2: LiteLLM proxy (gateway pattern)

**What:** [BerriAI/litellm](https://github.com/BerriAI/litellm) — the LiteLLM
proxy server.

**What we studied:** how it defines a `model_list` of backends behind one
OpenAI-compatible API, how `litellm_params.rpm` does per-model rate limiting
without a database, and how its `success_callback`/`failure_callback` hooks
emit Prometheus metrics per request (latency, tokens, errors) with zero
custom instrumentation code.

**What we took into BOS:** the exact shape of `serving/litellm_config.yaml`
— one gateway, two `model_name` entries (`bos-base-qwen`,
`bos-finetuned-finance-v1`), each pointing at a different backend
technology (Ollama vs. our own FastAPI server) behind the same contract.
This is the part of the pattern that matters for BOS: the Brain (or any
caller) only ever needs to know a model name, never which backend serves it.

**What we changed:** we skip LiteLLM's Postgres-backed virtual-key system
entirely (single shared master key instead) — see `DECISIONS.md`. In a real
multi-team BOS deployment, that would come back.

## Week 2: vLLM's production-serving docs (what we did NOT copy, and why)

**What:** [vllm-project/vllm](https://github.com/vllm-project/vllm) docs on
continuous batching, PagedAttention, and its own OpenAI-compatible server.

**What we studied:** how vLLM gets high throughput out of a GPU-resident
model via continuous batching, and how its built-in server already speaks
the OpenAI chat-completions format (same contract LiteLLM expects downstream).

**Why we didn't adopt vLLM itself:** vLLM's batching wins are GPU-throughput
wins; this bootcamp is explicitly CPU-only (`CLAUDE.md` section 0), so Ollama
(simple, CPU-friendly, ships quantized small models like `qwen2.5:0.5b` out
of the box) is the better fit for serving the base model here. We did take
one idea from vLLM's design: expose the *same* request/response contract
(OpenAI chat-completions) regardless of what's underneath, which is exactly
how `serving/finetuned_server/app.py` is shaped, so it slots into the same
gateway entry as the Ollama-served base model.

## Week 2: PEFT LoRA examples (fine-tuning pattern)

**What:** [huggingface/peft](https://github.com/huggingface/peft) — example
scripts for LoRA fine-tuning causal LMs.

**What we studied:** the `LoraConfig` shape (`r`, `lora_alpha`,
`target_modules`, `task_type="CAUSAL_LM"`), and the
`get_peft_model(...)` / `model.merge_and_unload()` flow for producing a
plain, servable model after training (no PEFT-specific runtime needed to
serve it).

**What we took into BOS:** `finetuning/train.py` follows this flow directly
— LoRA on attention projections only (`q_proj`, `v_proj`), train, merge,
save a normal `AutoModelForCausalLM` checkpoint. That's what lets
`serving/finetuned_server/app.py` load it with plain `transformers`, no PEFT
dependency at serving time.

**What we changed:** loss masking. The PEFT examples typically fine-tune on
free-form text; we mask the prompt tokens out of the loss (`labels = -100`
over the prompt) so the model is only trained to predict the one-word
sentiment label, since that's the actual task (see `finetuning/train.py`
`build_example`).
