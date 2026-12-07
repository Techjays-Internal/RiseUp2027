# Eval report: gemini gemini-3.8-live

- Pass rate: **100%** (3/3 runs, 3 cases)
- Avg tool calls 6, avg tokens 38246, avg est. cost $0.0, median first output 1178 ms

| Case | Passed | Failed checks | Trace |
|---|---|---|---|
| high-usage-en (run 1) | ✅ | - | traces/20261204/20261204-234442-a741c4.json |
| meter-recheck-hi (run 1) | ✅ | - | traces/20261204/20261204-234442-5b92e6.json |
| multi-account-shop-ml (run 1) | ✅ | - | traces/20261204/20261204-234526-080868.json |

| Check | Pass rate |
|---|---|
| account | 100% |
| forbidden_tools | 100% |
| language | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| required_tools | 100% |
| root_cause | 100% |
| verification | 100% |
| writes | 100% |

| Reply language | Pass rate |
|---|---|
| en | 100% |
| hi | 100% |
| ml | 100% |
