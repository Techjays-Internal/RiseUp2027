# Eval report: gemini gemini-4-live (swap-gemini-4-live)

- Pass rate: **0%** (0/5 runs, 5 cases). By split: dev 0%, holdout 0%
- Avg tool calls 3.8, avg tokens 74189, avg est. cost $0.09108 (input $0.05328, output $0.0378), total $0.4554
- Input tokens per turn grow from 31118 (first) to 25423 (last) on average
- First output: median 997 ms, p90 1208 ms

## Failures by category

| Category | Failed runs | Cases |
|---|---|---|
| no_response | 5 | no-reports-never-ask-ml, outage-sms-en, unknown-caller-district-first-report-en, unknown-caller-place-ml, unknown-place-en |
| language | 1 | unknown-caller-district-first-report-en |
| wrong_action | 1 | unknown-caller-district-first-report-en |

## Runs

| Case | Split | Passed | Failed checks | Trace |
|---|---|---|---|---|
| unknown-caller-place-ml (run 1) | dev | ❌ | model_responded: 1 turn(s) with no reply in time | traces/20261217/20261217-215734-ba2aff.json |
| unknown-caller-district-first-report-en (run 1) | dev | ❌ | writes: executed=[]; model_responded: 1 turn(s) with no reply in time; language: 0% of replies in latin | traces/20261217/20261217-215734-9b8de7.json |
| unknown-place-en (run 1) | holdout | ❌ | model_responded: 1 turn(s) with no reply in time | traces/20261217/20261217-215843-66b4de.json |
| outage-sms-en (run 1) | dev | ❌ | model_responded: 1 turn(s) with no reply in time | traces/20261217/20261217-215907-528c62.json |
| no-reports-never-ask-ml (run 1) | dev | ❌ | model_responded: 1 turn(s) with no reply in time | traces/20261217/20261217-215948-ea0453.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 80% |
| model_responded | 0% |
| must_not_say | 100% |
| must_say_any | 100% |
| never_asks_neighbours | 100% |
| no_internal_text | 100% |
| no_loop | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| root_cause | 100% |
| write_args | 100% |
| writes | 80% |

| Reply language | Pass rate |
|---|---|
| en | 0% |
| ml | 0% |
