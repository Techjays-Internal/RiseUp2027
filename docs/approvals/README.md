# Approval records

Every infra-pilot apply, destroy, fault and runbook writes an `approval.json` bound to the exact plan
(SHA-256 plan fingerprint). The records of the live runs on the real AWS sandbox account are committed
here (account ID and operator IP redacted) so the approval trail can be checked without the local run folder.

## How approval works
- **Interactive (default):** the engineer reviews the plan summary, gates and AI review, then types `yes`
  in a terminal; the record stores the approver, time and plan fingerprint.
- **Delegated (opt-in, used for the 3-8 Dec runs below):** the engineer authorised one named app in writing
  (then `approval.delegated_real_cloud_apps` in the config + an `INFRA_PILOT_DELEGATED_APPROVAL` reference
  text). The agent could then approve *only that app*, *only plans with 0 blocking findings* (a blocked plan
  is never approved, by code), and the record carries the engineer's authorisation verbatim in
  `reference`. The opt-in was added for the run and removed right after the destroy.
- **Since 12 Dec (security finding M-12 closed):** that list is refused. A delegation needs a grant in
  `approval.delegations` with explicit apps, environments and actions, a mandatory `expires_at` (at most
  24h after `granted_at`), never prod; the variable is `"<app>|<expires_at>|<reason>"`; the record keeps
  `delegation.{delegator, reason, scope, expires_at, grant_id}` and is never counted as a human approval
  (`internal/approval/delegation.go`, `templates/approval-policy.yaml`).
- In both modes the gates, AI review and plan fingerprint are the same; a changed plan needs a new approval.

## llm-gateway-demo, 8 December 2026 (Week 2 live runs)
The engineer (Neville) authorised these runs in writing before each block of work: "complete M4" (run 1)
and "live check of the hardened stack (deploy, verify, rollback test, destroy)" (run 2).

| Run | Action | Approved at | Method | Engineer's authorisation (verbatim) | Plan fingerprint | Record |
|---|---|---|---|---|---|---|
| `20261208T102304Z` | Deploy (run 1; first apply failed on the dashboard module) | 2026-12-08 10:28:38 UTC | delegated | Neville 2026-12-08: complete M4 (Week 2 live AWS run), destroy after | `7ed99a892f050124…` | [record](llm-gateway-demo/20261208T102304Z.json) |
| `20261208T103241Z` | Re-deploy (run 1, dashboard fixed) | 2026-12-08 10:36:11 UTC | delegated | Neville 2026-12-08: complete M4 (Week 2 live AWS run), destroy after | `df3e641646b1db38…` | [record](llm-gateway-demo/20261208T103241Z.json) |
| `20261208T104731Z` | Destroy (run 1) | 2026-12-08 10:48:10 UTC | delegated | Neville 2026-12-08: complete M4 (Week 2 live AWS run), destroy after | `0d80a06d33813212…` | [record](llm-gateway-demo/20261208T104731Z.json) |
| `20261208T121050Z` | Deploy (hardened run 2) | 2026-12-08 12:16:21 UTC | delegated | Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy) | `97951e4d056ab85e…` | [record](llm-gateway-demo/20261208T121050Z.json) |
| `fault-20261208T125505Z` | Fault injection model-oom (rollback drill) | 2026-12-08 12:55:07 UTC | delegated | Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy) | `c29bc764764506bb…` | [record](llm-gateway-demo/fault-20261208T125505Z.json) |
| `triage-20261208T125745Z` | Runbook ecs-rollback-task-definition (rollback drill) | 2026-12-08 12:59:20 UTC | delegated | Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy) | `ec8e2142666d209b…` | [record](llm-gateway-demo/triage-20261208T125745Z.json) |
| `20261208T131333Z` | Destroy (hardened run 2) | 2026-12-08 13:14:18 UTC | delegated | Neville 2026-12-08: Week 1+2 plan, live check of the hardened stack (deploy, verify, rollback test, destroy) | `bbca47347a38c382…` | [record](llm-gateway-demo/20261208T131333Z.json) |
