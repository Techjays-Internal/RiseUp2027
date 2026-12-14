# Triage report: inc-ca4028

- **Alert:** `high_error_rate` (high) on `model-gateway` in `bos-dev` at 2026-12-15T17:46:00Z
- **Summary:** model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)
- **Agent:** rules baseline (no LLM) | status `ok` | 29 tool calls, 0 LLM calls, 0.0s

## Hypotheses (best first)

### 1. `model_server_oom` (confidence 0.60)

The model-serving container is killed for exceeding its memory limit and restarts; requests fail during restarts.

Evidence:
- `metric:container_restarts_total{service=finetuned-server}`: metric:container_restarts_total{service=finetuned-server}: first=0 last=10 max=10 (count)
- `metric:container_memory_bytes{service=finetuned-server}`: metric:container_memory_bytes{service=finetuned-server}: first=1722222222.2222 last=1722222222.2222 max=1944444444.4444 (bytes)

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 2. `mail_oauth_expired` (confidence 0.50)

Mail poller's OAuth refresh token was revoked/expired, so no new mail is ingested.

Evidence:
- `log:mail-poller:16`: 2026-12-15T17:34:09Z INFO  token valid, expires in 38m
- `log:mail-poller:17`: 2026-12-15T17:34:33Z INFO  token valid, expires in 38m
- `log:mail-poller:19`: 2026-12-15T17:38:33Z INFO  token valid, expires in 38m

- **Would confirm:** re-run the check that produced the cited evidence and confirm it still holds
- **Rules out:** the cited signal is absent or started after the symptom

### 3. `bad_deploy_missing_config` (confidence 0.30)

A recent deploy shipped an image that needs a config/env value that is not set; the service crash-loops or returns 5xx.

Evidence:
- `deploy:2`: 2026-12-15T16:58:00Z model-gateway v1.2.0->v1.2.1: raise health_check_interval to 30s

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

