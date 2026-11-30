# Deployment evidence

Each real sandbox run writes one folder, `<UTC time>-<env>-<create|destroy|app-preflight|app-deploy>/`:

| File | Content |
|---|---|
| `validate.txt` | `terraform validate` |
| `plan.txt` | the plan, sanitised |
| `guard.txt`, `checkov.txt` | the policy gates on that plan |
| `summary.md` | the review: counts, destroys, replacements, open ports, wildcards, untagged resources |
| `cost.md` | the estimate for that plan (create only) |
| `plan.sha256` | the hash that was approved |
| `approval.txt` | who approved which plan, and when |
| `apply.txt` | the apply output, sanitised |
| `outputs.txt` | hostname, instance ID and so on, sanitised (create only) |
| `smoke.txt` | the SSM ping status after create |
| `output.txt` | the SSM document's output (`app-*` runs) |

Everything goes through `scripts/sanitize.py`, which masks account IDs (last 4 digits kept), public IPs, sslip.io
hostnames, email addresses, access key IDs and session names. Read a folder before committing it anyway.

**Status (4 Dec 2026): dev deployed, verified and torn down in the sandbox.** Full lifecycle, one entry point each way.

| Folder | What happened |
|---|---|
| `…171104Z-dev-create` | first plan: 55 to add; **stopped by the guard** (false positive on the local `backend.hcl`, D51); nothing applied |
| `…171527Z-dev-create` | plan after the fix: all gates clean, cost $22.51/month |
| `…171958Z-dev-create` | **deploy: 55 added**, approved by hash, SSM Online |
| `…172857Z-dev-app-preflight` | live host check: everything ready, AccessDenied on `/bos-staging`; the parameter count failed (my paging bug, D52) |
| `…172945Z-dev-create` | update plan: **stopped by checkov** (3 checks that only fire once the environment exists, D53) |
| `…173149Z-dev-create` | update plan after the review: 1 to change, gates clean |
| `…173953Z-dev-create` | **update applied: 1 changed** (the SSM document fix) |
| `…174329Z-dev-app-preflight` | **live host check: `preflight: host ready`**, 14 parameters, AccessDenied on staging |
| `…181907Z-dev-destroy` | **teardown: 55 destroyed**, approved by hash. Checked afterwards: no instance, volume, Elastic IP, snapshot, VPC, `/bos-dev` parameter, key alias or budget left; only the protected state bucket |

Scanned after the runs: no unmasked account ID and no public IP in any file here.
