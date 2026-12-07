# Eval report: gemini gemini-3.8-live

- Pass rate: **100%** (4/4 runs, 4 cases)
- Avg tool calls 4.75, avg tokens 48322, avg est. cost $0.0, median first output 844 ms

| Case | Passed | Failed checks | Trace |
|---|---|---|---|
| metoo-dispatch-en (run 1) | ✅ | - | traces/20261205/20261205-034042-4d8672.json |
| unknown-caller-place-ml (run 1) | ✅ | - | traces/20261205/20261205-034042-64ce3f.json |
| unknown-caller-district-first-report-en (run 1) | ✅ | - | traces/20261205/20261205-034109-bd5dc0.json |
| restored-still-off-ml (run 1) | ✅ | - | traces/20261205/20261205-034111-d61733.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 100% |
| must_say_any | 100% |
| no_internal_text | 100% |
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
