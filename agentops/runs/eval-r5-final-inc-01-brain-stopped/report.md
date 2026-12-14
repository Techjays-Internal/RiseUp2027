# Triage: inc-01-brain-stopped

**Alert:** BOS v1.5 server: preflight failed (brain unreachable)

**Summary:** The staging brain container (bos-v15-brain-1) was stopped/killed at 10:24:39Z and exited with code 0, causing the BOS v1.5 preflight check to fail due to brain being unreachable.

## Hypotheses

1. **service_stopped** (confidence 0.95): The bos-v15-brain-1 service container stopped after receiving a kill/stop signal and is currently exited.
   - evidence (get_containers): `bos-v15-brain-1 | exited | unhealthy | 0 | 0 | False | 2026-12-16T09:38:26.377803534Z | 2026-12-16T10:24:39.525198938Z`
   - evidence (get_events): `10:24:38 bos-v15-brain-1 kill`
   - evidence (get_events): `10:24:39 bos-v15-brain-1 stop`
   - evidence (get_events): `10:24:39 bos-v15-brain-1 die exit=0`
   - evidence (get_preflight): `FAIL  containers: brain exited (see server-ops show logs)`
   - evidence (get_preflight): `FAIL  brain: not reachable: <urlopen error [Errno 111] Connection refused>`
   - would confirm: Restarting the brain service container brings it back online and preflight checks pass.
   - would rule out: The container fails to start or crashes immediately due to configuration or dependency failures.
2. **bad_config_change** (confidence 0.05): A configuration change broke the brain service startup or runtime.
   - evidence (get_changes): `2026-12-16T09:12:02Z rollback: .env restored`
   - would confirm: Logs showing a configuration parsing failure or connection error during service startup.
   - would rule out: The brain container started at 09:38:26Z, over 26 minutes after the configuration rollback at 09:12:02Z, and ran cleanly for 46 minutes until killed at 10:24:38Z with exit=0.

## Impact

- **affected:** bos-v15-brain-1
- **checked healthy:** bos-v15-memory-1, bos-v15-mission-control-1, bos-v15-salesops-api-1, bos-v15-postgres-1, bos-v15-fake-model-1
- **changed for another reason:** bos-v15-memory-migrate-1
- **not checked:** staging-model environment

## Proposed fix

`restart_service` {"env": "staging", "service": "brain"}: The brain service container was stopped/killed and needs to be restarted using its existing configuration.

Nothing has run. A person approves with `python -m agentops.gate.execute approve eval-r5-final-inc-01-brain-stopped`.

**Escalate:** If the brain container fails to remain healthy after restart, investigate host system logs or external scripts that may have issued Docker kill/stop commands.

## Checks

- all evidence quotes found in tool outputs; categories valid

## Trace (10 tool calls, 25.3 s, 4 model calls)

1. `get_alarms({})`
2. `get_containers({"env": "staging"})`
3. `get_events({"env": "staging"})`
4. `get_changes({"env": "staging"})`
5. `get_logs({"container": "bos-v15-brain-1", "env": "staging", "tail": 100})`
6. `get_preflight({"env": "staging"})`
7. `get_host({"env": "staging"})`
8. `list_runbooks({})`
9. `get_logs({"env": "staging", "container": "bos-v15-brain-1", "tail": 200})`
10. `propose_fix({"runbook": "restart_service", "params": {"env": "staging", "service": "brain"}, "reason": "The brain service container was stopped/killed and needs to be restarted using its existing configuration."})`
