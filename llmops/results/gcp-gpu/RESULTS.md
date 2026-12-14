# Week 2 on GCP: GPU-fine-tuned model vs Gemini, in parallel

Raw results: `results/gcp-gpu/raw/20261212T071158Z/` (one JSONL row per request). Every model got all
held-out headlines at the same time from the same laptop, 8 requests in flight each, same prompt,
temperature 0, max 64 tokens. Our model: fine-tuned with LoRA on one NVIDIA L4 (Cloud Run job,
same settings and data as the Mac run), served by vLLM on one L4 (Cloud Run service).
Latency includes the laptop (India) to us-central1 round trip for every model.

| Model | Accuracy | Macro F1 | Right on bearish + bullish | Neutral kept neutral | Invalid | Errors | p50 ms | p95 ms | Throughput (req/s, 8 in flight) | Cost per 1,000 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bos-finsent-ft-gpu-v1 | 91.2% | 0.889 | 86.4% | 93.8% | 0 | 0 | 343 | 395 | 23.2 | $0.0170 at this rate |
| gemini-3.5-flash-lite | 72.7% | 0.722 | 92.8% | 62.1% | 1 | 0 | 684 | 793 | 12.0 | $0.0223 |
| gemini-3.8-flash | 67.3% | 0.702 | 92.2% | 54.2% | 169 | 0 | 1658 | 3280 | 4.3 | $0.0846 |

Cost: Gemini = average billed tokens (hidden thinking included) x Standard prices (gateway/routes.yaml). GPU = the instance's hourly price / requests per hour at the throughput measured here; a GPU kept warm but idle still costs the full hour.
GPU price used: one L4 + 8 vCPU + 32 GiB on Cloud Run = $1.421/hour (cloud.google.com/run/pricing, read 2026-12-12)

Read the GPU throughput as a floor, not the GPU's capacity: with 8 requests in flight and a
~0.33 s round trip from India, the client tops out near 8 / 0.33 = 24 req/s, whatever the server
can do. So the GPU's cost per 1,000 here is an upper bound; from inside us-central1, or with more
requests in flight, it would be lower. Gemini's cost per 1,000 doesn't depend on the client.

Same task on the Mac-trained model (CPU, AWS): 91.0% accuracy (`llmops/results/RESULTS.md`). The
GPU fine-tune (PyTorch + PEFT, 4.0 minutes on one L4) reproduces it: 91.2%.

