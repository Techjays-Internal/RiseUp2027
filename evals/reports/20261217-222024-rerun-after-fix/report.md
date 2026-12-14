# Eval report: gemini gemini-3.8-live (rerun-after-fix)

- Pass rate: **100%** (4/4 runs, 4 cases). By split: dev 100%, holdout 100%
- Avg tool calls 4.25, avg tokens 113449, avg est. cost $0.11753 (input $0.08292, output $0.03461), total $0.4701
- Input tokens per turn grow from 24970 (first) to 46634 (last) on average
- First output: median 1274 ms, p90 1318 ms

## Failures by category

| Category | Failed runs | Cases |
|---|---|---|
| none | 0 | - |

## Runs

| Case | Split | Passed | Failed checks | Trace |
|---|---|---|---|---|
| metoo-dispatch-en (run 1) | dev | ✅ | - | traces/20261217/20261217-221852-434aad.json |
| restored-still-off-ml (run 1) | dev | ✅ | - | traces/20261217/20261217-221852-ff54f7.json |
| partial-phase-en (run 1) | holdout | ✅ | - | traces/20261217/20261217-221944-600396.json |
| outage-sms-en (run 1) | dev | ✅ | - | traces/20261217/20261217-222006-b85e23.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 100% |
| model_responded | 100% |
| must_say_any | 100% |
| never_asks_neighbours | 100% |
| no_internal_text | 100% |
| no_loop | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| required_tools | 100% |
| root_cause | 100% |
| write_args | 100% |
| writes | 100% |

| Reply language | Pass rate |
|---|---|
| en | 100% |
| ml | 100% |
