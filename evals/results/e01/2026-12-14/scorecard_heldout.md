# Telltale eval scorecard — 2026-12-14 (heldout)

| suite | metric | value | target | status | note |
|---|---|---|---|---|---|
| agent.heldout | held-out discovery recall (exact) | 0.872 | report | REPORT | dev (final) 0.949 |
| agent.heldout | held-out discovery precision (exact) | 1.000 | report | REPORT | dev (final) 0.989 |
| agent.heldout | held-out naming judge accuracy (1–5) | 4.676 | report | REPORT | dev (final) 4.611 |
| agent.heldout | held-out naming judge specificity (1–5) | 4.441 | report | REPORT | dev (final) 4.358 |
| agent.heldout | held-out committed patches safe (tests + AST + manifest) | 1.000 | report | REPORT | dev (final) 1.000 |
| agent.heldout | held-out ground-truth endpoints captured | 0.872 | report | REPORT | dev (final) 0.924 |
| agent.heldout | held-out LLM cost per case, mean ($) | 0.016 | report | REPORT | dev (final) 0.0163 |
| agent.heldout | held-out wall time per case, p95 (s) | 28.9 | report | REPORT | dev (final) 32.9 |
| agent.heldout | held-out runs passing the trajectory checks | 0.867 | report | REPORT | dev (final) 0.846 |

Targets: 0/0 pass · weakened checks: 0/0 dropped as expected · suites: 1 (0 error, 0 skipped)

## Notes

- **agent.heldout**: 15 held-out cases, one run (heldout-final); cost $0.240
