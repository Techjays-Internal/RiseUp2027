# Base vs fine-tuned vs hosted -- held-out accuracy

| Model | Accuracy | Latency p50 (s) | Status |
|---|---|---|---|
| Base (Qwen2.5-0.5B-Instruct) | 0.462 | 0.174 | measured |
| Fine-tuned (+ LoRA, Financial PhraseBank) | 0.897 | 1.524 | measured |
| Hosted (Gemini 2.5 Flash-Lite) | 0.920 | 0.755 | measured |
