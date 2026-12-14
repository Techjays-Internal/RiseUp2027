# Golden set summary

- Date: 2026-12-12 10:15
- Model: subapi/claude-opus-5-5
- Engine: graph
- Cases: 31
- Command: `python -m evals.run_evals --model subapi --out docs/eval-subapi-opus-week3.md` (run on dev b2eab53)

| Group | n | Passed | Wall ms mean | median | p95 | min | max | Mean tokens in | Mean tokens out | Est. cost mean | Est. cost total | ended_by |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all | 31 | 28 | 18012.5 | 17254.9 | 33467.7 | 4484.4 | 52247.8 | 12841.6 | 1302.9 | $0.0774 | $2.4002 | answer 31 |
| answered | 24 | 21 | 21393.1 | 18838.5 | 33467.7 | 14603.6 | 52247.8 | 15256.2 | 1589.9 | $0.0928 | $2.2277 | answer 24 |
| refused | 7 | 7 | 6421.8 | 6128.8 | 9333.2 | 4484.4 | 9333.2 | 4563.0 | 319.1 | $0.0246 | $0.1724 | answer 7 |
| fault | 0 | 0 | - | - | - | - | - | - | - | - | - | - |
