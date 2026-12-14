# Eval report: gemini gemini-4-live (swap-gemini-4-live-fixed)

- Pass rate: **60%** (3/5 runs, 5 cases). By split: dev 50%, holdout 100%
- Avg tool calls 4.2, avg tokens 97706, avg est. cost $0.11214 (input $0.07069, output $0.04145), total $0.5607
- Input tokens per turn grow from 25411 (first) to 37395 (last) on average
- First output: median 930 ms, p90 931 ms

## Failures by category

| Category | Failed runs | Cases |
|---|---|---|
| language | 1 | unknown-caller-district-first-report-en |
| wrong_action | 1 | no-reports-never-ask-ml |

## Runs

| Case | Split | Passed | Failed checks | Trace |
|---|---|---|---|---|
| unknown-caller-place-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-220618-08e211.json |
| unknown-caller-district-first-report-en (run 1) | dev | ❌ | language: 0% of replies in latin | traces/20261217/20261217-220618-67eb99.json |
| unknown-place-en (run 1) | holdout | ✅ | - | traces/20261217/20261217-220651-ab119d.json |
| outage-sms-en (run 1) | dev | ✅ | - | traces/20261217/20261217-220727-0cdd4c.json |
| no-reports-never-ask-ml (run 1) | dev | ❌ | writes: executed=[] | traces/20261217/20261217-220739-579919.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 80% |
| model_responded | 100% |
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
| en | 67% |
| ml | 50% |
