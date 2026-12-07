# Progress — Week 2 (LLMOps)

Week 1 was explicitly skipped this session (see WRITEUP.md). Everything below
runs local-only (Docker/Colima + CPU), substituting for the Week 1 BOS
environment per instruction.

## Monday — choose the model, the data, the measure
- [x] Pick open model: Qwen2.5-0.5B-Instruct (fits CPU budget, has an Ollama-ready quantized build for serving)
- [x] Pick dataset: Financial PhraseBank, AllAgree subset — licence verified (CC BY-NC-SA 3.0), recorded in `finetuning/data/DATA_CARD.json` and `DECISIONS.md`
- [x] Define task + measure: 3-class sentiment accuracy (negative/neutral/positive)
- [x] Held-out split set aside before any training (`finetuning/prepare_data.py`)
- [x] Pick hosted comparison: Gemini (matches the Brain's existing API) — no key available, see `DECISIONS.md`

## Tuesday — serve behind a gateway
- [x] Studied vLLM + LiteLLM patterns (`LEARNINGS.md`)
- [x] Serving as code: `serving/docker-compose.yml` (Ollama + FastAPI wrapper + LiteLLM + Prometheus + Grafana) — all 5 containers verified healthy
- [x] Gateway with auth + rate limiting: `serving/litellm_config.yaml`
- [x] Per-request metrics: LiteLLM's `prometheus` success/failure callbacks — verified real metrics flowing (`litellm_request_total_latency_metric_bucket`, `litellm_spend_metric_total`, etc.), metric names corrected against the live instance, not assumed from docs
- [x] Brain↔gateway decision logged (`DECISIONS.md`) — not implemented, Brain source isn't in this repo
- [x] README serving section

## Wednesday — fine-tune
- [x] Pipeline scripted end to end: `download_data.py` → `prepare_data.py` → `train.py` → `evaluate.py`
- [x] Data quality checks: dedupe (5 dropped), min-length filter (5 dropped), stratified split (1,916 train / 338 held-out), overlap check passed (`finetuning/data/PREP_REPORT.json`)
- [x] Hyperparameters documented in `DECISIONS.md` / `finetuning/config.yaml`
- [x] Training run completed: loss 0.34 → ~0 in 200 steps, 218.7s wall time, logs + versioned manifest (`v0.1`, SHA-256) committed
- [x] Fine-tuned model served behind the same gateway (`bos-finetuned-finance-v1`, verified end-to-end through the gateway)

## Thursday — measure
- [x] Base vs fine-tuned vs hosted on the same held-out set: **46.2% → 89.7% accuracy**; hosted not measured (no API key), labeled honestly
- [x] Latency p50/p95 under stated load: base 1.02s/1.32s @ 3.84 req/s; fine-tuned 5.03s/6.10s @ 0.54 req/s (`evidence/benchmark_results.json`)
- [x] Cost per request, method documented (`benchmark/cost_model.py`) — self-hosted modeled from measured throughput x reference instance price; hosted from published Gemini pricing
- [x] Dashboard as code: Prometheus recording rules + Grafana dashboard + alert rules — live-tested, screenshot in `evidence/dashboard_screenshot.png`
- [x] Raw results + table-generating script committed (`benchmark/make_tables.py`, `evidence/benchmark_summary.md`, `.csv`, `.json`)
- [x] Real reliability finding: fine-tuned server had an 18.75% error rate + one container restart under concurrency 4 (likely memory pressure) — documented in `DECISIONS.md`, not hidden

## Friday — recommend and ship
- [x] Recommendation written (self-host vs hosted), argued from numbers (`WRITEUP.md`)
- [x] Test limits stated honestly (dataset size, load, cold starts, no live hosted call, Week 1 skipped)
- [ ] Teardown run, cost recorded (run `./serving/scripts/down.sh --purge` + `colima stop` when done demoing)
- [ ] README checked from a fresh clone
- [x] `DECISIONS.md`, `WRITEUP.md`, `LEARNINGS.md` finalized
- [ ] `git status` clean of secrets/state (verify before final commit)
- [ ] `bootcamp-submit` reminder given
