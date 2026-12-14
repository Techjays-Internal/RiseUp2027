# Triage report: inc-4e1c7e

- **Alert:** `high_error_rate` (high) on `model-gateway` in `bos-dev` at 2026-12-14T20:40:00Z
- **Summary:** model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_server_oom` (confidence 0.95)

The model-serving container is killed for exceeding its memory limit and restarts; requests fail during restarts.

Evidence:
- `metric:container_restarts_total{service=finetuned-server}`: metric:container_restarts_total{service=finetuned-server}: first=0 last=10 max=10 (count)
- `log:finetuned-server:13`: 2026-12-14T20:20:00Z ERROR Killed (container exited code=137 reason=OOMKilled, memory limit 2GiB)
- `log:finetuned-server:18`: 2026-12-14T20:29:00Z ERROR Killed (container exited code=137 reason=OOMKilled, memory limit 2GiB)
- `log:finetuned-server:20`: 2026-12-14T20:38:00Z ERROR Killed (container exited code=137 reason=OOMKilled, memory limit 2GiB)
- `metric:container_memory_bytes{service=finetuned-server}`: metric:container_memory_bytes{service=finetuned-server}: first=1888888888.8889 last=1888888888.8889 max=1944444444.4444 (bytes)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:8`: 2026-12-14T19:30:28Z INFO  token valid, expires in 38m
- `log:mail-poller:10`: 2026-12-14T19:43:11Z INFO  token valid, expires in 38m
- `log:mail-poller:13`: 2026-12-14T20:01:41Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

## Proposed fix (NOT executed: needs human approval)

`restart_service` {'service': 'finetuned-server'}

Rationale: top hypothesis model_server_oom

## Gate

- proposal `(gate accepted; dry run ok)`: status **pending**
- dry run: would restart finetuned-server (currently running=True)
- next: `python3 -m bosops approve (gate accepted; dry run ok) --as <your-name>` then `python3 -m bosops execute (gate accepted; dry run ok)`

## Answer key (evaluation only)

Truth: `model_server_oom`. Top-1 CORRECT.

