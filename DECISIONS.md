# Decisions log

Dated choices and the reason behind each. Ground rule (playbook): any tool is
fine as long as the choice is explained here.

---

### 2026-12-11 — Terraform skipped this week (security incident HCSEC-2026-64)
**Decision:** No Terraform anywhere in Week 2. Serving is defined as code via
Docker Compose instead (`serving/docker-compose.yml`, `serving/litellm_config.yaml`,
Prometheus/Grafana provisioning).
**Reason:** HashiCorp security incident HCSEC-2026-64 (Dec 2026). Per
`CLAUDE.md` section 6: do not use HCP Terraform, do not install or upgrade
Terraform or any provider released on/after 5 Dec 2026. Week 2 doesn't strictly
need Terraform anyway (Week 1, which would have provisioned the hosting
environment, was explicitly skipped this session) — Docker Compose fully
covers "serving defined as code" for a local-only stack.

### 2026-12-11 — Container runtime: Colima, not Docker Desktop
**Decision:** Use Colima (`brew install colima docker docker-compose`) to run
Docker locally.
**Reason:** Docker wasn't installed on this laptop and there's a same-day 6 PM
IST deadline. Colima is CLI-only (no GUI setup, no admin-password prompts) and
scriptable end-to-end, so the whole stack can actually be brought up and
smoke-tested today. Docker Desktop would need manual GUI setup. Trade-off:
anyone reproducing this needs `colima start` running before `docker-compose`
commands work — documented in README.

### 2026-12-11 — Fine-tuning dataset: Financial PhraseBank (AllAgree subset)
**Decision:** Fine-tune on the Financial PhraseBank "AllAgree" subset (2,264
sentences, 100%-annotator-agreement sentiment labels), downloaded directly
from the dataset's source zip rather than via `datasets.load_dataset(...)`.
**Reason:** It's small and clean enough to fine-tune and evaluate on CPU
within today's time budget, with a simple, unambiguous accuracy metric
(3-class sentiment). We bypassed `load_dataset()` because the Hugging Face
listing for this dataset ships a Python loader script that `datasets` will
only run with `trust_remote_code=True` — i.e. executing someone else's code
locally. Downloading the static zip and parsing
`Sentences_AllAgree.txt` ourselves gets identical data without that.
**Licence:** CC BY-NC-SA 3.0 Unported (non-commercial) — verified by reading
`FinancialPhraseBank-v1.0/License.txt` inside the zip and the dataset's
Hugging Face card on 2026-12-11
(https://huggingface.co/datasets/takala/financial_phrasebank). Full licence
text is recorded in `finetuning/data/DATA_CARD.json`.
**Limit this creates:** non-commercial only. BOS could use this exact
fine-tuned model for internal bootcamp evaluation, but could NOT ship it in a
commercial product without contacting the original authors (Pekka Malo,
Ankur Sinha) for a separate licence.

### 2026-12-11 — Gateway: LiteLLM proxy in front of Ollama, single shared key
**Decision:** LiteLLM proxy (`serving/litellm_config.yaml`) routes to two
backends under one OpenAI-compatible API: `bos-base-qwen` (Ollama) and
`bos-finetuned-finance-v1` (our FastAPI wrapper, see next entry). Auth uses
one master key (`LITELLM_MASTER_KEY`) for every caller, with rate limiting
set per-model (`rpm` in the config) rather than per-caller.
**Reason:** LiteLLM's full per-tenant virtual-key system needs a Postgres
database for persistence — unnecessary complexity for a single-tenant local
demo gateway. Per-model `rpm` limits still satisfy the Week 2 Tuesday
"rate limiting" requirement without that dependency.

### 2026-12-11 — Serving the fine-tuned model: FastAPI wrapper, not GGUF/Ollama
**Decision:** The LoRA-fine-tuned model is served via a small FastAPI service
(`serving/finetuned_server/`) that exposes an OpenAI-compatible
`/v1/chat/completions` endpoint and is registered as a second model in the
LiteLLM gateway — not converted to GGUF and loaded into Ollama alongside the
base model.
**Reason:** Converting a merged LoRA model to GGUF needs llama.cpp's
conversion tooling as an extra dependency chain, which is slower and more
likely to fail on a same-day deadline than wrapping the already-loaded
Hugging Face model in a small HTTP server. The trade-off: the fine-tuned
model doesn't get Ollama's quantization/runtime optimizations — acceptable
for a 0.5B CPU demo model; would reconsider for anything bigger or
latency-sensitive in production.

### 2026-12-11 — Hosted model comparison: Gemini, published pricing only (no live calls)
**Decision:** Compare against Gemini as "the hosted model" (matches BOS's
Brain, which already speaks the Gemini API — see next entry), but with no
`GEMINI_API_KEY` available this session: `finetuning/evaluate.py` and
`benchmark/cost_model.py` skip the live API call, mark hosted
quality/latency as **"not measured"** (never a fabricated number), and
compute hosted cost from Gemini's published per-token pricing, with the
source URL and the date it was read recorded alongside the number. Both
scripts are written to make the real call automatically the moment a key is
present in `.env` — no code changes needed later.
**Reason:** Explicit instruction: never invent benchmark numbers. Honesty
about what wasn't measured is itself part of the Week 2 Friday deliverable
("be honest about the limits of the test").

### 2026-12-11 — How the BOS Brain would call our gateway
**Context:** The Brain speaks the Gemini API today (`GOOGLE_GEMINI_BASE_URL`
+ a fake model in BOS's `docker-compose.yml`, per the playbook). Our gateway
(LiteLLM) speaks the OpenAI chat-completions format, not Gemini's native
format.
**Decision (recommended, not yet built — Brain source isn't in this repo):**
Point `GOOGLE_GEMINI_BASE_URL` at LiteLLM's Gemini-compatible passthrough
route (`/gemini/...`, which LiteLLM proxy supports for Gemini-formatted
clients) rather than modifying the Brain itself. If that passthrough doesn't
cover whatever the Brain actually sends, the fallback is a thin translation
shim in front of the gateway, kept out of the Brain's own code.
**Reason:** Keeps the "never edit a shared module/service just to make one
change fit" rule — the gateway adapts to the Brain's existing contract, not
the other way around. Not implemented or tested here since the Brain's
source isn't available in this repo; flagged in README as a gap for whoever
holds the BOS Brain repo to verify.

### 2026-12-11 — Python 3.12 venv for the fine-tuning pipeline, not system Python 3.14
**Decision:** `finetuning/.venv` is built with Homebrew's `python@3.12`.
**Reason:** The laptop's default `python3` is 3.14, which is extremely new;
3.12 is a safer bet for the ML dependency chain (torch/transformers/peft/
datasets) having had time to publish tested wheels and for Stack Overflow/
GitHub issue coverage if something breaks today.

### 2026-12-11 — Fine-tuned model artifact versioning
**Decision:** Every training run writes `finetuning/output/manifest.json`
with a version tag (starting at `v0.1`), the base model name, training
config hash, dataset card reference, and a SHA-256 hash of the saved adapter
weights. The FastAPI serving wrapper reads this manifest and reports it on
`/health`, so the version being served is always inspectable.
**Reason:** Week 2 Wednesday explicitly asks to "version the model artifact
and serve it behind the same gateway" — a hash-stamped manifest is the
simplest reproducible way to do that without a full model registry.

### 2026-12-11 — LoRA hyperparameters (`finetuning/config.yaml`)
**Decision:** `r=8, alpha=16, dropout=0.05`, target modules `q_proj`/`v_proj`
only, 2 epochs, batch size 4 x grad-accum 2 (effective batch 8), lr 2e-4,
max sequence length 96, trained on 400 of the 1,916 available train
examples.
**Reason:** `r=8`/`alpha=16` (2x r, the standard LoRA starting ratio) and
attention-only target modules keep trainable parameters tiny (540,672 of
494,573,440 — 0.11%), which is what makes a CPU fine-tune finish in minutes.
Sequence length 96 comfortably covers the prompt template + a short finance
sentence + one-word label with no truncation. The 400-example cap (vs the
full 1,916) and 2 epochs were a same-day-deadline trade-off, not a quality
ceiling — see "fine-tuning data size" earlier in this log and
`finetuning/output/training_log.txt` for the real training loss curve.
**Result (measured, not assumed):** loss dropped from 0.34 to effectively 0
within 200 steps (`finetuning/output/training_log.txt`); held-out accuracy
went from 46.2% (base model) to 89.7% (fine-tuned) on the same 39-example
stratified sample — see `evidence/eval_table.md`. The model was clearly not
undertrained at this size; if anything it may be slightly overfit to the
training distribution's phrasing, which the small held-out set can't fully
rule out (see WRITEUP.md "limits of the test").

### 2026-12-11 — Fine-tuned server: reliability under concurrent load
**Finding:** Under `benchmark/load_test.py` at concurrency 4, the
`bos-finetuned-finance-v1` container restarted once mid-run (confirmed via
`docker inspect` `RestartCount: 1`, no graceful-shutdown log line before the
restart) and 3 of 16 requests failed with `HTTP 500` (18.75% error rate).
Combined memory usage across all 5 containers was already ~76% of the
Colima VM's 4 GB at idle; four concurrent fp32 `generate()` calls on a
~2 GB model plausibly pushed it over. `bos-base-qwen` (Ollama, quantized,
optimized runtime) had zero errors over the same kind of run.
**Decision:** Documented as-is rather than "fixed" by throwing more VM
memory at it, because the finding itself is the useful data point for the
Friday recommendation: a naive HF-transformers wrapper is not
production-ready serving, even for a 0.5B model, without either
quantization, a real inference server (vLLM/TGI), or real headroom. See
`WRITEUP.md` "what I'd warn others about."

### 2026-12-11 — Hosted comparison completed; rate-limited and capped by design
**Decision:** A free Gemini API key became available mid-session.
`finetuning/evaluate.py`'s hosted path was hardened before using it:
`MAX_GEMINI_CALLS = 25` (independent of `max_eval_examples`, so a config
change elsewhere can't silently change how many billable calls get made),
a fixed 4.5s pacing between calls (well under free-tier rate limits), and
retry-with-backoff on 429s instead of crashing.
**Reason:** explicit instruction to keep hosted calls rate-controlled and
avoid any risk of unexpected spend, even though a one-time ~25-call run at
these token counts would cost a fraction of a cent even on a paid tier.
**Result:** 0 of 25 calls failed or hit a rate limit; real hosted numbers
now populate `evidence/eval_table.md` and `evidence/cost_table.md`. This
changed the Friday recommendation materially — see `WRITEUP.md`: hosted
(92.0% accuracy, 0.76s p50) is now roughly tied with or ahead of the
fine-tuned self-hosted model (89.7%, 5.03s p50) rather than an unknown
quantity, though the two were not evaluated on perfectly matched samples
(25 vs. 39 examples, an overlapping subset) — see WRITEUP.md's limits
section before treating the gap as significant.
