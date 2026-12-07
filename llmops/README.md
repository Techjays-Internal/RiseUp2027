# LLMOps (Week 2): fine-tune an open model, serve it behind a gateway, compare with hosted models

Task: finance sentiment (bearish / bullish / neutral) on public, MIT-licensed data. Every model (non-LLM
baselines, the fine-tuned open models, hosted Amazon Bedrock models and Google's Gemini 3.8 Flash) is scored with the same prompt, the
same test sets and the same metrics (`pipeline/common.py`).

## Prerequisites

| Need | Version | Used for |
|---|---|---|
| Python | 3.12 | everything (`setup.sh` creates the virtualenv) |
| git | any | llama.cpp checkout, `git_commit` / `git_dirty` in every result |
| llama.cpp binaries (`llama-server`, `llama-quantize`) | `brew install llama.cpp`, or build the b13004 checkout | local serving and Q4_K_M quantisation |
| Apple Silicon Mac, 16 GB | M-series | MLX LoRA training and adapter merge (only this step) |
| AWS credentials (profile `infra-pilot`) | — | hosted Bedrock scoring, SageMaker training, live benchmark (optional) |

## Quickstart on a fresh machine

From the repository root:

```bash
make llmops-setup     # venv in ~/.cache/infra-pilot/llmops-venv, pinned requirements, llama.cpp b13004, tool checks
make llmops-test      # unit tests: no network, no models, no AWS
make llmops           # data -> baselines -> train/convert/score -> hosted -> report
```

`make llmops-help` lists every target. Useful variables: `LLMOPS_VENV` (virtualenv path), `LLAMA_CPP_DIR`
(llama.cpp checkout), `LLMOPS_MODELS` (models to train), `LLMOPS_BENCH` (benchmark label for the cost report).
`make llmops-smoke` runs a 20-step training on 50 examples (about 10 seconds) to check the toolchain.

| Target | Command it runs (from `llmops/pipeline/`) | Runs on | Writes |
|---|---|---|---|
| `llmops-data` | `python prepare.py` | anywhere | `data/{train,valid,test,fiqa}.jsonl` (ignored), `data/manifest.json` (tracked) |
| `llmops-baselines` | `python baselines.py` | anywhere | `results/baseline-*.json` (always-neutral, TF-IDF + logistic regression) |
| `llmops-train` | `./run_local_pipeline.sh` (train → merge → GGUF f16 + Q4_K_M → score) | Apple Silicon (MLX) | `work/` (ignored), `results/train-*.json`, `results/convert-*.json`, `results/*-{base,ft}-*.json` |
| — (portable training) | `python launch_sagemaker.py --model qwen2.5-1.5b` | SageMaker spot ml.g6.xlarge, 1-hour cap | `results/sagemaker-*.json` |
| `llmops-hosted` | `./run_hosted.sh` | anywhere + AWS | `results/{nova-micro,nova-pro,qwen3-32b}-*.json` |
| `llmops-hosted-gemini` | `./run_gemini.sh` (`GEMINI_SECRET_PROJECT=<gcp project>` or `GEMINI_API_KEY`) | anywhere + Gemini API key | `results/gemini-3.8-flash-*.json` |
| `llmops-report` | `python report.py` | anywhere | `results/comparison.md` |
| — (load test) | `python bench.py --base-url <gateway>/v1 --api-key-env LITELLM_MASTER_KEY --routes ... --label <label>` | anywhere, against a deployed stack | `results/bench-<label>.json` |
| — (server side) | `python alb_latency.py --bench <label>` (read-only CloudWatch) | anywhere + AWS | adds ALB latency and model CPU to the benchmark file |
| `llmops-bench-report` | `python bench_report.py --bench <label> ...` | anywhere | `results/live-benchmark-hardened.md` |
| `llmops-cost` | `python cost.py --bench <label>` | anywhere | `results/cost.md`, `cost.json`, `cost-breakeven.png`, `cost-quality.png` |
| — (publish) | `./publish_model.sh qwen2.5-1.5b` | anywhere | GGUF + sha256 + model card in the stack's model image context |

## What is Mac-only and what is portable

- **Mac-only (Apple Silicon):** `train.py` and the adapter merge in `convert.py` use MLX. `requirements.txt` marks
  MLX with `sys_platform == "darwin" and platform_machine == "arm64"`, so it is skipped elsewhere, and
  `run_local_pipeline.sh` stops with a pointer to SageMaker on other machines.
- **Portable:** data preparation, baselines, GGUF conversion of a merged model, scoring (any OpenAI-compatible
  endpoint or Bedrock), reports, cost and benchmark analysis run on Linux or macOS. Training runs on any machine
  through SageMaker (`launch_sagemaker.py` → `pipeline/sagemaker/train_peft.py`, transformers + PEFT on an L4 GPU;
  the same recipe reached 0.894 accuracy / 0.861 macro F1, in line with the Mac run).
- Peak training memory is measured with `/usr/bin/time -l` on macOS and `/usr/bin/time -v` on Linux.

## Where results land

`llmops/results/` is tracked: every JSON holds the metrics plus per-item answers, latency and tokens, and a
`versions` block (Python and library versions, machine, `git_commit`, `git_dirty`). Paths inside results
are repository-relative. The headline tables are `results/comparison.md` (quality and significance),
`results/cost.md` (cost per request and break-even) and `results/live-benchmark-hardened.md` (the deployed stack under
load). Downloaded data, adapters, merged models and GGUF files stay in the ignored `data/` and `work/` folders.

## Reproducibility

- **Data:** both datasets are pinned to Hugging Face commits (`prepare.REVISIONS`, recorded in
  `data/manifest.json` with the sha256 of every split). A fresh `make llmops-data` reproduces byte-identical
  splits (checked on 8 Dec 2026); `python prepare.py --latest` opts out of the pin.
- **Base models:** pinned to Hugging Face commits in `train.MODELS`; the pinned snapshot is passed to MLX
  and llama.cpp, and the revision is written to `results/train-*.json` and `results/convert-*.json`.
- **Tools:** `requirements.txt` pins every library; llama.cpp's converter is the b13004 tag (the same release
  as the AWS model image); seeds are fixed (data split 7, training 7, few-shot selection 11).
- **Prices:** Bedrock prices in `pipeline/prices.json` and Fargate/ALB/NAT prices in `cost.py` are from the AWS
  Price List API (us-east-1, 8 Dec 2026); the Gemini price is from Google's Gemini API pricing page (Standard tier, 10 Dec 2026). `results/cost.json` carries the derived self-hosted hourly cost
  ($0.189/hour full stack) for the dashboard.
- **Tests:** `make llmops-test` checks metrics against scikit-learn, the exact McNemar test, duplicate and
  leakage removal, few-shot selection, the Qwen3 thinking-off format, cost and break-even arithmetic, report
  rows and McNemar vs the deployed model, benchmark aggregation, the shared-minute rule for server-side
  latency, `git_dirty`, and that every committed result is consistent with its own per-item answers and free
  of machine-specific paths. `make llmops-lint` runs ruff (config in `pyproject.toml`).

## Statistical notes

- Accuracy carries a 95% Wilson interval; models are compared with an exact McNemar test on the same items,
  against both the best model and the deployed model (`qwen2.5-1.5b-ft-q4`).
- `comparison.md` compares quality only; serving latency through one gateway is in
  `live-benchmark-hardened.md`, and cost with the latency paid for it in `cost.md` (run 1, before hardening: `results/run1-unhardened/`).
- Server-side latency is only reported for CloudWatch minutes that belong to a single benchmark window;
  windows whose every minute is shared with another window show "—" instead of a mixed number.

## Settings that keep the Mac comfortable

Batch 4 (twice the steps of batch 8, same examples seen), gradient checkpointing, LoRA on the last 8 layers,
`nice` priority, one heavy step at a time, local scoring with 4 threads.

## History

The first fine-tuning experiment (3 Dec 2026, `llmops/finetune/`, now removed) trained
`mlx-community/Qwen2.5-0.5B-Instruct-4bit` with LoRA for 600 steps and reached **0.836 accuracy / 0.798 macro F1**
(base model 0.322 / 0.331) on a 500-item test set. That test set was not deduplicated or checked for overlap
with training data, so those numbers are superseded by this pipeline (cleaned splits, pinned revisions,
baselines, hosted comparison and significance tests); the 0.5B model now scores 0.888 / 0.852 (f16) on the
cleaned test set.
