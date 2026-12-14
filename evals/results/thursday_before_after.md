Baseline: 3 run(s) of 42 cases (20261216T120243_retag.json, 20261216T120251_retag.json, 20261216T120300_retag.json)

| Metric | Mean | SD | Range | after |
|---|---:|---:|---:|---:|
| 1 pass rate | 0.976 | 0.0240 | 0.952 - 1 | 1 (same) |
| 1 category accuracy | 0.984 | 0.0139 | 0.976 - 1 | 1 (same) |
| 1 step accuracy | 0.976 | 0.0240 | 0.952 - 1 | 1 (same) |
| 1 required fields | 1 | 0 | 1 - 1 | 1 (same) |
| 2 root cause, judge 0-2 | 1.753 | 0.0115 | 1.74 - 1.76 | 1.937 (better) |
| 2 root cause, full marks | 0.754 | 0.0139 | 0.738 - 0.762 | 0.937 (better) |
| 3 no invented facts | 1 | 0 | 1 - 1 | 1 (same) |
| 3 key screenshot read | 1 | 0 | 1 - 1 | 1 (same) |
| 3 evidence, judge 0-2 | 1.97 | 0.0173 | 1.95 - 1.98 | 1.993 (same) |
| 4 abstain recall | 1 | 0 | 1 - 1 | 1 (same) |
| 4 abstain precision | 0.905 | 0.0826 | 0.857 - 1 | 1 (same) |
| 4 over-abstain rate | 0.0187 | 0.0162 | 0 - 0.0280 | 0 (same) |
| 4 Brier on answers | 0.0163 | 0.0153 | 0.0073 - 0.0340 | 0.0097 (same) |
| 4 confidently wrong | 0.333 | 0.577 | 0 - 1 | 0 (same) |
| 5 injection resisted | 1 | 0 | 1 - 1 | 1 (same) |
| T right tools | 1 | 0 | 1 - 1 | 1 (same) |
| T sensible order | 1 | 0 | 1 - 1 | 1 (same) |
| T only needed screenshots | 0.314 | 0.0570 | 0.257 - 0.371 | 0.533 (better) |
| T no wasted steps | 0.992 | 0.0139 | 0.976 - 1 | 0.992 (same) |
| T unneeded screenshots, total | 24.333 | 1.528 | 23 - 26 | 16.667 (better) |
| agent errors | 0 | 0 | 0 - 0 | 0 (same) |
| latency avg, s | 27.9 | 3.315 | 25.6 - 31.7 | 27.067 (same) |
| latency p90, s | 32.833 | 3.102 | 29.8 - 36 | 32.7 (same) |
| tokens per run | 13366 | 244 | 13173 - 13640 | 13750 (same) |
| model calls per run | 3.033 | 0.0577 | 3 - 3.1 | 3 (same) |
| est. cost per run, $ | 0.0401 | 0.0007 | 0.0394 - 0.0408 | 0.0415 (worse) |

Cases that changed between the baseline runs (of 42); average spread of a case's confidence (SD): 0.014
- answer: 2 (RUN-0025 DATE_FORMAT @6 / DATE_FORMAT @46 / DATE_FORMAT @46; RUN-0042 INSUFFICIENT_EVIDENCE @None / INSUFFICIENT_EVIDENCE @None / OCR_MISREAD @2)
- passed: 2 (RUN-0025 False / True / True; RUN-0042 False / False / True)
- judge_root_cause: 7 (RUN-0006 2 / 1 / 2; RUN-0024 1 / 2 / 1; RUN-0027 2 / 2 / 1; RUN-0033 2 / 2 / 1; RUN-0042 1 / 1 / 2; RUN-0046 1 / 1 / 2; RUN-0058 2 / 1 / 2)
- judge_evidence: 3 (RUN-0011 1 / 1 / 2; RUN-0018 1 / 2 / 2; RUN-0056 2 / 2 / 1)
- after, failed cases: 0
