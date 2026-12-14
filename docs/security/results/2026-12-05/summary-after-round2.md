# Security scan summary (after-round2)

| Tool | critical | high | medium | low | info | accepted | fixture |
|---|---|---|---|---|---|---|---|
| checkov | 0 | 0 | 0 | 0 | 0 | 20 | 0 |
| manual | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| staticcheck | 0 | 0 | 0 | 0 | 6 | 0 | 0 |
| trivy | 0 | 0 | 2 | 0 | 0 | 19 | 56 |

gosec findings suppressed in code with a #nosec reason: 95

| Category | Points | Score | Score without paths under concurrent change |
|---|---|---|---|
| dependencies | 0 | 100 | 100 |
| code | 2 | 98 | 98 |
| secrets | 0 | 100 | 100 |
| iac | 45 | 55 | 67 |
| ci | 0 | 100 | 100 |
| **overall** | | **90.6** | **93.0** |

Open high/critical findings (not fixed, not accepted): 0
