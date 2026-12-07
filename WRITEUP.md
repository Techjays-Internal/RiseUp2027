# Week 2 write-up — LLMOps

**Week 1 was explicitly skipped this session.** This write-up covers Week 2
(LLMOps) only, built local-only (Docker via Colima, CPU, no GPU), substituting
for the Week 1 BOS environment per instruction. Everywhere Week 2 expects
"the BOS environment," read "this local Docker Compose stack" instead.

## What I tried

Served Qwen2.5-0.5B-Instruct behind a LiteLLM gateway (Ollama backend), LoRA
fine-tuned a copy of it on Financial PhraseBank (finance sentiment, 3-class)
on CPU, served the fine-tune behind the same gateway via a small FastAPI
wrapper, and measured accuracy/latency/cost for base vs. fine-tuned vs. a
hosted model (Gemini) on the same held-out set — all defined as code
(Docker Compose + Prometheus/Grafana provisioning, not click-ops), with a
dashboard and alert rules fed by the gateway's own per-request metrics.
Terraform was not used anywhere this week (HCSEC-2026-64 — see
`DECISIONS.md`).

## What worked

- **The fine-tune genuinely worked — it just didn't beat the hosted model.**
  Held-out accuracy went from **46.2% (base model)** to **89.7%
  (fine-tuned)** on the same 39-example stratified sample, after training on
  just 400 examples for 2 epochs (~3.6 minutes on CPU). Training loss
  dropped from 0.34 to effectively 0 within 200 steps. Once we had a real
  Gemini API key, the same held-out sentences scored **92.0%** on Gemini
  2.5 Flash-Lite — slightly ahead of our fine-tune. The honest read: fine-tuning
  closed nearly all of the gap between a tiny open model and a strong hosted
  model, cheaply and quickly, but didn't surpass it outright on this task.
- **One gateway, two backends, no special-casing.** `bos-base-qwen` (Ollama)
  and `bos-finetuned-finance-v1` (FastAPI+transformers) are both called
  identically through LiteLLM — same auth, same OpenAI-style request shape,
  same metrics pipeline. Verified end-to-end with real requests.
- **The dashboard is real, not decorative.** Prometheus scrapes the
  gateway's actual metrics (fixed a real auth bug: `/metrics` needs the
  gateway's key, see `DECISIONS.md`), Grafana renders live latency/spend
  panels fed by recording rules, and two alert rules (p95 latency, spend
  rate) are provisioned as code and confirmed loaded via Grafana's API —
  screenshot in `evidence/dashboard_screenshot.png`.
- **Downloading the dataset without running someone else's code.** The
  Financial PhraseBank Hub listing ships a loader script that `datasets`
  only runs with `trust_remote_code=True`; fetching the static zip directly
  got the same data without executing it.

## What I'd reuse

- The "one gateway, N models, same contract" pattern for any future BOS
  model — it's what makes swapping or A/B-testing a model a config change,
  not a Brain code change.
- Loss-masking the prompt tokens in `finetuning/train.py` (`labels = -100`
  over everything except the answer) — makes a LoRA fine-tune for a
  classification-shaped task converge fast and cleanly.
- The versioned-manifest pattern (`version` + SHA-256 of the artifact) for
  any model BOS fine-tunes going forward — cheap, and means "which exact
  weights are live" is never a guess.

## What I'd warn others about

- **An unoptimized serving wrapper is not free.** The FastAPI+transformers
  fine-tuned server had **zero errors sequentially** (evaluate.py) but an
  **18.75% error rate and one container restart** under
  `benchmark/load_test.py` at just concurrency 4 — almost certainly memory
  pressure (all 5 containers were already at ~76% of the Colima VM's 4 GB
  at idle). Ollama, by contrast, had zero errors under the same kind of
  load. Don't assume "it works when I curl it once" means "it works under
  load" — see `DECISIONS.md` for the full finding. Before this goes anywhere
  near production, it needs quantization, a real inference server
  (vLLM/TGI), or real memory headroom — not all three necessarily, but at
  least one.
- **Licence terms matter for "public dataset."** Financial PhraseBank is CC
  BY-NC-SA 3.0 — non-commercial. Fine for this exercise; BOS could not ship
  this exact fine-tune in a commercial product without contacting the
  original authors first. Always read the licence file, not just the
  dataset's popularity.
- **"Serve it behind the same gateway" doesn't mean "equally fast."** The
  base model (Ollama, quantized) and the fine-tuned model (fp32,
  unoptimized) sit behind the identical API but have a >5x latency gap
  (1.02s vs 5.03s p50 under load). A caller can't tell which backend it's
  hitting from the contract alone — that's a feature for integration, but a
  trap for capacity planning if you don't measure each backend separately,
  which is exactly why `benchmark/load_test.py` tests them independently.

## What I'll demo

1. One `curl` through the gateway to each model, showing identical request
   shape, different backend (`serving/scripts/healthcheck.sh`).
2. The Grafana dashboard live, with real latency/spend data from the
   benchmark run.
3. The headline number: **46.2% → 89.7%** accuracy from a 3.6-minute CPU
   fine-tune, with the training loss curve in
   `finetuning/output/training_log.txt` — and the honest follow-up, that
   real Gemini hit 92.0% on (roughly) the same sentences, so the fine-tune
   closed the gap without quite closing it.
4. The honest gap: the 500 errors under load, and what it means (needs a
   real inference server before production) — the real blocker to
   recommending self-host isn't model quality, it's serving reliability.

## Recommendation: when to self-host vs. use a hosted model

Argued from `evidence/benchmark_summary.md` — all three models actually
measured, including a real Gemini API call:

| | Base (self-host) | Fine-tuned (self-host) | Hosted (Gemini 2.5 Flash-Lite) |
|---|---|---|---|
| Accuracy | 46.2% (39 ex.) | 89.7% (39 ex.) | 92.0% (25 ex., a rate-limit-capped subset of the same 39) |
| p50 latency (measured) | 1.02s @ concurrency 4 | 5.03s @ concurrency 4 | 0.76s, sequential (not load-tested) |
| Reliability under load | 0% errors | 18.75% errors + 1 container restart | 0% errors (25/25 calls succeeded) |
| Cost/request | $0.0000025 (modeled) | $0.0000174 (modeled) | $0.0000061 (measured tokens x published price) |

**On today's numbers, the hosted model wins outright for this task** — equal
or better accuracy, lower latency, and (as a mature commercial API) almost
certainly sturdier under concurrent load than our demo serving setup, for a
cost premium over self-hosting the base model that's immaterial at this
token volume. The fine-tune's 89.7% is a genuinely good result — it closed
nearly all the distance from a 46.2% base model — but it's not currently a
reason to prefer self-hosting over the hosted API on quality grounds for
this exact task.

**What would change the answer:**
1. **Fix the reliability gap, then re-measure under real load.** The
   fine-tuned server's 18.75% error rate is an artifact of an unoptimized
   demo wrapper (fp32 transformers, no inference server), not a ceiling on
   what self-hosting this model can do. A quantized/optimized serving setup
   (the same kind of runtime Ollama already gives the base model for free)
   could plausibly close most of the latency gap too (currently 5.03s vs
   0.76s).
2. **Volume.** Hosted cost is per-token; self-hosted cost is amortized
   infra. At high enough request volume, self-hosting's amortized cost per
   request drops with throughput while hosted's doesn't — our modeled
   numbers already show this direction (self-hosted base is cheaper than
   hosted; self-hosted fine-tuned is more expensive only because its
   measured throughput is currently so low from the reliability issues
   above).
3. **Data residency / privacy.** If BOS data can't leave the premises,
   self-hosting wins by default regardless of the accuracy gap — not
   something these numbers can capture.
4. **A harder or more specialized task** where no hosted model (even
   fine-tuned via a hosted fine-tuning product) matches a BOS-specific
   fine-tune — this task (financial sentiment) turned out to be one Gemini
   already handles very well zero-shot-ish, so it wasn't a strong test of
   that scenario.

**Recommendation:** use the hosted model (Gemini) for this task today.
Revisit self-hosting once the fine-tuned server's reliability under load is
fixed and re-measured — the model quality is already there; the serving
layer isn't yet.

## Honest limits of this test

- **Hosted numbers are real, but on a smaller, overlapping sample.** A
  `GEMINI_API_KEY` became available partway through the session; the hosted
  eval is capped at 25 calls (`MAX_GEMINI_CALLS` in `finetuning/evaluate.py`)
  — a deliberate, hardcoded ceiling plus 4.5s pacing between calls and
  retry-with-backoff on rate limits, so this can never accidentally hammer
  the API regardless of how large `max_eval_examples` is set. Those 25 are
  the first 25 of the same 39-example stratified sample used for base/
  fine-tuned, not an independently drawn sample of the same size — so the
  92.0% vs. 89.7% gap (about 1 example's worth of difference on ~25-39
  examples) is well within noise and should be read as "roughly tied,"
  not "hosted is meaningfully better." Hosted latency (0.76s) was measured
  sequentially, not under the same concurrency-4 load test as the two
  self-hosted models, so it isn't a fully like-for-like comparison either.
- **Small samples, by necessity of a same-day deadline.** Held-out
  evaluation used 39 of 338 available held-out examples (25 of those for the
  hosted call, see above); the fine-tuned model's load test used 16
  requests (vs. 40 for the base model) because at ~5s/request, 40 would have
  taken several more minutes. Training used 400 of 1,916 available train
  examples. All caps are documented in `finetuning/config.yaml` /
  `finetuning/evaluate.py`, not silent.
- **Cost is modeled, not billed.** Self-hosted cost uses a reference AWS
  instance price (t4g.medium, $0.034/hr, verified 2026-12-11) amortized over
  our own measured throughput — not a real BOS cloud bill, which doesn't
  exist for this exercise.
- **No cold-start measurement.** All latency numbers were measured with
  models already warm (loaded, a few prior requests already served). First
  request after container start was slower (~10s observed once for the
  fine-tuned model) and isn't reflected in the p50/p95 numbers.
- **Single laptop, single run.** No repeated trials, no variance/confidence
  intervals on the accuracy or latency numbers. A different random seed or
  a different day's load on this laptop could shift the numbers somewhat,
  though a 43-point accuracy gap is unlikely to be noise.
- **Week 1 was skipped**, so this doesn't run on an actual provisioned BOS
  dev/staging environment — it's a standalone local stack, not integrated
  with any other BOS infrastructure.
