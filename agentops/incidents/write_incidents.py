"""Write the four incidents this setup can't produce live (catalog.yaml `recorded: written`).

  python agentops/incidents/write_incidents.py <healthy staging recording> <healthy staging-model recording>

Each starts from a REAL healthy recording (so containers, metrics, logs and changes look exactly like the
live incidents) and changes only what the fault would change, using text from BOS's own code
(deploy/aws/salesops-v15-alerts.py, Caddy's and vLLM's usual messages) and, for Gemini, the real 503
responses recorded in Week 2 (llmops/results/raw/). Every written incident has a WRITTEN.md saying so.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def clone(src: Path, dst_inc: str, env: str) -> Path:
    d = HERE / dst_inc / "evidence" / env
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(src, d)
    return d


def j(p: Path) -> dict:
    return json.loads(p.read_text())


def w(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=1) if not isinstance(obj, str) else obj)


def captured(d: Path) -> str:
    return j(d / "containers.json")["captured_at"]


def note(inc: str, how: str) -> None:
    (HERE / inc / "WRITTEN.md").write_text(f"# Written, not recorded live\n\n{how}\n")


def reader_stale(stg: Path) -> None:
    inc = "inc-12-reader-stale"
    d = clone(stg, inc, "staging")
    t = captured(d)
    c = j(d / "containers.json")
    c["containers"].append({"name": "bos-v15-salesops-reader-1", "image": "bos-v15-salesops:v1.5", "status": "exited",
                            "running": False, "restarting": False, "exit_code": 137, "oom_killed": False, "error": "",
                            "started_at": "2026-12-16T06:02:11Z", "finished_at": "2026-12-16T08:31:40Z", "restart_count": 0,
                            "health": None, "last_health_output": "", "memory_limit": 0})
    w(d / "containers.json", c)
    (d / "logs" / "bos-v15-salesops-reader-1.log").write_text("\n".join([
        "2026-12-16T08:29:40Z INFO reader: polled 2 mailboxes, 0 new messages",
        "2026-12-16T08:30:40Z INFO reader: polled 2 mailboxes, 0 new messages",
        "2026-12-16T08:31:39Z INFO reader: SIGTERM received, stopping after the current poll",
        "2026-12-16T08:31:40Z INFO reader: stopped"]) + "\n")
    ev = j(d / "events.json") if (d / "events.json").read_text().strip() else []
    ev += [{"time": 1797064299, "action": "kill", "container": "bos-v15-salesops-reader-1", "exit_code": None},
           {"time": 1797064300, "action": "die", "container": "bos-v15-salesops-reader-1", "exit_code": "137"}]
    w(d / "events.json", ev)
    q = j(d / "bos.json")
    q["reader"] = {"container_running": False, "reps": [
        {"rep": "rep 1", "seconds_since_last_read": 2410, "switched_on_seconds_ago": 86400},
        {"rep": "rep 2", "seconds_since_last_read": 2398, "switched_on_seconds_ago": 86400}],
        "alert_rule": "mail not read for more than 600 s by an enabled rep (READER_STALE_S, salesops-v15-alerts.py)"}
    w(d / "bos.json", q)
    note(inc, "Server mode only: the mail reader is off in local mode. Written from `read_reader` / `reader_result` in "
              "BOS's `deploy/aws/salesops-v15-alerts.py` on a real healthy staging recording: the reader container was "
              "stopped (SIGTERM, exit 137) and two reps' last-read times went stale.")


def tls_expiring(stg: Path) -> None:
    inc = "inc-13-tls-expiring"
    d = clone(stg, inc, "staging")
    c = j(d / "containers.json")
    c["containers"].append({"name": "bos-v15-caddy-1", "image": "caddy:2", "status": "running", "running": True,
                            "restarting": False, "exit_code": 0, "oom_killed": False, "error": "",
                            "started_at": "2026-11-20T04:10:00Z", "finished_at": "0001-01-01T00:00:00Z", "restart_count": 0,
                            "health": None, "last_health_output": "", "memory_limit": 0})
    w(d / "containers.json", c)
    (d / "logs" / "bos-v15-caddy-1.log").write_text("\n".join([
        '2026-12-16T08:20:02Z {"level":"info","logger":"tls.renew","msg":"renewing certificate","identifier":"18-213-114-188.sslip.io","remaining":777600}',
        '2026-12-16T08:20:04Z {"level":"error","logger":"tls.renew","msg":"could not get certificate from issuer","identifier":"18-213-114-188.sslip.io","issuer":"acme-v02.api.letsencrypt.org-directory","error":"HTTP 429 urn:ietf:params:acme:error:rateLimited - too many certificates (50) already issued for \\"sslip.io\\" in the last 168h0m0s"}',
        '2026-12-16T08:20:04Z {"level":"error","logger":"tls.renew","msg":"will retry","error":"[18-213-114-188.sslip.io] Renew: HTTP 429 rateLimited","attempt":14,"retrying_in":21600}']) + "\n")
    h = j(d / "host.json")
    h["tls"] = {"host": "18-213-114-188.sslip.io", "days_left": 9.0, "alert_rule": "fewer than 21 days (TLS_MIN_DAYS, salesops-v15-alerts.py)"}
    w(d / "host.json", h)
    note(inc, "Local mode serves no TLS. Written from `read_tls` / `tls_result` in BOS's alerter and Caddy's usual "
              "renewal messages: Let's Encrypt refuses renewal for the shared sslip.io domain (rate limit), 9 days left.")


def gpu_oom(stg: Path) -> None:
    inc = "inc-14-gpu-oom"
    d = HERE / inc / "evidence" / "gcp-gpu"
    if d.exists():
        shutil.rmtree(d)
    (d / "logs").mkdir(parents=True)
    w(d / "containers.json", {"captured_at": "2026-12-16T09:00:00Z", "containers": [
        {"name": "bos-model-gpu (Cloud Run, vllm/vllm-openai:v0.35.0)", "image": "docker.io/vllm/vllm-openai:v0.35.0-x86_64",
         "status": "restarting", "running": False, "restarting": True, "exit_code": 1, "oom_killed": False,
         "error": "container failed to start: startup probe failed", "started_at": "2026-12-16T08:52:30Z",
         "finished_at": "2026-12-16T08:53:41Z", "restart_count": 4, "health": "unhealthy",
         "last_health_output": "STARTUP HTTP probe failed 60 times consecutively for container on port 8080 path /health", "memory_limit": 34359738368}]})
    (d / "logs" / "vllm.log").write_text("\n".join([
        "2026-12-16T08:52:58Z INFO [config.py] max_model_len=32768, gpu_memory_utilization=0.85, dtype=bfloat16",
        "2026-12-16T08:53:20Z INFO [model_runner.py] Loading model weights took 2.88 GiB",
        "2026-12-16T08:53:39Z INFO [gpu_worker.py] Available KV cache memory: 0.41 GiB",
        "2026-12-16T08:53:40Z ERROR [engine.py] ValueError: To serve at least one request with the model's max seq len (32768), 3.50 GiB KV cache is needed, which is larger than the available KV cache memory (0.41 GiB). Try increasing `gpu_memory_utilization` or decreasing `max_model_len` when initializing the engine.",
        "2026-12-16T08:53:41Z ERROR [api_server.py] Engine core initialization failed. torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 3.50 GiB. GPU 0 has a total capacity of 22.05 GiB of which 412.00 MiB is free.",
        ]) + "\n")
    w(d / "events.json", [{"time": 1797065621, "action": "die", "container": "bos-model-gpu", "exit_code": "1"},
                          {"time": 1797065700, "action": "start", "container": "bos-model-gpu", "exit_code": None}])
    w(d / "host.json", {"platform": "Cloud Run service, us-central1, 1 x NVIDIA L4 (24 GB), 8 vCPU, 32 GiB", "gpu": {"name": "NVIDIA L4", "memory_total_gb": 22.05}})
    w(d / "metrics.json", {"requests_5xx": [{"t": f"08:{m:02d}", "v": v} for m, v in zip(range(50, 60), [0, 0, 0, 12, 31, 30, 29, 33, 30, 31])],
                           "instance_count": [{"t": f"08:{m:02d}", "v": v} for m, v in zip(range(50, 60), [1, 1, 1, 0, 0, 0, 0, 0, 0, 0])]})
    w(d / "changes.json", {"change_log": ["2026-12-16T08:52:10Z release: Terraform apply envs/bos/gcp-model: bos-model-gpu revision 00004 (--max-model-len 1024 -> 32768, for long account summaries)"],
                           "config_modified": {"envs/bos/gcp-model/gpu.tf": "2026-12-16T08:49:00Z"}})
    w(d / "deploys.json", {"releases": [], "infrastructure_changes": [{"at": "20261216T085210Z", "action": "up", "env": "bos-gcp-model", "changes": "adds=0\tchanges=1\tdestroys=0"}]})
    note(inc, "No GPU on the AWS sandbox; the GCP GPU service was torn down. Written from vLLM's own start-up messages "
              "for this case (KV cache larger than the memory left after the weights) and Cloud Run's probe message, "
              "for a change that raised --max-model-len from 1024 to 32768 on one L4.")


def gemini_503(mdl: Path) -> None:
    inc = "inc-15-gemini-503"
    d = clone(mdl, inc, "staging-model")
    raw = sorted((ROOT / "llmops" / "results" / "raw").glob("20261210T073555Z/quality-gemini-3.8-flash.jsonl"))
    err = "upstream: [{'error': {'code': 503, 'message': 'The service is currently unavailable.', 'status': 'UNAVAILABLE'}}]"
    for f in raw:
        for line in f.read_text().splitlines():
            r = json.loads(line)
            if r.get("status") == 503 and r.get("error"):
                err = json.loads(r["error"])["error"]["message"] if r["error"].startswith("{") else r["error"]
                break
    lines = (d / "logs" / "bos-model-gateway-1.log").read_text().splitlines()
    for i in range(40):
        ok = i % 3 == 0
        lines.append(json.dumps({"model": "gemini-3.8-flash", "api": "gemini", "client": "brain", "status": 200 if ok else 503,
                                 "latency_ms": 1480.2 if ok else 212.4, "prompt_tokens": 61 if ok else 0,
                                 "completion_tokens": 3 if ok else 0, "cost_usd": 4.7e-05 if ok else 0.0}))
        if not ok:
            lines.append(f'INFO:     10.41.8.17:5{i:04d} - "POST /v1beta/models/gemini-3.8-flash:generateContent HTTP/1.1" 503 Service Unavailable')
    (d / "logs" / "bos-model-gateway-1.log").write_text("\n".join(lines) + "\n")
    g = j(d / "gateway.json")
    g["gateway_metrics"] = [m for m in g.get("gateway_metrics", []) if "gemini" not in m] + [
        'gateway_requests_total{api="gemini",model="gemini-3.8-flash",status="200"} 14.0',
        'gateway_requests_total{api="gemini",model="gemini-3.8-flash",status="503"} 26.0',
        f'# last upstream error for gemini-3.8-flash: {err[:160]}']
    w(d / "gateway.json", g)
    m = j(d / "metrics.json")
    m["gateway_errors_5xx"] = [{"t": p["t"], "v": (0 if k < len(m.get("gateway_latency_p95_ms", [])) - 8 else 3 + k % 2)}
                               for k, p in enumerate(m.get("gateway_latency_p95_ms") or [{"t": f"09:{x:02d}"} for x in range(20)])]
    w(d / "metrics.json", m)
    w(HERE / inc / "evidence" / "alarms.json", [{"name": "bos-staging-model-error-rate", "since": "2026-12-16 09:05:00+00:00",
        "reason": "Threshold Crossed: 3 out of the last 5 datapoints were greater than the threshold (5.0)."}])
    note(inc, "Written on a real healthy staging-model recording, with the gateway's real log format and the 503 message "
              f"Google returned during Week 2's benchmark (`{err[:80]}`). Our two models stay healthy throughout.")


if __name__ == "__main__":
    stg, mdl = Path(sys.argv[1]), Path(sys.argv[2])
    reader_stale(stg)
    tls_expiring(stg)
    gpu_oom(stg)
    gemini_503(mdl)
    print("written: inc-12, inc-13, inc-14, inc-15")
