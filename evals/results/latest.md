# Eval results

- Run: 2026-12-04T15-20-41-248Z · model: `google/gemini-2.5-flash` · base: `evals/fixtures/base.json` · AI judge rules: off
- **Passed 27/27** · fixes ranked correctly 14/14 (info)
- Average per case: 17.0 s · 4 model steps · 6 tool calls · 7461 tokens in / 408 out

| Case | Result | Caught | No false alarm | Report | Fix ranked | Missed | Extra | Steps | Tools | s |
|---|---|---|---|---|---|---|---|---|---|---|
| clean-site | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 11 | 13.9 |
| missing-title | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 36.4 |
| junk-title | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 12.8 |
| duplicate-titles | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 15.4 |
| dangling-brand | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 18.1 |
| video-no-poster | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 26.3 |
| video-too-long | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 16.3 |
| video-too-large | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 10.7 |
| no-tags | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 9.0 |
| no-filmed-at | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 9.7 |
| no-story | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 15.2 |
| hard-story | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 22.5 |
| long-sentences | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 22.3 |
| cliche-story | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 9.3 |
| heavy-image | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 18.5 |
| slow-media | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 30.4 |
| broken-image | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 21.0 |
| corrupt-image | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 14.4 |
| low-res | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 11.6 |
| portrait-cropped | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 10.8 |
| too-many-photos | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 13.9 |
| empty-section | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 11 | 10.7 |
| brand-no-logo | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 5 | 24.7 |
| stale-portfolio | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 11 | 9.9 |
| empty-about | ✅ PASS | ✓ | ✓ | ✓ | - |  |  | 4 | 11 | 32.3 |
| two-problems-one-page | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 5 | 11.7 |
| site-mixed | ✅ PASS | ✓ | ✓ | ✓ | ✓ |  |  | 4 | 11 | 11.8 |

Traces: `runs/evals-2026-12-04T15-20-41-248Z/<case>/trace.jsonl`
