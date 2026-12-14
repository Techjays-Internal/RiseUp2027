# What Week 2 cost (sandbox 400573394578, 10 Dec 2026)

Up and down times are from `evidence/approvals/`. Prices are AWS on-demand list prices for
us-east-1 (Price List API, read 2026-12-10) and the Gemini prices in `gateway/routes.yaml`.
Cost Explorer lags about a day, so this is computed, not read from the bill; check it against
Cost Explorer (filter: linked account 400573394578) on 11 Dec.

| Item | Running | Rate | Cost |
|---|---|---|---:|
| Serving host c7g.2xlarge (CPU only, no GPU) | 05:56 to 08:07 UTC, 2.18 h | $0.29 / h | $0.63 |
| BOS staging host t4g.medium | 05:53 to 08:09 UTC, 2.27 h | $0.0336 / h | $0.08 |
| Two public IPv4 addresses | about 2.2 h each | $0.005 / h each | $0.02 |
| Two 30 GB gp3 root disks | about 2.2 h each | $0.08 / GB-month | $0.01 |
| Gemini API (both comparison models, every run) | 17,809 gateway requests | token prices | $0.54 (gateway's own `CostUSD` metric) |
| Gemini calls before the gateway published metrics (tests, a few dozen) | | | under $0.01 |
| CloudWatch: about 30 custom metrics for about 1.5 h, 3 alarms, 1 dashboard | | prorated | about $0.02 |
| Fine-tuning | the lead's Mac, about 25 minutes | | $0 |
| **Total for the day** | | | **about $1.30** |

Left after teardown: the state bucket and the artifacts bucket (2.1 GB: the two model files,
the adapter and the release bundles), about $0.05 a month; the $75 account budget (free).
No GPU was used: the sandbox has no GPU quota (DECISIONS.md D23).
