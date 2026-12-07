# Week 2 benchmark summary

| Model | Accuracy | p50 latency (s) | p95 latency (s) | Throughput (req/s) | Cost/request (USD) | Status |
|---|---|---|---|---|---|---|
| base (Qwen2.5-0.5B-Instruct, self-hosted) | 0.4615 | 1.0199 | 1.3189 | 3.8444 | $0.00000246 | measured |
| fine-tuned (+LoRA, Financial PhraseBank, self-hosted) | 0.8974 | 5.0311 | 6.1013 | 0.5442 | $0.00001736 | measured |
| hosted (gemini-2.5-flash-lite) | 0.9200 | 0.7554 | 1.4459 | - | $0.00000608 | measured |
