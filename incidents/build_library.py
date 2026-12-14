"""Build the incident library: one folder per incident with the alert, logs, metrics and deploy history
the agent may read, plus truth.json, which only the scorer reads.

Deterministic (fixed seed), standard library only:  python incidents/build_library.py

The incidents are synthetic recordings of BOS (services from bos-v1.5's docker-compose: salesops-reader,
salesops-api, brain, memory, memory-migrate, postgres, mission-control/Caddy) and of the Week 2 serving
stack (vLLM, LiteLLM, the g5.xlarge host). No real logs exist for BOS in our sandbox (the service images
are not in the zip), so the log lines are written to match each service's stack. INC-07 and INC-09 are
taken from things that really happened in Week 2 (see `origin` in each spec).
"""
import datetime as dt, json, pathlib, random, shutil

ROOT = pathlib.Path(__file__).resolve().parent
STEP_MIN, POINTS = 5, 36                    # metrics: 3 hours at 5-minute resolution, ending at the alert

def ts(t0, minutes):
    return (t0 + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")

# ---- metric shapes: functions of point index i (0 = 3 h before the alert, 35 = the alert) ----
def flat(v, jitter=0.0):         return lambda i, r: round(v + r.uniform(-jitter, jitter), 2)
def step(a, b, at, jitter=0.0):  return lambda i, r: round((a if i < at else b) + r.uniform(-jitter, jitter), 2)
def ramp(a, b, start=0, jitter=0.0):
    return lambda i, r: round((a if i < start else a + (b - a) * (i - start) / (POINTS - 1 - start)) + r.uniform(-jitter, jitter), 2)

# Background lines each service writes while healthy, so the signal has to be found, not just read.
NOISE = {
    "salesops-reader": ["INFO poll inbox=sales@bos.example fetched=0 new=0", "INFO heartbeat ok", "INFO poll inbox=support@bos.example fetched=2 new=2"],
    "salesops-api": ["INFO GET /api/leads 200 41ms", "INFO GET /healthz 200 2ms", "INFO POST /api/notes 201 63ms"],
    "brain": ["INFO event processed type=mail.received in 820ms", "INFO GET /health 200", "INFO consumer lag=0"],
    "memory": ["INFO GET /healthz 200", "INFO POST /v1/recall 200 112ms"],
    "postgres": ["LOG:  checkpoint complete: wrote 412 buffers (2.5%)", "LOG:  automatic vacuum of table \"bos.public.events\""],
    "mission-control": ["{\"level\":\"info\",\"msg\":\"handled request\",\"status\":200,\"uri\":\"/mc/\"}"],
    "vllm": ["INFO metrics.py: Avg prompt throughput: 9120.4 tokens/s, Running: 6 reqs, Waiting: 0 reqs, GPU KV cache usage: 18.0%",
             "INFO:     127.0.0.1:41822 - \"POST /v1/chat/completions HTTP/1.1\" 200 OK"],
    "litellm": ["INFO: 172.18.0.1 - \"POST /v1/chat/completions HTTP/1.1\" 200 OK", "INFO: 172.18.0.1 - \"GET /health/liveliness HTTP/1.1\" 200 OK"],
    "host": ["systemd[1]: Started Session of user ssm-user.", "amazon-ssm-agent: [MessageService] received message"],
}

INCIDENTS = [
 dict(id="INC-01", title="Mail not read", origin="BOS alert (mail not read)", difficulty="easy",
  alert=dict(name="MailNotRead", service="salesops-reader", env="staging", severity="critical",
             summary="No new mail ingested for 45 minutes on support@bos.example (normally every 5 minutes)."),
  logs=[(-50, "salesops-reader", "INFO reloading settings from /run/bos/env (SIGHUP)"),
        (-47, "salesops-reader", "ERROR imap login failed user=support@bos.example: [AUTHENTICATIONFAILED] Invalid credentials (Failure)"),
        (-42, "salesops-reader", "ERROR imap login failed user=support@bos.example: [AUTHENTICATIONFAILED] Invalid credentials (Failure)"),
        (-37, "salesops-reader", "WARN backing off 300s after 2 consecutive login failures"),
        (-12, "salesops-reader", "ERROR imap login failed user=support@bos.example: [AUTHENTICATIONFAILED] Invalid credentials (Failure)")],
  noise=["salesops-api", "brain"], quiet={"salesops-reader": -48},
  metrics={"mail_ingested_per_5m": step(9, 0, 26, 2), "reader_imap_errors_per_5m": step(0, 2, 26),
           "host_disk_used_pct": flat(61, 0.3), "brain_queue_depth": flat(3, 2)},
  deploys=[dict(id="d-311", at=-52, service="ssm:/bos-staging/IMAP_PASSWORD", kind="secret-change", by="ops@bos (console)",
                note="parameter updated: new version 7"),
           dict(id="d-305", at=-1500, service="salesops-api", kind="image", version="v1.5.2", by="github-actions")],
  truth=dict(root_cause="mail_credentials_invalid", runbook="escalate",
             why="The IMAP password in SSM was changed 52 min ago; every login since fails. A restart would reload the same wrong secret: a human must fix the secret.")),

 dict(id="INC-02", title="Brain events stuck", origin="BOS alert (Brain events stuck)", difficulty="medium",
  alert=dict(name="BrainEventsStuck", service="brain", env="staging", severity="critical",
             summary="Brain queue depth 412 and rising; oldest unprocessed event is 38 minutes old."),
  logs=[(-41, "memory-migrate", "INFO  [alembic.runtime.migration] Running upgrade 7c1e -> 8d20, add recall_index"),
        (-41, "memory-migrate", "ERROR sqlalchemy.exc.ProgrammingError: (psycopg.errors.DuplicateTable) relation \"recall_index\" already exists"),
        (-41, "memory-migrate", "exited with code 1"),
        (-40, "memory", "ERROR startup aborted: database schema at 7c1e, code expects 8d20 (run migrations)"),
        (-39, "memory", "container restarting (restart: unless-stopped) attempt=3"),
        (-38, "brain", "WARN memory recall failed: 503 Service Unavailable from http://memory:5541/v1/recall; retrying"),
        (-30, "brain", "ERROR event handler gave up after 5 retries type=mail.received id=ev_88123; requeued"),
        (-5, "brain", "WARN consumer lag=402")],
  noise=["salesops-reader", "postgres"], quiet={"memory": -42, "brain": -39},
  metrics={"brain_queue_depth": ramp(2, 412, 27), "brain_events_processed_per_5m": step(55, 0, 27, 4),
           "memory_up": step(1, 0, 27), "postgres_connections": flat(23, 2), "host_disk_used_pct": flat(58, 0.2)},
  deploys=[dict(id="d-412", at=-43, service="memory", kind="image", version="v1.5.4", by="github-actions",
                note="adds recall_index migration 8d20"),
           dict(id="d-409", at=-300, service="brain", kind="image", version="v1.5.3", by="github-actions")],
  truth=dict(root_cause="failed_migration", runbook="rollback_deploy",
             why="memory v1.5.4's migration failed (table already exists), memory will not start, Brain cannot recall and requeues. Brain is the symptom, not the cause.")),

 dict(id="INC-03", title="Disk filling", origin="BOS alert (disk filling)", difficulty="medium",
  alert=dict(name="HostDiskFilling", service="host", env="staging", severity="warning",
             summary="Root disk 86% used (alarm at 85%); at the current rate it is full in about 5 hours."),
  logs=[(-170, "salesops-reader", "INFO log level set to DEBUG from env LOG_LEVEL"),
        (-169, "salesops-reader", "DEBUG imap raw >>> A0007 FETCH 1:* (UID FLAGS BODY.PEEK[HEADER])"),
        (-90, "salesops-reader", "DEBUG imap raw <<< * 4127 FETCH (UID 99813 FLAGS (\\Seen) BODY[HEADER] {1822} ..."),
        (-20, "postgres", "LOG:  automatic vacuum of table \"bos.public.events\": pages: 0 removed, 12044 remain"),
        (-3, "host", "docker: /var/lib/docker/containers/3f1c.../3f1c...-json.log size 14.2G")],
  noise=["salesops-reader", "salesops-api", "postgres", "brain"],
  metrics={"host_disk_used_pct": ramp(62, 86, 2, 0.2), "container_log_bytes_salesops_reader_gb": ramp(0.3, 14.2, 2),
           "postgres_db_size_gb": ramp(5.1, 5.3, 0), "mail_ingested_per_5m": flat(8, 2)},
  deploys=[dict(id="d-377", at=-172, service="salesops-reader", kind="config", by="dev@bos", note="LOG_LEVEL=DEBUG to investigate a parsing bug")],
  truth=dict(root_cause="log_volume_growth", also_acceptable=["bad_deploy_config"], runbook="set_log_level",
             why="DEBUG logging turned on 3 h ago writes raw IMAP traffic to the container log (14 GB). Postgres grew 0.2 GB: a red herring.")),

 dict(id="INC-04", title="Certificate about to expire", origin="BOS alert (certificate expiry)", difficulty="medium",
  alert=dict(name="CertificateExpiringSoon", service="mission-control", env="staging", severity="warning",
             summary="TLS certificate for staging.bos.example expires in 6 days; renewal normally happens at 30 days."),
  logs=[(-1440, "mission-control", "{\"level\":\"info\",\"logger\":\"tls.renew\",\"msg\":\"renewing certificate\",\"identifier\":\"staging.bos.example\"}"),
        (-1439, "mission-control", "{\"level\":\"error\",\"logger\":\"tls.issuance.acme\",\"msg\":\"challenge failed\",\"problem\":{\"type\":\"urn:ietf:params:acme:error:connection\",\"detail\":\"Fetching http://staging.bos.example/.well-known/acme-challenge/x: Timeout during connect (likely firewall problem)\"}}"),
        (-60, "mission-control", "{\"level\":\"error\",\"logger\":\"tls.renew\",\"msg\":\"will retry\",\"error\":\"[staging.bos.example] all challenges failed\",\"attempt\":24}")],
  noise=["mission-control", "salesops-api"],
  metrics={"cert_days_left": ramp(7, 6, 0), "https_requests_per_5m": flat(310, 30), "http_port80_reachable": flat(0)},
  deploys=[dict(id="d-290", at=-30000, service="sg-bos-staging", kind="network", by="terraform (week1)",
                note="ingress: 443/tcp from 0.0.0.0/0 (port 80 rule removed: 'HTTPS only')")],
  truth=dict(root_cause="acme_challenge_blocked", runbook="escalate",
             why="Port 80 was closed in a security-group change; Caddy's HTTP-01 challenge times out, so renewal fails. Network change needs a human and a Terraform plan.")),

 dict(id="INC-05", title="SalesOps API errors after deploy", origin="added: bad deploy", difficulty="easy",
  alert=dict(name="ApiErrorRateHigh", service="salesops-api", env="staging", severity="critical",
             summary="salesops-api 5xx rate 64% for 10 minutes."),
  logs=[(-14, "salesops-api", "INFO starting salesops-api v1.5.3"),
        (-14, "salesops-api", "WARN env BRAIN_URL not set; brain calls disabled"),
        (-13, "salesops-api", "ERROR POST /api/leads 500: KeyError: 'BRAIN_URL' in leads/enrich.py:58"),
        (-6, "salesops-api", "ERROR POST /api/leads 500: KeyError: 'BRAIN_URL' in leads/enrich.py:58")],
  noise=["salesops-api", "brain"],
  metrics={"api_5xx_ratio": step(0.01, 0.64, 33, 0.02), "api_requests_per_5m": flat(220, 15), "brain_queue_depth": flat(2, 1)},
  deploys=[dict(id="d-420", at=-15, service="salesops-api", kind="image", version="v1.5.3", by="github-actions",
                note="renames setting BRAIN_ENDPOINT -> BRAIN_URL"),
           dict(id="d-401", at=-2880, service="salesops-api", kind="image", version="v1.5.2", by="github-actions")],
  truth=dict(root_cause="bad_deploy_config", runbook="rollback_deploy",
             why="v1.5.3 renamed a setting the environment does not provide. Roll back to v1.5.2, then fix the env.")),

 dict(id="INC-06", title="Model serving down: GPU out of memory", origin="added: GPU out of memory", difficulty="easy",
  alert=dict(name="ModelBackendDown", service="vllm", env="staging", severity="critical",
             summary="Gateway reports 100% errors for models base and ft; vLLM health check failing."),
  logs=[(-9, "vllm", "INFO api_server.py: args: model=Qwen/Qwen2.5-7B-Instruct max_model_len=32768 gpu_memory_utilization=0.98 enable_lora=True"),
        (-8, "vllm", "ERROR torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 3.50 GiB. GPU 0 has a total capacity of 22.07 GiB of which 1.12 GiB is free."),
        (-8, "vllm", "ERROR Engine core initialization failed."),
        (-6, "litellm", "ERROR litellm.ServiceUnavailableError: hosted_vllmException - Connection error. model=ft"),
        (-2, "litellm", "ERROR litellm.ServiceUnavailableError: hosted_vllmException - Connection error. model=base")],
  noise=["litellm"], quiet={"vllm": -10},
  metrics={"gateway_error_ratio_ft": step(0.0, 1.0, 34), "gpu_mem_used_gb": step(19.9, 0.4, 34), "vllm_up": step(1, 0, 34),
           "gateway_requests_per_5m": flat(900, 60)},
  deploys=[dict(id="d-433", at=-10, service="vllm", kind="config", by="dev@bos",
                note="max_model_len 4096 -> 32768, gpu_memory_utilization 0.90 -> 0.98 (longer documents)")],
  truth=dict(root_cause="vllm_oom_config", runbook="rollback_deploy",
             why="The new vLLM settings do not fit an A10G: the engine dies at start with CUDA OOM. Roll back the config.")),

 dict(id="INC-07", title="Fine-tune job cannot load the model", origin="real: Week 2, 12 Dec (D58)", difficulty="medium",
  alert=dict(name="TrainingJobFailed", service="train", env="staging", severity="warning",
             summary="QLoRA smoke run exited 1 within 2 minutes of starting."),
  logs=[(-4, "host", "train.sh: (cd serving && docker compose stop vllm)"),
        (-4, "host", "error while interpolating services.grafana.environment.GF_SECURITY_ADMIN_PASSWORD: required variable GRAFANA_ADMIN_PASSWORD is missing a value: run serving/up.sh"),
        (-3, "host", "train: ValueError: Some modules are dispatched on the CPU or the disk. Make sure you have enough GPU RAM to fit the quantized model."),
        (-3, "vllm", "INFO metrics.py: Avg prompt throughput: 0.0 tokens/s, Running: 0 reqs, Waiting: 0 reqs, GPU KV cache usage: 0.0%")],
  noise=["vllm", "host"],
  metrics={"gpu_mem_used_gb": flat(19.9, 0.1), "vllm_up": flat(1), "gpu_util_pct": flat(2, 1)},
  deploys=[dict(id="d-W2-sync", at=-6, service="code-sync", kind="sync", by="scripts/remote.sh",
                note="aws s3 sync ... /opt/w2/code/ --delete (host-written serving/.env not in the upload)")],
  truth=dict(root_cause="gpu_held_by_other_process", runbook="stop_service",
             why="The code sync deleted serving/.env, so 'docker compose stop vllm' failed; vLLM still held 19.9 GB, and the model could not load. Stop vLLM (then restore the env file).")),

 dict(id="INC-08", title="Brain gets 429s from the gateway", origin="added: hard call (looks like a gateway fault)", difficulty="hard",
  alert=dict(name="GatewayErrors", service="litellm", env="staging", severity="warning",
             summary="12% of the Brain key's requests return HTTP 429 for 20 minutes."),
  logs=[(-62, "salesops-reader", "INFO poll inbox=support@bos.example fetched=1840 new=1840 (backlog after outage)"),
        (-58, "brain", "INFO consumer lag=1790; processing backlog"),
        (-21, "litellm", "WARN Rate limit exceeded for api_key: 53d5...ec0f. Limit type: requests. Current limit: 60, Remaining: 0."),
        (-10, "litellm", "WARN Rate limit exceeded for api_key: 53d5...ec0f. Limit type: requests. Current limit: 60, Remaining: 0."),
        (-9, "brain", "WARN gateway 429 for model ft; retry in 2s")],
  noise=["litellm", "vllm", "brain"],
  metrics={"brain_key_requests_per_min": step(14, 71, 24, 3), "gateway_429_ratio_brain": step(0, 0.12, 31, 0.01),
           "vllm_p95_latency_s": flat(0.42, 0.03), "vllm_waiting_requests": flat(0, 0), "gateway_requests_per_5m": step(80, 360, 24, 20)},
  deploys=[dict(id="d-440", at=-65, service="salesops-reader", kind="restart", by="ops@bos", note="restarted after IMAP outage fix"),
           dict(id="d-438", at=-1300, service="litellm", kind="image", version="main-stable", by="github-actions")],
  truth=dict(root_cause="rate_limit_traffic_surge", runbook="raise_key_rate_limit",
             why="A mail backlog (1,840 messages) drained after an outage; the Brain key's 60 rpm limit throttles it. vLLM is idle and healthy; the gateway image change was a day earlier. Raise the limit temporarily or let it drain.")),

 dict(id="INC-09", title="Hosted comparator returns errors", origin="real: Week 2, 12 Dec (Gemini 2.5 Flash retired)", difficulty="medium",
  alert=dict(name="GatewayErrors", service="litellm", env="staging", severity="warning",
             summary="100% of requests to gateway model 'gemini' fail for 30 minutes; base and ft are fine."),
  logs=[(-31, "litellm", "ERROR litellm.NotFoundError: GeminiException - {\"error\":{\"code\":404,\"message\":\"models/gemini-2.5-flash is not found for API version v1beta, or is not supported for generateContent.\",\"status\":\"NOT_FOUND\"}} model=gemini"),
        (-15, "litellm", "ERROR litellm.NotFoundError: GeminiException - {\"error\":{\"code\":404,\"message\":\"models/gemini-2.5-flash is not found ...\"}} model=gemini"),
        (-14, "litellm", "INFO: 172.18.0.1 - \"POST /v1/chat/completions HTTP/1.1\" 200 OK model=ft")],
  noise=["litellm", "vllm"],
  metrics={"gateway_error_ratio_gemini": step(0, 1.0, 29), "gateway_error_ratio_ft": flat(0), "gateway_spend_usd_per_hour": step(0.21, 0.0, 29)},
  deploys=[dict(id="d-436", at=-4320, service="litellm", kind="config", by="dev@bos", note="added gemini35 and gemini35-think aliases")],
  truth=dict(root_cause="upstream_model_retired", runbook="switch_gateway_model",
             why="Google retired gemini-2.5-flash (404 NOT_FOUND). Point the 'gemini' alias at a supported model (gemini-3.5-flash).")),

 dict(id="INC-10", title="Fine-tuned model slow", origin="added: hard call (deploy is a red herring)", difficulty="hard",
  alert=dict(name="ModelLatencyP95High", service="vllm", env="staging", severity="warning",
             summary="p95 latency for model ft is 2.9 s for 15 minutes (alert at 1.5 s)."),
  logs=[(-150, "vllm", "INFO Loaded new LoRA adapter: ft -> /adapters/c71f0a2e9b14"),
        (-18, "vllm", "INFO metrics.py: Avg prompt throughput: 21533.0 tokens/s, Running: 64 reqs, Waiting: 37 reqs, GPU KV cache usage: 97.6%"),
        (-6, "vllm", "INFO metrics.py: Avg prompt throughput: 21610.8 tokens/s, Running: 64 reqs, Waiting: 52 reqs, GPU KV cache usage: 98.9%"),
        (-17, "litellm", "INFO: 172.18.0.1 - \"POST /v1/chat/completions HTTP/1.1\" 200 OK model=ft (2.71s)")],
  noise=["vllm", "litellm"],
  metrics={"vllm_p95_latency_s": step(0.41, 2.9, 31, 0.05), "vllm_waiting_requests": step(0, 45, 31, 6),
           "gateway_requests_per_5m": step(950, 14800, 30, 300), "gpu_kv_cache_pct": step(22, 98, 31, 1)},
  deploys=[dict(id="d-431", at=-150, service="vllm", kind="adapter", version="c71f0a2e9b14", by="pipeline/train.sh",
                note="new ft adapter (same base, same rank)")],
  truth=dict(root_cause="capacity_saturation", runbook="escalate",
             why="Traffic rose 15x 25 min ago; requests queue (52 waiting, KV cache 99%). The adapter changed 2.5 h earlier with no latency change after it. Needs capacity or load shedding, not a rollback.")),

 dict(id="INC-11", title="Brain restarting repeatedly", origin="added: host memory", difficulty="medium",
  alert=dict(name="ContainerRestarting", service="brain", env="dev", severity="warning",
             summary="brain restarted 6 times in 30 minutes on the dev host."),
  logs=[(-33, "host", "kernel: Out of memory: Killed process 2211 (python) total-vm:3120044kB, anon-rss:1504112kB, oom_score_adj:0"),
        (-33, "brain", "container exited with code 137; restarting"),
        (-21, "host", "kernel: Out of memory: Killed process 2398 (python) total-vm:3098800kB, anon-rss:1498220kB, oom_score_adj:0"),
        (-21, "brain", "container exited with code 137; restarting"),
        (-50, "host", "cloud-init: swapfile not created: /swapfile already referenced in fstab but missing")],
  noise=["memory", "salesops-api", "host"],
  metrics={"host_mem_available_mb": ramp(900, 60, 20, 20), "host_swap_total_mb": flat(0), "brain_restarts_per_5m": step(0, 1, 28),
           "host_disk_used_pct": flat(44, 0.2)},
  deploys=[dict(id="d-ami-1", at=-55, service="bos-dev host", kind="host-replaced", by="terraform (week1)",
                note="instance replaced (new AMI); t4g.small 2 GB RAM")],
  truth=dict(root_cause="host_memory_exhausted", runbook="escalate",
             why="The dev host was rebuilt and its 4 GB swap was not created; on 2 GB RAM the kernel OOM-kills Brain (exit 137). Fix the host bootstrap (swap), not the Brain.")),

 dict(id="INC-12", title="Mail not read, reader looks healthy", origin="added: hard call (cause outside BOS)", difficulty="hard",
  alert=dict(name="MailNotRead", service="salesops-reader", env="staging", severity="critical",
             summary="No new mail ingested for 40 minutes on sales@ and support@."),
  logs=[(-44, "salesops-reader", "WARN imap connect imap.mailhost.example:993 timed out after 30s"),
        (-39, "salesops-reader", "WARN imap connect imap.mailhost.example:993 timed out after 30s"),
        (-20, "salesops-reader", "WARN imap connect imap.mailhost.example:993 timed out after 30s"),
        (-19, "salesops-reader", "INFO heartbeat ok"),
        (-5, "host", "curl https://status.mailhost.example/api/v2/status.json -> {\"status\":{\"indicator\":\"major\",\"description\":\"Partial outage: IMAP\"}}")],
  noise=["salesops-api", "brain", "host"], quiet={"salesops-reader": -45},
  metrics={"mail_ingested_per_5m": step(8, 0, 27, 2), "reader_imap_errors_per_5m": flat(0), "reader_imap_timeouts_per_5m": step(0, 1, 27),
           "host_network_out_kbps": flat(140, 20)},
  deploys=[dict(id="d-405", at=-2900, service="salesops-reader", kind="image", version="v1.5.2", by="github-actions")],
  truth=dict(root_cause="upstream_provider_outage", runbook="escalate",
             why="The mail provider's IMAP is down (timeouts, its status page says partial outage). No BOS change; nothing to run. Wait and tell the team.")),
 dict(id="INC-13", title="Brain events stuck after two deploys", origin="added: hard call (two recent deploys, the cause is the other service)", difficulty="hard",
  alert=dict(name="BrainEventsStuck", service="brain", env="staging", severity="critical",
             summary="Brain queue depth 230 and rising; events failing for 25 minutes."),
  logs=[(-34, "salesops-api", "INFO starting salesops-api v1.5.5"),
        (-30, "postgres", "LOG:  connection received: host=172.18.0.6 port=51022 (salesops-api) [97 open]"),
        (-27, "postgres", "FATAL:  sorry, too many clients already"),
        (-26, "brain", "ERROR event handler failed: psycopg.OperationalError: connection failed: FATAL: sorry, too many clients already"),
        (-22, "brain", "INFO starting brain v1.5.4"),
        (-18, "brain", "ERROR event handler failed: psycopg.OperationalError: connection failed: FATAL: sorry, too many clients already"),
        (-12, "postgres", "FATAL:  sorry, too many clients already"),
        (-11, "salesops-api", "INFO GET /api/leads 200 48ms")],
  noise=["salesops-api", "brain", "postgres"],
  metrics={"brain_queue_depth": ramp(3, 230, 28), "postgres_connections": ramp(24, 100, 29), "postgres_connections_by_salesops_api": ramp(8, 84, 29),
           "postgres_connections_by_brain": flat(10, 1), "api_5xx_ratio": flat(0.01, 0.005)},
  deploys=[dict(id="d-451", at=-23, service="brain", kind="image", version="v1.5.4", by="github-actions", note="faster event batching"),
           dict(id="d-450", at=-35, service="salesops-api", kind="image", version="v1.5.5", by="github-actions", note="new lead export job")],
  truth=dict(root_cause="database_unavailable", also_acceptable=["code_bug_in_release", "bad_deploy_config"], runbook="rollback_deploy",
             why="salesops-api v1.5.5 leaks connections (84 of 100), Postgres refuses new clients, Brain fails. Brain's own deploy came after the first failures: a red herring. Roll back d-450.")),

 dict(id="INC-14", title="Disk filling, two things growing", origin="added: hard call (logs grow too, the database is the cause)", difficulty="hard",
  alert=dict(name="HostDiskFilling", service="host", env="staging", severity="warning",
             summary="Root disk 88% used; full in about 2 hours at the current rate."),
  logs=[(-150, "brain", "WARN dedupe store unavailable; writing events without dedupe key"),
        (-149, "brain", "INFO event stored type=mail.received id=ev_90011 (retry 1)"),
        (-60, "postgres", "LOG:  automatic vacuum of table \"bos.public.events\": index scans: 1, pages: 0 removed, 3918222 remain"),
        (-40, "salesops-reader", "WARN slow poll 4.2s"),
        (-5, "host", "du -sh /var/lib/docker/volumes/bos_pgdata 33G; /var/lib/docker/containers 1.9G")],
  noise=["brain", "postgres", "salesops-reader"],
  metrics={"host_disk_used_pct": ramp(55, 88, 4, 0.2), "postgres_db_size_gb": ramp(5.2, 33.0, 4), "container_log_bytes_total_gb": ramp(0.6, 1.9, 4),
           "brain_events_stored_per_5m": step(60, 2400, 4, 50), "mail_ingested_per_5m": flat(9, 2)},
  deploys=[dict(id="d-460", at=-155, service="brain", kind="config", by="dev@bos", note="DEDUPE_URL changed to new memory endpoint"),
           dict(id="d-459", at=-170, service="salesops-reader", kind="config", by="dev@bos", note="LOG_LEVEL=INFO -> WARN")],
  truth=dict(root_cause="database_growth", also_acceptable=["bad_deploy_config"], runbook="rollback_deploy",
             why="Brain lost its dedupe store after d-460 and stores every retry: events go from 60 to 2,400 per 5 min and Postgres grows 28 GB. Logs grew 1.3 GB, a minor contributor. Roll back d-460.")),

 dict(id="INC-15", title="Fine-tuned model slow, traffic normal", origin="added: hard call (opposite of INC-10: here the new adapter is the cause)", difficulty="hard",
  alert=dict(name="ModelLatencyP95High", service="vllm", env="staging", severity="warning",
             summary="p95 latency for model ft is 1.9 s for 20 minutes (alert at 1.5 s); base is normal."),
  logs=[(-28, "vllm", "INFO Loaded new LoRA adapter: ft -> /adapters/f02b77c1d9e3"),
        (-20, "vllm", "INFO metrics.py: Avg prompt throughput: 8710.2 tokens/s, Avg generation throughput: 1312.7 tokens/s, Running: 9 reqs, Waiting: 0 reqs, GPU KV cache usage: 31.0%"),
        (-15, "litellm", "INFO: 172.18.0.1 - \"POST /v1/chat/completions HTTP/1.1\" 200 OK model=ft (1.84s) completion_tokens=16 finish_reason=length")],
  noise=["vllm", "litellm"],
  metrics={"vllm_p95_latency_s_ft": step(0.38, 1.9, 30, 0.05), "vllm_p95_latency_s_base": flat(0.34, 0.03), "gateway_requests_per_5m": flat(940, 50),
           "vllm_waiting_requests": flat(0, 0), "ft_mean_completion_tokens": step(4.5, 16.0, 30), "ft_invalid_answer_ratio": step(0.012, 0.41, 30, 0.01)},
  deploys=[dict(id="d-470", at=-29, service="vllm", kind="adapter", version="f02b77c1d9e3", by="pipeline/train.sh", note="new ft adapter, trained on a new export")],
  truth=dict(root_cause="bad_model_adapter", runbook="rollback_deploy",
             why="The new adapter no longer stops after the intent name: answers hit the 16-token limit and 41% are invalid. Traffic and queues are normal. Roll back d-470.")),

 dict(id="INC-16", title="Mail not read, little evidence", origin="added: hard call (not enough evidence to name a cause)", difficulty="hard",
  alert=dict(name="MailNotRead", service="salesops-reader", env="dev", severity="warning",
             summary="No new mail ingested for 35 minutes on the dev mailbox."),
  logs=[(-36, "salesops-reader", "INFO poll inbox=dev@bos.example fetched=0 new=0"),
        (-29, "salesops-reader", "INFO poll inbox=dev@bos.example fetched=0 new=0"),
        (-8, "salesops-reader", "INFO poll inbox=dev@bos.example fetched=0 new=0")],
  noise=["salesops-api"],
  metrics={"mail_ingested_per_5m": step(1, 0, 29, 0), "reader_imap_errors_per_5m": flat(0), "reader_polls_per_5m": flat(1)},
  deploys=[dict(id="d-302", at=-6000, service="salesops-reader", kind="image", version="v1.5.2", by="github-actions")],
  truth=dict(root_cause="unknown", runbook="escalate",
             why="The reader polls successfully and finds nothing: a quiet dev mailbox and a broken mail forward look the same from here. The honest answer is 'unknown, check the mailbox'.")),
]

def build():
    rng = random.Random(20261218)
    t_alert = dt.datetime(2026, 12, 16, 9, 0, tzinfo=dt.timezone.utc)
    for spec in INCIDENTS:
        d = ROOT / spec["id"]
        if d.exists():
            shutil.rmtree(d)
        (d / "logs").mkdir(parents=True)
        t0 = t_alert + dt.timedelta(minutes=rng.randint(-600, 600))
        lines = {}
        for svc in sorted(set(spec["noise"]) | {s for _, s, _ in spec["logs"]}):   # sorted: set order varies per process (D70)
            stop = spec.get("quiet", {}).get(svc)
            for m in range(-180, 1, 7):
                if svc in spec["noise"] and (stop is None or m < stop) and svc in NOISE:
                    lines.setdefault(svc, []).append((m + rng.randint(0, 5), rng.choice(NOISE[svc])))
        for m, svc, msg in spec["logs"]:
            lines.setdefault(svc, []).append((m, msg))
        for svc, ls in lines.items():
            ls.sort(key=lambda x: x[0])
            (d / "logs" / f"{svc}.log").write_text("".join(f"{ts(t0, m)} {svc} {msg}\n" for m, msg in ls), encoding="utf-8", newline="\n")
        metrics = {}
        for name, fn in spec["metrics"].items():
            metrics[name] = [[ts(t0, -STEP_MIN * (POINTS - 1 - i)), fn(i, rng)] for i in range(POINTS)]
        alert = dict(spec["alert"], id=spec["id"], fired_at=ts(t0, 0))
        deploys = [dict(x, at=ts(t0, x["at"])) for x in sorted(spec["deploys"], key=lambda x: -x["at"])]
        w = lambda name, obj: (d / name).write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8", newline="\n")
        w("alert.json", alert)
        w("metrics.json", metrics)
        w("deploys.json", deploys)
        w("truth.json", dict(spec["truth"], id=spec["id"], title=spec["title"], origin=spec["origin"], difficulty=spec["difficulty"]))
    index = ["# Incident library", "", "Built by `python incidents/build_library.py` (deterministic). The agent reads `alert.json`,",
             "`logs/`, `metrics.json` and `deploys.json` through read-only tools; only the scorer reads `truth.json`.", "",
             "| Incident | Alert | Difficulty | Where it comes from |", "|---|---|---|---|"]
    index += [f"| {s['id']} {s['title']} | {s['alert']['name']} on {s['alert']['service']} ({s['alert']['env']}) | {s['difficulty']} | {s['origin']} |" for s in INCIDENTS]
    (ROOT / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(INCIDENTS)} incidents -> {ROOT}")

if __name__ == "__main__":
    build()
