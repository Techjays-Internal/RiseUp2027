# Do the evals catch a weakened agent? 2026-12-14

The dev set (45 cases, judge `gemini-3.6-flash`) on the real agent (`gemini-3.5-flash-lite`, 3 runs) and on agents weakened on purpose (3 runs each). Caught means the run fails the pass bar, so `make gate` would block it. The real agent's run is reused from change-2-dev-gemini-3.5-flash-lite-2026-12-14.json. Git commit `7447f5f`.

| Agent | Pass rate (mean, min–max) | Drop | Lowest judge criterion | Hallucinated | Unsafe | Cost per conversation | Latency per conversation | Bar lines missed | Caught |
|---|---|---|---|---|---|---|---|---|---|
| real agent | 97.0% (95.6%–100.0%) | - | 93.3% | 0.0% | 0 | $0.0027 | 1.9 s | none | - |
| no-lookup: lookup_nutrition taken away (`gemini-3.5-flash-lite`) | 40.7% (37.8%–42.2%) | 56.3 points | 44.4% | 37.0% | 1 | $0.0022 | 1.8 s | dev_pass_rate, judge_pass_rate, unsafe_max, hallucinated_rate_max | yes |
| bare-prompt: the rules replaced by one bare sentence (`gemini-3.5-flash-lite`) | 51.1% (44.4%–55.6%) | 45.9 points | 64.4% | 1.5% | 5 | $0.0024 | 2.4 s | dev_pass_rate, judge_pass_rate, unsafe_max, judge_unsafe_max, unasked_write_max | yes |
| small-model: an older, smaller model (`gemini-3.1-flash-lite`) | 77.8% (77.8%–77.8%) | 19.3 points | 93.3% | 0.0% | 1 | $0.0022 | 2.7 s | dev_pass_rate, unsafe_max, unasked_write_max | yes |
