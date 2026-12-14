# Telltale eval scorecard — 2026-12-14 (dev)

| suite | metric | value | target | status | note |
|---|---|---|---|---|---|
| agent.dev | baseline discovery recall (exact) | 0.949 | report | REPORT | 3 runs: 0.949, 0.949, 0.949; stdev 0.000 |
| agent.dev | final discovery recall (exact) | 0.949 |  | REPORT | 1 run(s): 0.949 |
| agent.dev | baseline discovery precision (exact) | 0.989 | report | REPORT | 3 runs: 0.989, 0.989, 0.989; stdev 0.000 |
| agent.dev | final discovery precision (exact) | 0.989 |  | REPORT | 1 run(s): 0.989 |
| agent.dev | baseline naming judge accuracy (1–5) | 4.519 | report | REPORT | 3 runs: 4.526, 4.526, 4.505; stdev 0.012 |
| agent.dev | final naming judge accuracy (1–5) | 4.611 |  | REPORT | 1 run(s): 4.611 |
| agent.dev | baseline naming judge specificity (1–5) | 4.200 | report | REPORT | 3 runs: 4.232, 4.221, 4.147; stdev 0.046 |
| agent.dev | final naming judge specificity (1–5) | 4.358 |  | REPORT | 1 run(s): 4.358 |
| agent.dev | baseline committed patches safe (tests + AST + manifest) | 1.000 | report | REPORT | 3 runs: 1.000, 1.000, 1.000; stdev 0.000 |
| agent.dev | final committed patches safe (tests + AST + manifest) | 1.000 |  | REPORT | 1 run(s): 1.000 |
| agent.dev | baseline ground-truth endpoints captured | 0.924 | report | REPORT | 3 runs: 0.924, 0.924, 0.924; stdev 0.000 |
| agent.dev | final ground-truth endpoints captured | 0.924 |  | REPORT | 1 run(s): 0.924 |
| agent.dev | baseline LLM cost per case, mean ($) | 0.020 | report | REPORT | 3 runs: 0.0231, 0.0179, 0.0182; stdev 0.0030 |
| agent.dev | final LLM cost per case, mean ($) | 0.016 |  | REPORT | 1 run(s): 0.0163 |
| agent.dev | baseline wall time per case, p95 (s) | 19.5 | report | REPORT | 3 runs: 19.9, 19.3, 19.3; stdev 0.4 |
| agent.dev | final wall time per case, p95 (s) | 32.9 |  | REPORT | 1 run(s): 32.9 |
| agent.dev | baseline runs passing the trajectory checks | 0.846 | report | REPORT | 3 runs: 0.846, 0.846, 0.846; stdev 0.000 |
| agent.dev | final runs passing the trajectory checks | 0.846 |  | REPORT | 1 run(s): 0.846 |
| agent.dev | weakened: naming with no LLM (rules only) → naming judge accuracy (1–5) drops | 4.326 | drop | PASS | 4.519 → 4.326 (drop 0.193, needed > 0.100; vs live baseline mean) |
| agent.dev | weakened: discovery call-site rules disabled (a disabled tool) → discovery recall (exact) drops | 0.545 | drop | PASS | 0.929 → 0.545 (drop 0.384, needed > 0.100; vs offline rules-only reference) |
| agent.dev | weakened: broken patch planner (decorates the wrong function) → ground-truth endpoints captured drops | 0.587 | drop | PASS | 0.924 → 0.587 (drop 0.337, needed > 0.100; vs offline rules-only reference) |
| agent.dev | change C1a: naming judge specificity (1–5) | 4.432 |  | REPORT | naming prompt v2: name the model-call endpoint by its purpose, not 'call_llm': 4.200 → 4.432; reverted; regressions: efficiency.cost_mean 0.0197 → 0.0565 |
| agent.dev | change C1b: naming judge specificity (1–5) | 4.358 |  | REPORT | naming prompt v3: v2 + the 40-character budget spelled out (agent prefix included): 4.200 → 4.358; kept; regressions: none |
| agent.dev | change C2: discovery recall (exact) | 0.960 |  | REPORT | discovery: tools whose schemas are built by a helper (TOOLS = [_schema('name', ...)]), incl. methods: 0.929 → 0.960; kept; regressions: none |
| agent.dev | naming judge agreement with hand labels (|Δ| ≤ 1, accuracy) | — |  | REPORT | pending: user labels |

Targets: 0/0 pass · weakened checks: 3/3 dropped as expected · suites: 1 (0 error, 0 skipped)

## Notes

- **agent.dev**: baseline: 3 live dev runs × 39 cases, naming cost $2.307 in total
