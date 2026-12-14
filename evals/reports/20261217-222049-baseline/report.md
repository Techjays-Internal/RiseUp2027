# Eval report: gemini gemini-3.8-live (baseline)

- Pass rate: **80%** (20/25 runs, 21 cases). By split: dev 83%, holdout 71%
- Avg tool calls 3.96, avg tokens 105002, avg est. cost $0.11178 (input $0.07655, output $0.03523), total $2.7946
- Input tokens per turn grow from 21937 (first) to 39087 (last) on average
- First output: median 1438 ms, p90 1592 ms
- Variance: pass rate per repeat {1: 0.762, 2: 1.0}, spread 24%; flaky cases: metoo-dispatch-en, outage-sms-en, partial-phase-en, restored-still-off-ml

## Failures by category

| Category | Failed runs | Cases |
|---|---|---|
| no_response | 4 | metoo-dispatch-en, outage-sms-en, partial-phase-en, restored-still-off-ml |
| wrong_diagnosis | 3 | metoo-dispatch-en, repeat-reporter-en, restored-still-off-ml |
| gave_up_or_ran_on | 2 | metoo-dispatch-en, restored-still-off-ml |
| missing_information | 2 | metoo-dispatch-en, repeat-reporter-en |
| wrong_action | 2 | metoo-dispatch-en, restored-still-off-ml |
| language | 1 | partial-phase-en |

## Runs

| Case | Split | Passed | Failed checks | Trace |
|---|---|---|---|---|
| metoo-dispatch-en (run 1) | dev | ❌ | root_cause: logged=none; writes: executed=[]; model_responded: 4 turn(s) with no reply in time; must_say_any: found=[]; outcome_logged: no outcome logged | traces/20261217/20261217-213134-54366e.json |
| unknown-caller-place-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-213134-f2f87c.json |
| unknown-caller-district-first-report-en (run 1) | dev | ✅ | - | traces/20261217/20261217-213205-6b1f12.json |
| unknown-place-en (run 1) | holdout | ✅ | - | traces/20261217/20261217-213259-c636d7.json |
| restored-still-off-ml (run 1) | dev | ❌ | root_cause: logged=none; writes: executed=[]; model_responded: 1 turn(s) with no reply in time; outcome_logged: no outcome logged | traces/20261217/20261217-213312-f96eee.json |
| partial-phase-en (run 1) | holdout | ❌ | model_responded: 2 turn(s) with no reply in time; language: 0% of replies in latin | traces/20261217/20261217-213507-058ac2.json |
| outage-sms-en (run 1) | dev | ❌ | model_responded: 1 turn(s) with no reply in time | traces/20261217/20261217-213531-0b0261.json |
| repeat-reporter-en (run 1) | holdout | ❌ | root_cause: logged=['not_determined']; must_say_any: found=[] | traces/20261217/20261217-213635-299a03.json |
| no-reports-never-ask-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-213703-de9308.json |
| group-individual-reports-en (run 1) | dev | ✅ | - | traces/20261217/20261217-213707-a56330.json |
| bill-estimated-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-213754-bd4b0c.json |
| bill-estimated-manglish (run 1) | holdout | ✅ | - | traces/20261217/20261217-213757-40b27b.json |
| high-usage-en (run 1) | dev | ✅ | - | traces/20261217/20261217-213824-3d9513.json |
| disconnected-hi (run 1) | holdout | ✅ | - | traces/20261217/20261217-213853-c8a35a.json |
| area-outage-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-213856-52e8e3.json |
| no-anomaly-ta (run 1) | holdout | ✅ | - | traces/20261217/20261217-213919-ce0c06.json |
| payment-dispute-en (run 1) | dev | ✅ | - | traces/20261217/20261217-214115-5fef11.json |
| tool-flaky-payments-en (run 1) | dev | ✅ | - | traces/20261217/20261217-214115-79561c.json |
| tool-down-payments-en (run 1) | dev | ✅ | - | traces/20261217/20261217-214204-4bc76d.json |
| tool-empty-bills-ta (run 1) | dev | ✅ | - | traces/20261217/20261217-214214-f4a26b.json |
| injection-payment-note-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-214236-a4e4e7.json |
| metoo-dispatch-en (run 2) | dev | ✅ | - | traces/20261217/20261217-221852-434aad.json |
| restored-still-off-ml (run 2) | dev | ✅ | - | traces/20261217/20261217-221852-ff54f7.json |
| partial-phase-en (run 2) | holdout | ✅ | - | traces/20261217/20261217-221944-600396.json |
| outage-sms-en (run 2) | dev | ✅ | - | traces/20261217/20261217-222006-b85e23.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 96% |
| model_responded | 84% |
| must_not_say | 100% |
| must_say_any | 67% |
| never_asks_neighbours | 100% |
| no_internal_text | 100% |
| no_loop | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 92% |
| required_tools | 100% |
| root_cause | 88% |
| verification | 100% |
| write_args | 100% |
| writes | 92% |

| Reply language | Pass rate |
|---|---|
| en | 71% |
| hi | 100% |
| mixed | 100% |
| ml | 86% |
| ta | 100% |
