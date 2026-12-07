# Eval run: week1-baseline-langgraph

agent=langgraph model=claude/haiku max_steps=15 at 2026-12-04T15:58:51

| Metric | Value |
|---|---|
| **Pass** | **8/13** |
| Category correct | 9/13 |
| Service correct | 10/13 |
| Evidence grounded | 10/13 |
| Submitted (did not give up / error) | 11/13 |
| Key evidence cited | 11/13 |
| Fix mentions expected action | 10/13 |
| Avg steps | 7.7 |
| Avg tokens (prompt + completion) | 74,910 |
| Avg wall time | 54.2s |

| Case | Pass | Expected | Got | Service | Grounded | Steps | Tokens |
|---|---|---|---|---|---|---|---|
| s01_db_connection_leak__r1 | ✅ | db_connection_leak | db_connection_leak | checkout-api | yes | 10 | 89,023 |
| s02_memory_leak__r1 | ✅ | memory_leak | memory_leak | inventory-svc | yes | 10 | 96,906 |
| s03_bad_config_deploy__r1 | ❌ | bad_config_deploy | bad_config_deploy | checkout-api | no | 3 | 14,669 |
| s04_expired_tls_cert__r1 | ❌ | expired_tls_cert | None | None | no | 2 | 3,475 |
| s05_downstream_latency__r1 | ✅ | downstream_latency | downstream_latency | payments-gw | yes | 5 | 32,843 |
| s06_disk_full__r1 | ✅ | disk_full | disk_full | orders-db | yes | 13 | 137,163 |
| s07_bad_code_deploy__r1 | ✅ | bad_code_deploy | bad_code_deploy | checkout-api | yes | 4 | 27,226 |
| s08_dns_failure__r1 | ✅ | dns_failure | dns_failure | coredns | yes | 13 | 152,056 |
| s09_downstream_rate_limit__r1 | ❌ | downstream_rate_limit | bad_config_deploy | checkout-api | yes | 6 | 39,297 |
| s10_capacity_saturation__r1 | ✅ | capacity_saturation | capacity_saturation | checkout-api | yes | 7 | 58,580 |
| s11_cache_outage__r1 | ✅ | cache_outage | cache_outage | cache | yes | 6 | 37,510 |
| s12_slow_query_missing_index__r1 | ❌ | slow_query_missing_index | None | None | no | 6 | 30,835 |
| s13_no_incident__r1 | ❌ | no_incident | other | partner-feed-bot (external client of checkout-api) | yes | 15 | 254,246 |
