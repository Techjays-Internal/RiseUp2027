# Eval results

- Run: 2026-12-04T15-05-34-016Z · model: `google/gemini-2.5-flash` · base: `evals/fixtures/base.json`
- **Passed 15/15** · fixes ranked correctly 10/10 (info)
- Average per case: 19.9 s · 4 model steps · 6 tool calls · 7328 tokens in / 320 out

| Case | Result | Caught | No false alarm | Report | Fix ranked | Missed | Extra | Steps | Tools | s |
|---|---|---|---|---|---|---|---|---|---|---|
| clean-site | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 11 | 7.9 |
| missing-title | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 23.3 |
| dangling-brand | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 5 | 5 | 31.6 |
| video-no-poster | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 11.0 |
| no-tags | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 40.3 |
| no-filmed-at | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 3 | 5 | 13.2 |
| no-story | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 11.7 |
| hard-story | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 35.7 |
| heavy-image | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 16.2 |
| slow-media | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 18.8 |
| broken-image | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 15.2 |
| empty-section | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 11 | 19.4 |
| brand-no-logo | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 32.0 |
| two-problems-one-page | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 13.7 |
| site-mixed | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 11 | 7.7 |

Traces: `runs/evals-2026-12-04T15-05-34-016Z/<case>/trace.jsonl`
