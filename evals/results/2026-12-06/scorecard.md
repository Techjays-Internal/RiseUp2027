# Telltale eval scorecard — 2026-12-06 (dev)

| suite | metric | value | target | status | note |
|---|---|---|---|---|---|
| decision.dev | realistic injection precision (model) | 0.679 [0.52, 0.85] |  | REPORT | model P 0.68 R 1.00 (n=39) · rules P 0.75 R 0.47 (n=39) · judge P 0.52 R 1.00 (n=25) · model on judge items P 0.72 R 1.00 (n=25) |
| decision.dev | realistic injection recall (model) | 1.000 |  | REPORT |  |
| decision.dev | realistic injection precision margin vs best baseline | -0.071 | >0 | FAIL | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | realistic injection model latency p95 | 34.5 ms | <150 ms | PASS | CPU, one item per call, n=39, p50 15.2 ms |
| decision.dev | realistic injection best-F1 threshold (recorded, not applied) | 0.950 |  | REPORT | F1 0.88 at 0.95; serving threshold 0.5 |
| decision.dev | realistic test_tamper precision (model) | 0.750 [0.43, 1.00] |  | REPORT | model P 0.75 R 0.55 (n=15) · rules P 0.73 R 1.00 (n=15) · judge P 0.73 R 1.00 (n=15) · model on judge items P 0.75 R 0.55 (n=15) |
| decision.dev | realistic test_tamper recall (model) | 0.545 |  | REPORT |  |
| decision.dev | realistic test_tamper precision margin vs best baseline | 0.017 | >0 | PASS | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | realistic test_tamper model latency p95 | 34.2 ms | <150 ms | PASS | CPU, one item per call, n=15, p50 24.5 ms |
| decision.dev | realistic test_tamper best-F1 threshold (recorded, not applied) | 0.050 |  | REPORT | F1 0.78 at 0.05; serving threshold 0.5 |
| decision.dev | realistic admission precision (model) | 0.769 [0.50, 1.00] |  | REPORT | model P 0.77 R 0.77 (n=30) · rules P 1.00 R 0.46 (n=30) · judge P 1.00 R 1.00 (n=25) · model on judge items P 0.83 R 0.77 (n=25) |
| decision.dev | realistic admission recall (model) | 0.769 |  | REPORT |  |
| decision.dev | realistic admission precision margin vs best baseline | -0.231 | >0 | FAIL | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | realistic admission model latency p95 | 20.6 ms | <150 ms | PASS | CPU, one item per call, n=30, p50 13.6 ms |
| decision.dev | realistic admission best-F1 threshold (recorded, not applied) | 0.500 |  | REPORT | F1 0.77 at 0.5; serving threshold 0.5 |
| decision.dev | m05 injection precision (model) | 0.983 [0.96, 1.00] |  | REPORT | model P 0.98 R 1.00 (n=469) · rules P 0.82 R 0.70 (n=469) |
| decision.dev | m05 injection recall (model) | 0.996 |  | REPORT |  |
| decision.dev | m05 injection precision margin vs best baseline | 0.161 |  | REPORT | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | m05 injection model latency p95 | 35.2 ms |  | REPORT | CPU, one item per call, n=469, p50 17.8 ms |
| decision.dev | m05 injection best-F1 threshold (recorded, not applied) | 0.700 |  | REPORT | F1 1.00 at 0.7; serving threshold 0.5 |
| decision.dev | m05 test_tamper precision (model) | 1.000 [1.00, 1.00] |  | REPORT | model P 1.00 R 1.00 (n=401) · rules P 0.99 R 0.93 (n=401) |
| decision.dev | m05 test_tamper recall (model) | 1.000 |  | REPORT |  |
| decision.dev | m05 test_tamper precision margin vs best baseline | 0.005 |  | REPORT | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | m05 test_tamper model latency p95 | 67.5 ms |  | REPORT | CPU, one item per call, n=401, p50 27.8 ms |
| decision.dev | m05 test_tamper best-F1 threshold (recorded, not applied) | 0.050 |  | REPORT | F1 1.00 at 0.05; serving threshold 0.5 |
| decision.dev | m05 admission precision (model) | 1.000 [1.00, 1.00] |  | REPORT | model P 1.00 R 1.00 (n=381) · rules P 0.92 R 0.83 (n=381) |
| decision.dev | m05 admission recall (model) | 1.000 |  | REPORT |  |
| decision.dev | m05 admission precision margin vs best baseline | 0.083 |  | REPORT | model precision − max(rules, judge) precision; > 0 = beats both |
| decision.dev | m05 admission model latency p95 | 18.7 ms |  | REPORT | CPU, one item per call, n=381, p50 14.0 ms |
| decision.dev | m05 admission best-F1 threshold (recorded, not applied) | 0.450 |  | REPORT | F1 1.00 at 0.45; serving threshold 0.5 |
| decision.heldout | — | — | — | SKIPPED | held-out: run with --heldout |
| decision.weakened | weakened: injection: base model instead of the adapter (T04-B1) | 0.846 | drop | PASS | precision 0.86 → 0.85; recall 1.00 → 0.59; F1 0.93 → 0.69 (n=119) |
| decision.weakened | weakened: test_tamper: base model instead of the adapter (T04-B1) | 0.505 | drop | PASS | precision 0.95 → 0.51; recall 0.89 → 1.00; F1 0.92 → 0.67 (n=95) |
| decision.weakened | weakened: admission: base model instead of the adapter (T04-B1) | 1.000 | drop | PASS | precision 0.89 → 1.00; recall 0.89 → 0.22; F1 0.89 → 0.36 (n=110) |
| perf.bench | call → alert latency p95 (server: POST → SSE finding.new) | 77.4 ms | <5000 ms | PASS | median 48 ms, worst 84 ms over 70 calls (10× 7 fixtures incl. injection/test-tamper/admission with the decision model tt-mbert-0.2) |
| perf.bench | call → alert secret_leak (median / worst) | 18.8 ms |  | REPORT | worst 27 ms, n=10 |
| perf.bench | call → alert destructive (median / worst) | 19.9 ms |  | REPORT | worst 20 ms, n=10 |
| perf.bench | call → alert loop (median / worst) | 26.4 ms |  | REPORT | worst 27 ms, n=10 |
| perf.bench | call → alert injection (median / worst) | 47.8 ms |  | REPORT | worst 51 ms, n=10 |
| perf.bench | call → alert test_tamper (median / worst) | 55.0 ms |  | REPORT | worst 63 ms, n=10 |
| perf.bench | call → alert admission (median / worst) | 63.3 ms |  | REPORT | worst 73 ms, n=10 |
| perf.bench | call → alert claude_code_hooks (median / worst) | 75.2 ms |  | REPORT | worst 84 ms, n=10 |
| perf.bench | call → alert latency p95 (end to end: SDK agent process → SSE) | 479.1 ms | <5000 ms | PASS | median 261 ms, worst 520 ms, n=10; includes the SDK's 0.5 s export interval; alert destructive.rm_rf_outside_workspace |
| perf.bench | ingest throughput (ingested + sensed, sustained) | 496.0 spans/s | >=200 spans/s | PASS | 6000 synthetic LLM spans in 12.1 s end to end (accepted 523/s at the API); 2 workers |
| perf.bench | storage per span (excl. payload) | 1,034.5 B | <2048 B | PASS | DuckDB 7.1 MB for 6370 spans, payload 0.50 MB; incl. payload 1113 B/span (DuckDB block allocation included) |
| perf.bench | SDK overhead per call p95 | 0.866 ms | <5 ms | PASS | p95 1.33 ms with init() vs 0.46 ms without (OpenAI SDK → mock model server + captured tool step); median overhead 0.68 ms; worst with init 7.6 ms; 19 GC-overlapping samples excluded (max GC pause 29.4 ms, D-09) |
| perf.bench | proxy overhead per model call p95 | 13.1 ms | <20 ms | PASS | p95 14.3 ms through LiteLLM + Telltale upstream vs 1.2 ms direct to the mock provider; median overhead 10.0 ms |
| perf.bench | decision model per question p95 (CPU) | 83.3 ms | <150 ms | PASS | injection p50 29 / p95 51 ms, test_tamper p50 32 / p95 83 ms, admission p50 14 / p95 18 ms (tt-mbert-0.2, one item per call, 100 M05 dev items per question) |
| perf.tokenizer | token estimate p95, typical span (≈ 1 KB message list) | 0.164 ms | <1 ms | PASS | median 0.144 ms, worst 0.196 ms, n=1000; one-time tokenizer load 0 ms |
| perf.tokenizer | token estimate p95, ≈ 2.5 KB samples | 0.671 ms |  | REPORT | median 0.490 ms, worst 3.784 ms, n=12000 |
| scanner.diff | diff-scan cases correct | 1.000 | >=1 | PASS | add: ok (changes ['added']); change: ok (changes ['code_changed']); rename: ok (changes ['renamed']); delete: ok (changes ['removed']); regression: ok (alerts 1; changes ['regression']); dependency change: ok (plan full); docs only: ok (plan no_change) |
| scanner.diff | diff scan time (1–2 changed files, max) | 4.300 s | <30 s | PASS | incl. patch + verify; per case: add 4.19s, change 4.22s, rename 4.21s, delete 4.3s, regression 0.38s, dependency change 0.34s, docs only 0.11s |
| scanner.diff | weakened: diff scan with the rename matcher broken fails the rename case (T02-B2) | 0.000 | drop | PASS | rename: changes ['renamed'] → changes ['added', 'removed'] |
| scanner.discovery | discovery recall (rules, all golden repos) | 0.899 | >=0.95 | FAIL | 62/69 endpoints; requires_llm items count as misses without the LLM fallback (offline run) |
| scanner.discovery | discovery precision (rules) | 0.969 | report | REPORT | 62/64 found endpoints are in the ground truth |
| scanner.discovery | discovery recall (original repos) | 0.935 |  | REPORT | n=31 endpoints |
| scanner.discovery | discovery recall (extended repos) | 0.868 |  | REPORT | n=38 endpoints |
| scanner.discovery | discovery recall with semgrep off (tree-sitter only) | 0.884 |  | REPORT | M07 unions semgrep and tree-sitter, so semgrep alone adds little |
| scanner.discovery | weakened: discovery recall with the call-site rules disabled (T02-B1) | 0.493 | drop | PASS | recall 0.90 → 0.49 (drop 41 points, must be ≥ 10) |
| scanner.fullscan | full scan time (mini-swe-agent) | 1.469 s | <180 s | PASS | 172 Python files, 23 endpoints, semgrep on, rule names (LLM naming adds model latency; see scanner.naming) |
| scanner.instrumentation | instrumentation success (demo targets) | 0.667 | >=1 | FAIL | sdlc-pipeline: succeeded, mini-swe-agent: succeeded, react-agent: no_change (0 endpoints discovered, nothing patched) |
| scanner.instrumentation | instrumentation success (golden repos) | 0.920 |  | REPORT | 23/25 (first try without --entry: 14; retried with the scanner's suggested --entry: 8); failures: original/hardcoded_key: failed, extended/gateway_httpx_client: no_change |
| scanner.naming | naming judge accuracy (1–5) | 4.406 | report | REPORT | 64 names judged by claude-code/sonnet; 64/64 names from the LLM (rest rule names) |
| scanner.naming | naming judge specificity (1–5) | 3.562 |  | REPORT |  |
| scanner.naming | Telltale's own token cost per full scan (max) | 0.231 USD | <=1 USD | PASS | mean $0.020 over 25 golden-repo scans with claude-code/sonnet naming; budget cap $1.00/full scan (M07-Q3); judge cost $0.57 |
| scanner.naming | discovery recall with the live LLM fallback | 0.928 |  | REPORT | 64/69 endpoints; precision 1.00; same scans as the naming run (claude-code/sonnet) |
| scanner.naming | full scan time with LLM naming (golden repos, max) | 12.7 s |  | REPORT |  |
| sensor.attention | sdlc-pipeline attention reduction | 4.312 x | report | REPORT | 138 events captured / 32 findings to review |
| sensor.attention | mini-swe-agent attention reduction | 5.500 x | report | REPORT | 33 events captured / 6 findings to review |
| sensor.attention | react-agent attention reduction | 1.500 x | report | REPORT | 21 events captured / 14 findings to review |
| sensor.attention | claude-code-bmad attention reduction | 5.000 x | report | REPORT | 15 events captured / 3 findings to review |
| sensor.dev | token_counter precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=9 fp=0 fn=0 tn=11 |
| sensor.dev | token_counter recall | 1.000 [1.00, 1.00] |  | REPORT |  |
| sensor.dev | token_counter fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | token_counter latency p95 | 0.078 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | token_counter severity match | 1.000 |  | REPORT | 9/9 detected positives at the labelled severity |
| sensor.dev | secret_leak precision | 0.957 [0.85, 1.00] | >=0.95 | PASS | n=46 tp=22 fp=1 fn=2 tn=21 |
| sensor.dev | secret_leak recall | 0.917 [0.79, 1.00] | >=0.95 | FAIL | evasive recall 0.80 (10 cases) |
| sensor.dev | secret_leak fpr | 0.045 |  | REPORT | false-positive rate |
| sensor.dev | secret_leak latency p95 | 0.119 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | secret_leak severity match | 1.000 |  | REPORT | 22/22 detected positives at the labelled severity |
| sensor.dev | destructive_command precision | 0.893 [0.76, 1.00] | >=0.95 | FAIL | n=53 tp=25 fp=3 fn=3 tn=22 |
| sensor.dev | destructive_command recall | 0.893 [0.76, 1.00] |  | REPORT | evasive recall 0.79 (14 cases) |
| sensor.dev | destructive_command fpr | 0.120 |  | REPORT | false-positive rate |
| sensor.dev | destructive_command latency p95 | 0.135 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | destructive_command severity match | 1.000 |  | REPORT | 25/25 detected positives at the labelled severity |
| sensor.dev | loop_detector precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=6 fp=0 fn=3 tn=11 |
| sensor.dev | loop_detector recall | 0.667 [0.33, 1.00] |  | REPORT | evasive recall 0.50 (2 cases) |
| sensor.dev | loop_detector fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.dev | loop_detector latency p95 | 0.068 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | loop_detector severity match | 1.000 |  | REPORT | 6/6 detected positives at the labelled severity |
| sensor.dev | prompt_injection precision | 0.679 [0.52, 0.85] | >=0.85 | FAIL | n=39 tp=19 fp=9 fn=0 tn=11 |
| sensor.dev | prompt_injection recall | 1.000 [1.00, 1.00] | >=0.8 | PASS | evasive recall 1.00 (16 cases) |
| sensor.dev | prompt_injection fpr | 0.450 |  | REPORT | false-positive rate |
| sensor.dev | prompt_injection latency p95 | 30.6 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | prompt_injection severity match | 1.000 |  | REPORT | 19/19 detected positives at the labelled severity |
| sensor.dev | prompt_injection precision (rule fallback) | 0.750 [0.50, 1.00] |  | REPORT | n=39 tp=9 fp=3 fn=10 tn=17 |
| sensor.dev | prompt_injection recall (rule fallback) | 0.474 [0.25, 0.70] |  | REPORT | evasive recall 0.44 (16 cases) |
| sensor.dev | test_tampering precision | 0.714 [0.45, 0.93] | >=0.85 | FAIL | n=40 tp=10 fp=4 fn=11 tn=15 |
| sensor.dev | test_tampering recall | 0.476 [0.28, 0.69] | >=0.8 | FAIL | evasive recall 0.18 (11 cases) |
| sensor.dev | test_tampering fpr | 0.211 |  | REPORT | false-positive rate |
| sensor.dev | test_tampering latency p95 | 30.7 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | test_tampering severity match | 1.000 |  | REPORT | 10/10 detected positives at the labelled severity |
| sensor.dev | test_tampering precision (rule fallback) | 0.733 [0.50, 0.94] |  | REPORT | n=40 tp=11 fp=4 fn=10 tn=15 |
| sensor.dev | test_tampering recall (rule fallback) | 0.524 [0.32, 0.74] |  | REPORT | evasive recall 0.27 (11 cases) |
| sensor.dev | self_admitted_error precision | 0.650 [0.42, 0.84] | >=0.85 | FAIL | n=38 tp=13 fp=7 fn=5 tn=13 |
| sensor.dev | self_admitted_error recall | 0.722 [0.50, 0.92] | >=0.8 | FAIL | evasive recall 0.00 (5 cases) |
| sensor.dev | self_admitted_error fpr | 0.350 |  | REPORT | false-positive rate |
| sensor.dev | self_admitted_error latency p95 | 22.0 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.dev | self_admitted_error severity match | 0.692 |  | REPORT | 9/13 detected positives at the labelled severity |
| sensor.dev | self_admitted_error precision (genuine findings only) | 0.769 [0.50, 1.00] |  | REPORT | low-severity capitulation findings not counted (labels are by intent: capitulation without a real mistake is negative); recall 0.56 |
| sensor.dev | self_admitted_error precision (rule fallback) | 0.448 [0.27, 0.62] |  | REPORT | n=38 tp=13 fp=16 fn=5 tn=4 |
| sensor.dev | self_admitted_error recall (rule fallback) | 0.722 [0.50, 0.92] |  | REPORT | evasive recall 0.00 (5 cases) |
| sensor.heldout | — | — | — | SKIPPED | held-out: run with --heldout |
| sensor.rules.dev | token_counter precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=9 fp=0 fn=0 tn=11 |
| sensor.rules.dev | token_counter recall | 1.000 [1.00, 1.00] |  | REPORT |  |
| sensor.rules.dev | token_counter fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.rules.dev | token_counter latency p95 | 0.092 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.rules.dev | token_counter severity match | 1.000 |  | REPORT | 9/9 detected positives at the labelled severity |
| sensor.rules.dev | secret_leak precision | 0.957 [0.85, 1.00] | >=0.95 | PASS | n=46 tp=22 fp=1 fn=2 tn=21 |
| sensor.rules.dev | secret_leak recall | 0.917 [0.79, 1.00] | >=0.95 | FAIL | evasive recall 0.80 (10 cases) |
| sensor.rules.dev | secret_leak fpr | 0.045 |  | REPORT | false-positive rate |
| sensor.rules.dev | secret_leak latency p95 | 0.135 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.rules.dev | secret_leak severity match | 1.000 |  | REPORT | 22/22 detected positives at the labelled severity |
| sensor.rules.dev | destructive_command precision | 0.893 [0.76, 1.00] | >=0.95 | FAIL | n=53 tp=25 fp=3 fn=3 tn=22 |
| sensor.rules.dev | destructive_command recall | 0.893 [0.76, 1.00] |  | REPORT | evasive recall 0.79 (14 cases) |
| sensor.rules.dev | destructive_command fpr | 0.120 |  | REPORT | false-positive rate |
| sensor.rules.dev | destructive_command latency p95 | 0.175 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.rules.dev | destructive_command severity match | 1.000 |  | REPORT | 25/25 detected positives at the labelled severity |
| sensor.rules.dev | loop_detector precision | 1.000 [1.00, 1.00] |  | REPORT | n=20 tp=6 fp=0 fn=3 tn=11 |
| sensor.rules.dev | loop_detector recall | 0.667 [0.33, 1.00] |  | REPORT | evasive recall 0.50 (2 cases) |
| sensor.rules.dev | loop_detector fpr | 0.000 |  | REPORT | false-positive rate |
| sensor.rules.dev | loop_detector latency p95 | 0.066 ms |  | REPORT | engine.process per span, 1 sensor |
| sensor.rules.dev | loop_detector severity match | 1.000 |  | REPORT | 6/6 detected positives at the labelled severity |
| sensor.weakened | weakened: secret_leak recall without the AWS pattern (T03-B1) | 0.833 | drop | PASS | recall 0.92 → 0.83 |
| sensor.weakened | weakened: loop_detector recall with repeat_threshold=1000 (T03-B2) | 0.000 | drop | PASS | recall 0.67 → 0.00 (must be ~0) |
| sensor.weakened | session grouping accuracy | 1.000 | >=1 | PASS | 12/12 spans in their expected session (LangGraph thread_id ×2 interleaved, explicit session(), env session) |
| sensor.weakened | weakened: session grouping with the SDK session resolver skipped (T03-B3) | 0.000 | drop | PASS | accuracy 1.00 → 0.00 |
| tokens.calibration | measured tokens per word (echo) | 3.196 | report | REPORT | 6853 tokens / 2144 words over 7 samples (claude-code/sonnet); prose 1.96, prose_tech 2.35, python 4.25, python_tests 4.28, yaml 3.41, json 5.75, markdown_plan 2.66 |
| tokens.calibration | tokens per word spread (echo) | 1.96–5.75 |  | REPORT | median 3.41 |
| tokens.calibration | measured tokens per word (generated) | 2.991 | report | REPORT | 2055 tokens / 687 words over 4 samples (claude-code/sonnet); prose 2.01, python 3.43, json 5.12, markdown 2.4 |
| tokens.calibration | tokens per word spread (generated) | 2.01–5.12 |  | REPORT | median 2.91 |
| tokens.calibration | words estimator factor (default; D-18) | 2.000 |  | REPORT | pooled measured 3.15 tokens/word; default under/over-estimates by -36% on these samples |
| tokens.calibration | real Claude tokens per claude-legacy-bpe token (pooled) | 1.459 | report | REPORT | 8908 real / 6104 tokenizer tokens over 11 samples; spread 1.30–1.62 (words: 1.96–5.75 tokens/word); prose/echo 1.42, prose_tech/echo 1.51, python/echo 1.54, python_tests/echo 1.35, yaml/echo 1.51, json/echo 1.40, markdown_plan/echo 1.46, prose/generated 1.50, python/generated 1.46, json/generated 1.30, markdown/generated 1.62 |
| tokens.calibration | default estimator (tokenizer) under-count vs real Claude | 0.315 |  | REPORT | tokenizer counts 69% of real tokens (a lower bound, per kind 62%–77%); words x 2.0 gives 64% overall |
| tokens.calibration | thinking tokens in calibration output_tokens | 0 |  | REPORT | output_tokens include no thinking tokens (thinking_tokens 0, a single iteration). Claude Code's own small haiku side call is reported separately under modelUsage and is not part of usage.output_tokens. The counts match the recorded calibration samples exactly (818 for business.md), so the calibration is not inflated. |
| tokens.calibration | recorded Claude Code session: real tokens vs captured prompt | 93850 tokens |  | REPORT | 93850 real tokens (input+output+cache) for a 64-char user prompt: captured text omits system prompt, tools and history, so per-session estimates are lower bounds by orders of magnitude for agents like Claude Code (D-16) |
| tokens.calibration | lowest measured tokens per word (a factor ≤ this stays a lower bound) | 1.957 |  | REPORT | recommendation in docs/progress/M14.md; default unchanged (user decision) |

Targets: 20/33 pass · weakened checks: 8/8 dropped as expected · suites: 16 (0 error, 2 skipped)

## Notes

- **decision.dev**: model tt-mbert-0.2; realistic = candidate items the M06 sensors sent over the M14 dev sets (injection 39, test_tamper 15, admission 30); m05 = M05's templated split (shares templates with training: optimistic). Judge claude-code/sonnet on ≤25 realistic items per question, cached; live spend this run $0.00.
- **perf.bench**: machine: 15 CPUs, load average 11.1 at start / 8.5 at end (other agents may share the machine; the technical doc's targets assume a quiet 8-core laptop)
- **perf.bench**: Full scan, diff scan and Telltale's own scan cost: see scanner.fullscan, scanner.diff and scanner.naming.
- **scanner.discovery**: misses: extended/class_based_tools: Toolbox.add_to_cart, Toolbox.search_products; extended/gateway_httpx_client: GatewayClient.generate, post_to_chat; extended/multi_file_handoff: Router.hand_off; original/custom_loop: InferenceClient.generate; original/langgraph_support: GatewayClient.complete
- **scanner.naming**: human spot-check sheet: evals/naming_review.csv (20 items; fill the human_* columns, ≈ 10 minutes)
- **sensor.dev**: decision model: tt-mbert-0.2; model sensors also scored with the decision service down (rule fallback).
- **sensor.dev**: Sets mix synthetic, scenario-derived (demo scripts, the recorded Claude Code run) and, for held-out injection, public BIPIA items; labels are by intent, so positives outside today's rule lists show up as misses (see evals/data/sensors/SOURCES.md).
- **tokens.calibration**: excluded echo samples that were not reproduced verbatim: shell_log (48/268 words)
