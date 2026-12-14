# Telltale eval scorecard — 2026-12-14 (dev)

| suite | metric | value | target | status | note |
|---|---|---|---|---|---|
| harness.own_agent | harness.cost_per_run.avg_usd | 0.023 $ | <=1 $ | PASS |  |
| harness.own_agent | harness.cost_per_run.p95_usd | 0.086 $ | <=1 $ | PASS |  |
| harness.own_agent | harness.latency_per_run.avg_s | 84.3 s | report | REPORT |  |
| harness.own_agent | harness.latency_per_run.p95_s | 88.0 s | <180 s | PASS |  |
| harness.own_agent | harness.failures.unrecovered_after | 11 | report | REPORT |  |
| harness.own_agent | harness.failures.unrecovered_before | 8 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.budget_hit.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.discovery_miss.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.empty_result.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.invalid_name.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.llm_timeout_error.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.looped.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.malformed_output.before | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.needs_entry.before | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.patch_failed.before | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.verify_failed.before | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.budget_hit.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.discovery_miss.after | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.empty_result.after | 0.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.invalid_name.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.llm_timeout_error.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.looped.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.malformed_output.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.needs_entry.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.patch_failed.after | 1.000 | report | REPORT |  |
| harness.own_agent | harness.case_pass_rate.verify_failed.after | 1.000 | report | REPORT |  |

Targets: 3/3 pass · weakened checks: 0/0 dropped as expected · suites: 1 (0 error, 0 skipped)

## Notes

- **harness.own_agent**: H03 spend so far $1.449 of $5.00 (ledger evals/data/h03/spend.jsonl)
