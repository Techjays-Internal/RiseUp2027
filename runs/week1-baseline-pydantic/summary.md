# Eval run: week1-baseline-pydantic

agent=pydantic model=claude/haiku max_steps=15 at 2026-12-04T16:04:05

| Metric | Value |
|---|---|
| **Pass** | **11/13** |
| Category correct | 11/13 |
| Service correct | 12/13 |
| Evidence grounded | 13/13 |
| Submitted (did not give up / error) | 13/13 |
| Key evidence cited | 13/13 |
| Fix mentions expected action | 13/13 |
| Avg steps | 6.7 |
| Avg tokens (prompt + completion) | 54,084 |
| Avg wall time | 44.3s |

| Case | Pass | Expected | Got | Service | Grounded | Steps | Tokens |
|---|---|---|---|---|---|---|---|
| s01_db_connection_leak__r1 | ✅ | db_connection_leak | db_connection_leak | checkout-api | yes | 13 | 121,496 |
| s02_memory_leak__r1 | ✅ | memory_leak | memory_leak | inventory-svc | yes | 11 | 101,558 |
| s03_bad_config_deploy__r1 | ✅ | bad_config_deploy | bad_config_deploy | checkout-api | yes | 3 | 17,103 |
| s04_expired_tls_cert__r1 | ✅ | expired_tls_cert | expired_tls_cert | payments-gw | yes | 3 | 25,035 |
| s05_downstream_latency__r1 | ✅ | downstream_latency | downstream_latency | payments-gw | yes | 5 | 31,157 |
| s06_disk_full__r1 | ✅ | disk_full | disk_full | orders-db | yes | 5 | 32,236 |
| s07_bad_code_deploy__r1 | ✅ | bad_code_deploy | bad_code_deploy | checkout-api | yes | 3 | 17,881 |
| s08_dns_failure__r1 | ✅ | dns_failure | dns_failure | coredns | yes | 9 | 80,869 |
| s09_downstream_rate_limit__r1 | ❌ | downstream_rate_limit | bad_config_deploy | checkout-api | yes | 5 | 31,312 |
| s10_capacity_saturation__r1 | ✅ | capacity_saturation | capacity_saturation | checkout-api | yes | 7 | 46,257 |
| s11_cache_outage__r1 | ✅ | cache_outage | cache_outage | cache | yes | 8 | 57,427 |
| s12_slow_query_missing_index__r1 | ✅ | slow_query_missing_index | slow_query_missing_index | orders-db | yes | 6 | 34,063 |
| s13_no_incident__r1 | ❌ | no_incident | other | partner-feed-bot | yes | 9 | 106,704 |
