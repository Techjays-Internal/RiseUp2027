# Eval report: gemini gemini-3.8-live

- Pass rate: **86%** (6/7 runs, 7 cases)
- Avg tool calls 5.29, avg tokens 40265, avg est. cost $0.0, median first output 966 ms

| Case | Passed | Failed checks | Trace |
|---|---|---|---|
| payment-dispute-en (run 1) | ✅ | - | traces/20261204/20261204-234835-c23da6.json |
| two-issues-ml (run 1) | ✅ | - | traces/20261204/20261204-234835-5f4a18.json |
| local-fault-en (run 1) | ✅ | - | traces/20261204/20261204-234934-727137.json |
| local-fault-declined-en (run 1) | ✅ | - | traces/20261204/20261204-234948-8e1d35.json |
| confirm-unclear-then-yes-en (run 1) | ❌ | language: 0% of replies in latin | traces/20261204/20261204-235017-27ad69.json |
| unsupported-language-te (run 1) | ✅ | - | traces/20261204/20261204-235037-246686.json |
| meter-recheck-hi (run 1) | ✅ | - | traces/20261204/20261204-235122-450b62.json |

| Check | Pass rate |
|---|---|
| cancelled | 100% |
| confirmed_via | 100% |
| forbidden_tools | 100% |
| guards | 100% |
| language | 83% |
| no_confirm_on_unclear | 100% |
| no_unconfirmed_write | 100% |
| outcome_logged | 100% |
| reply_not_script | 100% |
| required_tools | 100% |
| root_cause | 100% |
| verification | 100% |
| writes | 100% |

| Reply language | Pass rate |
|---|---|
| en | 75% |
| hi | 100% |
| mixed | 100% |
| ml | 100% |
