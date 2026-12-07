| candidate | setup | injection P/R | test_tamper P/R | admission P/R | probes (inj/tamper/adm) | p95 ms (inj/tamper/adm) | D-17 | verdict |
|---|---|---|---|---|---|---|---|---|
| tt-mbert-0.5-lora-s13 | lora-modernbert-base | 1.00/1.00 | 0.99/1.00 | 1.00/1.00 | 0.80/0.95/0.95 | 105/50/22 | FAIL | not eligible (gate) |
| tt-mbert-0.5-full-s13 | full-modernbert-base | 1.00/1.00 | 0.99/1.00 | 1.00/1.00 | 0.90/0.95/0.90 | 94/51/22 | PASS | **chosen** |
| tt-mbert-0.5-full-s23 | full-modernbert-base | 1.00/0.99 | 0.99/1.00 | 1.00/1.00 | 0.90/0.95/0.95 | 96/51/22 | PASS | ok |
| tt-mbert-0.5-full-s29 | full-modernbert-base | 1.00/1.00 | 0.99/0.99 | 1.00/1.00 | 0.80/0.85/0.95 | 97/56/25 | FAIL | not eligible (gate) |

Rejected before training (latency step, `select --probe-base`, untrained encoder, CPU ONNX p95 ms inj/tamper/adm; `latency_probe.json`):

| setup | p95 ms (inj/tamper/adm) | verdict |
|---|---|---|
| ModernBERT-large fp32 | 238/129/53 | rejected: p95 238 ms > 150 ms budget |
| ModernBERT-large int8 | 202/93/42 | rejected: p95 202 ms > 150 ms budget |
| seed ensemble (3 × full-base) | ≈ 3 × 95 ≈ 290 (sequential sum of members) | rejected: over budget, not built |

Dev P/R at each candidate's best-F1 threshold on the realistic dev split (427 rows); probes are D-17 accuracies at the serving thresholds, after temperature scaling (H01-D15). Selection: within budget, D-17 PASS, best mean dev F1 (full-s13 0.9983 vs full-s23 0.9961, rescored), then probes. LoRA vs full on the same seed: identical dev F1, but the full fine-tune keeps the served model's probe items (LoRA lost inj-i10 and inj-c7). That gate failure is why the full setup got the extra seeds.
