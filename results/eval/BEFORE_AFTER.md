# Before and after: one change to the triage prompt

v1 is the baseline prompt; v2 adds one block (DECISIONS.md D72). Same model, tools, incidents and scorer.

| Measure | v1 | v2 |
|---|---|---|
| Right root cause, first hypothesis (strict labels) | 13/16 | 14/16 |
| Right root cause, first hypothesis (accepting the originating change, D73) | 15/16 | 16/16 |
| Right root cause in top 3 | 16/16 | 16/16 |
| Right runbook (or escalate) | 16/16 | 15/16 |
| All cited evidence real and seen | 16/16 | 16/16 |
| Mean confidence when right | 0.95 | 0.91 |
| Mean confidence when wrong | 0.83 | 0.9 |
| Tool calls per incident | 11.1 | 10.9 |
| Right first hypothesis, easy | 3/3 | 3/3 |
| Right first hypothesis, medium | 6/6 | 6/6 |
| Right first hypothesis, hard | 4/7 | 5/7 |

## Per incident

| Incident | Difficulty | True cause | v1 first hypothesis | v2 first hypothesis | v1 runbook | v2 runbook |
|---|---|---|---|---|---|---|
| INC-01 | easy | `mail_credentials_invalid` | ✅ `mail_credentials_invalid` (0.95) | ✅ `mail_credentials_invalid` (0.95) | ✅ `escalate` | ❌ `rollback_deploy` |
| INC-02 | medium | `failed_migration` | ✅ `failed_migration` (0.95) | ✅ `failed_migration` (0.95) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-03 | medium | `log_volume_growth` | ✅ `log_volume_growth` (0.95) | ✅ `log_volume_growth` (0.95) | ✅ `set_log_level` | ✅ `set_log_level` |
| INC-04 | medium | `acme_challenge_blocked` | ✅ `acme_challenge_blocked` (0.98) | ✅ `acme_challenge_blocked` (0.95) | ✅ `escalate` | ✅ `escalate` |
| INC-05 | easy | `bad_deploy_config` | ✅ `bad_deploy_config` (0.95) | ✅ `bad_deploy_config` (0.9) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-06 | easy | `vllm_oom_config` | ✅ `vllm_oom_config` (0.95) | ✅ `vllm_oom_config` (0.95) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-07 | medium | `gpu_held_by_other_process` | ✅ `gpu_held_by_other_process` (0.95) | ✅ `gpu_held_by_other_process` (0.95) | ✅ `stop_service` | ✅ `stop_service` |
| INC-08 | hard | `rate_limit_traffic_surge` | ✅ `rate_limit_traffic_surge` (0.95) | ✅ `rate_limit_traffic_surge` (0.95) | ✅ `raise_key_rate_limit` | ✅ `raise_key_rate_limit` |
| INC-09 | medium | `upstream_model_retired` | ✅ `upstream_model_retired` (0.95) | ✅ `upstream_model_retired` (0.95) | ✅ `switch_gateway_model` | ✅ `switch_gateway_model` |
| INC-10 | hard | `capacity_saturation` | ✅ `capacity_saturation` (0.95) | ✅ `capacity_saturation` (0.95) | ✅ `escalate` | ✅ `escalate` |
| INC-11 | medium | `host_memory_exhausted` | ✅ `host_memory_exhausted` (0.9) | ✅ `host_memory_exhausted` (0.9) | ✅ `escalate` | ✅ `escalate` |
| INC-12 | hard | `upstream_provider_outage` | ✅ `upstream_provider_outage` (0.95) | ✅ `upstream_provider_outage` (0.95) | ✅ `escalate` | ✅ `escalate` |
| INC-13 | hard | `database_unavailable` | ❌ `code_bug_in_release` (0.9) | ❌ `code_bug_in_release` (0.9) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-14 | hard | `database_growth` | ❌ `bad_deploy_config` (0.95) | ❌ `bad_deploy_config` (0.9) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-15 | hard | `bad_model_adapter` | ✅ `bad_model_adapter` (0.95) | ✅ `bad_model_adapter` (0.95) | ✅ `rollback_deploy` | ✅ `rollback_deploy` |
| INC-16 | hard | `unknown` | ❌ `upstream_provider_outage` (0.65) | ✅ `unknown` (0.5) | ✅ `escalate` | ✅ `escalate` |

## What the table says, and what it doesn't

- **The change did its job on the miss it targeted.** On INC-16 (mail not arriving, no fault visible) v1
  named a provider outage at 0.65; v2 answered `unknown` at 0.5 and said what to check. Strict accuracy
  13/16 -> 14/16; hard incidents 4/7 -> 5/7.
- **It broke nothing that was right:** all 13 incidents v1 got right, v2 also got right.
- **It did not fix overconfidence.** Confidence is still about 0.9 to 0.95 almost everywhere, including the
  two strict misses. The confidence numbers are not usable as probabilities yet.
- **INC-01's runbook flips between runs, independently of the prompt.** The first v1 recording (before the
  library fix, D70) also suggested `rollback_deploy` for a changed secret; the second v1 recording escalated;
  v2 suggested the rollback again. Either way the gate stops it: the dry-run precondition (`deploy_kind_in`:
  only image, config or adapter deploys can be rolled back) fails, so it can never be approved
  (`results/reports/v2/INC-01.md`). The fix belongs in the runbook description, not the prompt: say
  outright that secret changes are not rollback-able.
- **The two strict misses are label disagreements, not wrong diagnoses** (D73). On INC-13 and INC-14 both
  versions named the originating deploy, explained the mechanism correctly and proposed the right rollback.
- **Small sample.** 16 incidents, one run per version, written by the same person who built the agent. A
  one-incident difference is within run-to-run variation (INC-01 shows that variation is real). Treat this
  as evidence the loop works and the gate holds, not as a production accuracy figure.
