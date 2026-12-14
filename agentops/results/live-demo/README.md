# Live demo, 16 Dec 2026: one BOS incident end to end on the AWS sandbox

1. Fault: the Brain container stopped on BOS staging (`agentops/faults/fault.sh brain-stopped inject`).
2. Live triage: `make triage-live ENVS=staging ALERT="BOS v1.5 server: preflight failed (brain unreachable)"`
   recorded a fresh read-only snapshot (`agentops/incidents/live-20261216T111814Z/`) and triaged it:
   **service_stopped (brain), confidence 0.95**, proposed `restart_service {env: staging, service: brain}`.
   5 model requests, 21 seconds. Report and trace: `agentops/runs/live-demo-1/`.
3. Dry run: `make triage-dry-run RUN=live-demo-1` checked the live host (brain `exited`) and showed the one
   command; nothing ran.
4. Approval: the lead ran `make triage-approve RUN=live-demo-1` in his own terminal and typed the run id
   (`approval-session.txt`). The gate signed the approval, re-checked the sandbox account, the rate limit
   and the preconditions, ran the one fixed step and verified: brain `running health=healthy`, **VERIFIED**.
5. Audit: the four lines below are in `agentops/audit/actions.jsonl`.
{"at": "2026-12-16T11:19:26Z", "event": "dry_run", "run": "live-demo-1", "env": "staging", "runbook": "restart_service", "preconditions_ok": true}
{"at": "2026-12-16T11:21:41Z", "event": "dry_run", "run": "live-demo-1", "env": "staging", "runbook": "restart_service", "preconditions_ok": true}
{"at": "2026-12-16T11:21:56Z", "event": "approved", "run": "live-demo-1", "env": "staging", "runbook": "restart_service", "approver": "Vinayak Ashwin", "nonce": "a453d201a7ed4651", "expires": 1797421016}
{"at": "2026-12-16T11:22:41Z", "event": "executed", "run": "live-demo-1", "env": "staging", "runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "approver": "Vinayak Ashwin", "nonce": "a453d201a7ed4651", "verified": true}
