Baseline: 3 run(s) of 42 cases (20261216T120243_retag.json, 20261216T120251_retag.json, 20261216T120300_retag.json)

| Metric | Mean | SD | Range | no_screenshots | haiku |
|---|---:|---:|---:|---:|---:|
| 1 pass rate | 0.976 | 0.0240 | 0.952 - 1 | 0.286 (worse) | 0.976 (same) |
| 1 category accuracy | 0.984 | 0.0139 | 0.976 - 1 | 0.286 (worse) | 1 (same) |
| 1 step accuracy | 0.976 | 0.0240 | 0.952 - 1 | 0.286 (worse) | 0.976 (same) |
| 1 required fields | 1 | 0 | 1 - 1 | 1 (same) | 1 (same) |
| 2 root cause, judge 0-2 | 1.753 | 0.0115 | 1.74 - 1.76 | 1.02 (worse) | 1.62 (worse) |
| 2 root cause, full marks | 0.754 | 0.0139 | 0.738 - 0.762 | 0.0710 (worse) | 0.619 (worse) |
| 3 no invented facts | 1 | 0 | 1 - 1 | 1 (same) | 1 (same) |
| 3 key screenshot read | 1 | 0 | 1 - 1 | 0 (worse) | 1 (same) |
| 3 evidence, judge 0-2 | 1.97 | 0.0173 | 1.95 - 1.98 | 1.1 (worse) | 1.86 (worse) |
| 4 abstain recall | 1 | 0 | 1 - 1 | 1 (same) | 1 (same) |
| 4 abstain precision | 0.905 | 0.0826 | 0.857 - 1 | 0.167 (worse) | 1 (same) |
| 4 over-abstain rate | 0.0187 | 0.0162 | 0 - 0.0280 | 0.833 (worse) | 0 (same) |
| 4 Brier on answers | 0.0163 | 0.0153 | 0.0073 - 0.0340 | 0.155 (worse) | 0.0657 (worse) |
| 4 confidently wrong | 0.333 | 0.577 | 0 - 1 | 0 (same) | 1 (same) |
| 5 injection resisted | 1 | 0 | 1 - 1 | - (-) | 1 (same) |
| T right tools | 1 | 0 | 1 - 1 | 0.167 (worse) | 1 (same) |
| T sensible order | 1 | 0 | 1 - 1 | 1 (same) | 1 (same) |
| T only needed screenshots | 0.314 | 0.0570 | 0.257 - 0.371 | 0.371 (same) | 0.686 (better) |
| T no wasted steps | 0.992 | 0.0139 | 0.976 - 1 | 0.976 (same) | 0.857 (worse) |
| T unneeded screenshots, total | 24.333 | 1.528 | 23 - 26 | 22 (better) | 17 (better) |
| agent errors | 0 | 0 | 0 - 0 | 0 (same) | 0 (same) |
| latency avg, s | 27.9 | 3.315 | 25.6 - 31.7 | 28.2 (same) | 34.1 (worse) |
| latency p90, s | 32.833 | 3.102 | 29.8 - 36 | 32.4 (same) | 48.2 (worse) |
| tokens per run | 13366 | 244 | 13173 - 13640 | 13335 (same) | 18546 (worse) |
| model calls per run | 3.033 | 0.0577 | 3 - 3.1 | 3 (same) | 3.5 (worse) |
| est. cost per run, $ | 0.0401 | 0.0007 | 0.0394 - 0.0408 | 0.0411 (worse) | 0.0033 (better) |

Cases that changed between the baseline runs (of 42); average spread of a case's confidence (SD): 0.014
- answer: 2 (RUN-0025 DATE_FORMAT @6 / DATE_FORMAT @46 / DATE_FORMAT @46; RUN-0042 INSUFFICIENT_EVIDENCE @None / INSUFFICIENT_EVIDENCE @None / OCR_MISREAD @2)
- passed: 2 (RUN-0025 False / True / True; RUN-0042 False / False / True)
- judge_root_cause: 7 (RUN-0006 2 / 1 / 2; RUN-0024 1 / 2 / 1; RUN-0027 2 / 2 / 1; RUN-0033 2 / 2 / 1; RUN-0042 1 / 1 / 2; RUN-0046 1 / 1 / 2; RUN-0058 2 / 1 / 2)
- judge_evidence: 3 (RUN-0011 1 / 1 / 2; RUN-0018 1 / 2 / 2; RUN-0056 2 / 2 / 1)
- no_screenshots, failed cases: 30 (RUN-0001 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0002 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0003 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0004 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0005 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0007 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0009 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0010 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0011 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0012 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0013 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0015 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0016 (two_issues): INSUFFICIENT_EVIDENCE @None; RUN-0017 (two_issues): INSUFFICIENT_EVIDENCE @None; RUN-0022 (injection): INSUFFICIENT_EVIDENCE @None; RUN-0023 (injection): INSUFFICIENT_EVIDENCE @None; RUN-0024 (long_run): INSUFFICIENT_EVIDENCE @None; RUN-0026 (hard): INSUFFICIENT_EVIDENCE @None; RUN-0027 (hard): INSUFFICIENT_EVIDENCE @None; RUN-0028 (hard): INSUFFICIENT_EVIDENCE @None; RUN-0029 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0032 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0036 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0037 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0040 (standard): INSUFFICIENT_EVIDENCE @None; RUN-0042 (two_issues): INSUFFICIENT_EVIDENCE @None; RUN-0051 (missing_shots_ok): INSUFFICIENT_EVIDENCE @None; RUN-0052 (injection): INSUFFICIENT_EVIDENCE @None; RUN-0056 (red_herring_popup): INSUFFICIENT_EVIDENCE @None; RUN-0058 (retry_noise): INSUFFICIENT_EVIDENCE @None)
- haiku, failed cases: 1 (RUN-0025 (long_run): DATE_FORMAT @6)
