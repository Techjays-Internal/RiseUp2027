# Owner review: Week 3 live run, 2026-12-17

The owner typed every approval in this run (evidence window from `20261217T064200Z`). This review was drafted
with an AI assistant from the run records, at the owner's request, and confirmed by the owner. No account IDs,
IP addresses or keys.

## 1. What I approved or declined

| Run | What | My answer | Why |
|---|---|---|---|
| `20261217T064440Z` | Deploy plan (AI-redrafted spec) | **declined** | Blocking finding CKV_AWS_260: the ALB was open to `0.0.0.0/0`, and the AI review said do not approve. The redraft had replaced the reviewed spec because the gateway gained `LITELLM_CORS_ORIGINS` since 14 Dec. |
| `20261217T085937Z` | Deploy plan (reviewed spec restored) | approved (`tui`) | 76 to create, nothing updated or deleted; ALB ingress only my /32; 0 blocking findings, 15 accepted dev risks from the register. |
| `fault-20261217T092405Z` | Demo fault `model-down` | approved (`terminal`) | The "Will do" line named service `model`, desired count 1 → 0, on llm-gateway-demo in dev. |
| `triage-20261217T093318Z` | Runbook `ecs-scale-service service=model count=1` | approved (`terminal`) | Started by `watch` from the alarm. Root cause (high confidence) named the out-of-band `UpdateService` that set desired to 0, which is the fault I injected; the steps were exactly "0 → 1, wait until stable". |
| `20261217T094116Z` | Destroy | approved (`tui`) | 76 to delete, nothing created; only this stack. |

## 2. What I checked afterwards

- After the runbook: the triage's own re-verify passed and saw the alarm back to OK; MTTR 7.1 min from the alarm.
- Destroy and sweep: no ECS cluster, load balancer or NAT gateway left; nothing still live when each tagged
  resource was checked directly.

## 3. What I would change

- In the agent: a deploy should not let an AI redraft silently replace a reviewed spec. The gates caught it
  here, but the redraft should show a diff against the reviewed spec and ask before replacing it.
- In this procedure: after a stack change since the last run, re-check the stored app profile before deploying,
  so the reviewed spec is reused.

Signed off: the owner, 17 Dec 2026.
