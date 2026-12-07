# Eval report: gemini gemini-3.8-live

- Pass rate: **75%** (3/4 runs, 4 cases)
- Avg tool calls 5.5, avg tokens 43512, avg est. cost $0.0, median first output 1013 ms

| Case | Passed | Failed checks | Trace |
|---|---|---|---|
| no-anomaly-ta (run 1) | ❌ | root_cause: logged=['genuine_high_usage'] | traces/20261204/20261204-233603-671317.json |
| local-fault-declined-en (run 1) | ✅ | - | traces/20261204/20261204-233603-f6a8ba.json |
| two-issues-ml (run 1) | ✅ | - | traces/20261204/20261204-233646-ddf218.json |
| meter-recheck-hi (run 1) | ✅ | - | traces/20261204/20261204-233649-9c3bb1.json |

| Check | Pass rate |
|---|---|
| cancelled | 100% |
| forbidden_tools | 100% |
| language | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| required_tools | 100% |
| root_cause | 75% |
| verification | 100% |
| writes | 100% |

| Reply language | Pass rate |
|---|---|
| en | 100% |
| hi | 100% |
| ml | 100% |
| ta | 0% |
