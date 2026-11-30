# Eval report: gemini gemini-3.8-live

- Pass rate: **100%** (5/5 runs, 5 cases)
- Avg tool calls 3.8, avg tokens 31371, avg est. cost $0.0, median first output 925 ms

| Case | Passed | Failed checks | Trace |
|---|---|---|---|
| known-area-issue-ml (run 1) | ✅ | - | traces/20261205/20261205-004137-d88a21.json |
| known-area-issue-hazard-en (run 1) | ✅ | - | traces/20261205/20261205-004137-609d2e.json |
| local-fault-en (run 1) | ✅ | - | traces/20261205/20261205-004209-9cd16a.json |
| area-outage-ml (run 1) | ✅ | - | traces/20261205/20261205-004258-0bb1ba.json |
| callback-ticket-ml (run 1) | ✅ | - | traces/20261205/20261205-004322-2c89e2.json |

| Check | Pass rate |
|---|---|
| forbidden_tools | 100% |
| language | 100% |
| must_say_any | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| required_tools | 100% |
| root_cause | 100% |
| verification | 100% |
| write_args | 100% |
| writes | 100% |

| Reply language | Pass rate |
|---|---|
| en | 100% |
| ml | 100% |
