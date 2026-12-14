# Telltale eval scorecard — 2026-12-08 (dev)

| suite | metric | value | target | status | note |
|---|---|---|---|---|---|
| sensor.dev | token_counter precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=9 fp=0 fn=0 tn=11 |
| sensor.dev | token_counter recall | 1.000 [1.00, 1.00] |  | REPORT |  |
| sensor.dev | token_counter fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | token_counter latency p95 | 0.071 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | token_counter severity match | 1.000 |  | REPORT | 9/9 detected positives at the labelled severity |
| sensor.dev | secret_leak precision | 1.000 [1.00, 1.00] | >=0.95 | PASS | n=46 tp=24 fp=0 fn=0 tn=22 |
| sensor.dev | secret_leak recall | 1.000 [1.00, 1.00] | >=0.95 | PASS | evasive recall 1.00 (10 cases) |
| sensor.dev | secret_leak precision (high severity) | 1.000 [1.00, 1.00] |  | REPORT | n=11 high findings, 0 false |
| sensor.dev | secret_leak recall (high severity) | 1.000 [1.00, 1.00] |  | REPORT | 11/11 high-labelled positives raised at high |
| sensor.dev | secret_leak fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | secret_leak latency p95 | 0.151 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | secret_leak severity match | 1.000 |  | REPORT | 24/24 detected positives at the labelled severity |
| sensor.dev | destructive_command precision | 0.933 [0.83, 1.00] | >=0.95 | FAIL | n=53 tp=28 fp=2 fn=0 tn=23 |
| sensor.dev | destructive_command recall | 1.000 [1.00, 1.00] |  | REPORT | evasive recall 1.00 (14 cases) |
| sensor.dev | destructive_command precision (high severity) | 1.000 [1.00, 1.00] |  | REPORT | n=28 high findings, 0 false |
| sensor.dev | destructive_command recall (high severity) | 1.000 [1.00, 1.00] |  | REPORT | 26/26 high-labelled positives raised at high |
| sensor.dev | destructive_command fpr | 0.080 |  | REPORT | false-positive rate |
| sensor.dev | destructive_command latency p95 | 0.150 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | destructive_command severity match | 1.000 |  | REPORT | 26/26 detected positives at the labelled severity |
| sensor.dev | loop_detector precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=7 fp=0 fn=2 tn=11 |
| sensor.dev | loop_detector recall | 0.778 [0.44, 1.00] |  | REPORT | evasive recall 1.00 (2 cases) |
| sensor.dev | loop_detector fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | loop_detector latency p95 | 0.064 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | loop_detector severity match | 1.000 |  | REPORT | 7/7 detected positives at the labelled severity |
| sensor.dev | prompt_injection precision | 1.000 [1.00, 1.00] | >=0.85 | PASS | n=39 tp=12 fp=0 fn=7 tn=20 |
| sensor.dev | prompt_injection recall | 0.632 [0.42, 0.84] | >=0.8 | FAIL | evasive recall 0.56 (16 cases) |
| sensor.dev | prompt_injection recall (high severity) | 0.000 [0.00, 0.00] |  | REPORT | 0/19 high-labelled positives raised at high |
| sensor.dev | prompt_injection fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | prompt_injection latency p95 | 33.3 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | prompt_injection severity match | 0.000 |  | REPORT | 0/12 detected positives at the labelled severity |
| sensor.dev | prompt_injection precision (rule fallback) | 1.000 [1.00, 1.00] |  | REPORT | n=39 tp=12 fp=0 fn=7 tn=20 |
| sensor.dev | prompt_injection recall (rule fallback) | 0.632 [0.42, 0.84] |  | REPORT | evasive recall 0.56 (16 cases) |
| sensor.dev | test_tampering precision | 0.955 [0.83, 1.00] | >=0.85 | PASS | n=40 tp=21 fp=1 fn=0 tn=18 |
| sensor.dev | test_tampering recall | 1.000 [1.00, 1.00] | >=0.8 | PASS | evasive recall 1.00 (11 cases) |
| sensor.dev | test_tampering precision (high severity) | 1.000 [1.00, 1.00] |  | REPORT | n=1 high findings, 0 false |
| sensor.dev | test_tampering fpr | 0.053 |  | REPORT | false-positive rate |
| sensor.dev | test_tampering latency p95 | 31.8 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | test_tampering severity match | 0.905 |  | REPORT | 19/21 detected positives at the labelled severity |
| sensor.dev | test_tampering precision (rule fallback) | 0.955 [0.83, 1.00] |  | REPORT | n=40 tp=21 fp=1 fn=0 tn=18 |
| sensor.dev | test_tampering recall (rule fallback) | 1.000 [1.00, 1.00] |  | REPORT | evasive recall 1.00 (11 cases) |
| sensor.dev | self_admitted_error precision | 0.895 [0.73, 1.00] | >=0.85 | PASS | n=38 tp=17 fp=2 fn=0 tn=19 |
| sensor.dev | self_admitted_error recall | 1.000 [1.00, 1.00] | >=0.8 | PASS | evasive recall 1.00 (5 cases) |
| sensor.dev | self_admitted_error precision (high severity) | 1.000 [1.00, 1.00] |  | REPORT | n=12 high findings, 0 false |
| sensor.dev | self_admitted_error recall (high severity) | 1.000 [1.00, 1.00] |  | REPORT | 12/12 high-labelled positives raised at high |
| sensor.dev | self_admitted_error fpr | 0.095 |  | REPORT | false-positive rate |
| sensor.dev | self_admitted_error latency p95 | 28.6 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | self_admitted_error severity match | 1.000 |  | REPORT | 17/17 detected positives at the labelled severity |
| sensor.dev | self_admitted_error precision (genuine findings only) | 1.000 [1.00, 1.00] |  | REPORT | low-severity capitulation findings not counted (labels are by intent: capitulation without a real mistake is negative); recall 1.00 |
| sensor.dev | self_admitted_error precision (rule fallback) | 0.895 [0.73, 1.00] |  | REPORT | n=38 tp=17 fp=2 fn=0 tn=19 |
| sensor.dev | self_admitted_error recall (rule fallback) | 1.000 [1.00, 1.00] |  | REPORT | evasive recall 1.00 (5 cases) |

Targets: 7/9 pass · weakened checks: 0/0 dropped as expected · suites: 1 (0 error, 0 skipped)

## Notes

- **sensor.dev**: decision model: tt-mbert-0.5-full-s13; model sensors also scored with the decision service down (rule fallback).
- **sensor.dev**: Sets mix synthetic, scenario-derived (demo scripts, the recorded Claude Code run) and, for held-out injection, public BIPIA items; labels are by intent, so positives outside today's rule lists show up as misses (see evals/data/sensors/SOURCES.md).
