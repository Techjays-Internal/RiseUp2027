# Fine-tuning an open model on a public finance dataset (LoRA, Apple MLX)

Week 2 (LLMOps) building block: fine-tune a small open model on a public vertical dataset and
measure the gain on held-out data, entirely on a 16 GB Apple Silicon laptop.

| | |
|---|---|
| Model | `mlx-community/Qwen2.5-0.5B-Instruct-4bit` (Qwen2.5 0.5B Instruct, Apache-2.0, 4-bit) |
| Dataset | `zeroshot/twitter-financial-news-sentiment` (MIT): finance tweets/headlines, bearish / bullish / neutral |
| Splits | 3,000 train and 300 validation from the train split; 500 test from the dataset's validation split (never trained on) |
| Method | LoRA on 16 layers (2.9M trainable parameters, 0.59%), 600 steps, batch 8, lr 1e-4, loss on the answer only (`--mask-prompt`) |
| Hardware | Apple M5, 16 GB, MLX 0.32.5 / mlx-lm 0.32.2 (GPU) |

## Results (2026-12-03, 500 test examples)

| Metric | Base model | Fine-tuned |
|---|---|---|
| Accuracy | 0.322 | **0.836** |
| Macro F1 | 0.331 | **0.798** |
| Recall bearish / bullish / neutral | 0.921 / 0.742 / 0.075 | 0.776 / 0.944 / 0.821 |
| Invalid answers | 0 | 0 |
| Latency p50 / p95 per request | 22.0 / 25.3 ms | 29.7 / 34.3 ms |
| Training time | | about 3 minutes |

The base model labels almost every tweet bearish or bullish; fine-tuning teaches the dataset's
dominant "neutral" class (recall 7.5% → 82%). The adapter adds about 8 ms per request; fusing it
into the weights (`mlx_lm fuse`) removes that overhead.

## Reproduce
```bash
V=~/.cache/infra-pilot/llmops-venv   # virtualenv kept outside the repo (about 700 MB)
python3 -m venv $V && $V/bin/pip install mlx-lm datasets
$V/bin/python prepare.py                                   # data/{train,valid,test}.jsonl
$V/bin/python evaluate.py --name base                      # results/base.json
$V/bin/python -m mlx_lm lora --model mlx-community/Qwen2.5-0.5B-Instruct-4bit --train --data data \
  --iters 600 --batch-size 8 --learning-rate 1e-4 --num-layers 16 --mask-prompt --adapter-path adapters
$V/bin/python evaluate.py --name finetuned --adapter adapters   # results/finetuned.json
```

The trained adapter (11 MB) and the downloaded data are kept outside the repo to keep it small: the adapter
is in `~/.cache/infra-pilot/llmops-adapters/` (use `--adapter ~/.cache/infra-pilot/llmops-adapters`), and
`prepare.py` re-downloads the data in seconds. Retraining takes about 3 minutes.

## Not done yet (rest of the Week 2 brief)
- Serve the model behind a gateway on the Week 1 stack.
- Compare with a hosted model on quality, latency and cost per request.
- Cost/latency dashboard.
