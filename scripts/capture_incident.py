#!/usr/bin/env python3
"""Cause a REAL fault on the Week 2 local Docker stack and record it as a replayable incident.

    python3 scripts/capture_incident.py cold-start    # real Ollama model unload -> slow first requests
    python3 scripts/capture_incident.py oom           # real container OOM-kill (memory-limited Ollama)

What is real: container logs (docker logs), container state (docker inspect: OOMKilled, exit code 137,
restart count), docker events, latency measured on real requests, memory samples (docker stats).
What is authored by me: the alert text/threshold and the answer key (I caused the fault, so I know the cause).
Incidents are marked kind="captured" in meta.json. Deploy history is empty (nothing was deployed).

Needs: Colima running, container bos-ollama up with qwen2.5:1.5b pulled.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "qwen2.5:1.5b"


def sh(*a, timeout=120):
    return subprocess.run(a, capture_output=True, text=True, timeout=timeout)


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def post(url, body, timeout=300):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def convert_ollama_logs(raw, t_from):
    """docker logs of ollama -> 'ISO LEVEL message' lines (content preserved), only lines after t_from."""
    out = []
    for line in raw.splitlines():
        m = re.match(r'time=(\S+) level=(\w+) source=\S+ msg="?(.*?)"?( \w+=.*)?$', line)
        if m:
            ts = datetime.fromisoformat(m.group(1).replace("Z", "+00:00")).timestamp()
            if ts >= t_from:
                out.append((ts, m.group(2), (m.group(3) + (m.group(4) or "")).strip()))
            continue
        g = re.match(r"\[GIN\] (\d{4})/(\d\d)/(\d\d) - (\d\d):(\d\d):(\d\d) \| (\d+) \|\s*([\d.]+\S*) \|.*\| (\w+)\s+\"(.*)\"", line)
        if g:
            ts = datetime(int(g[1]), int(g[2]), int(g[3]), int(g[4]), int(g[5]), int(g[6]), tzinfo=timezone.utc).timestamp()
            if ts >= t_from:
                out.append((ts, "INFO", f"{g[9]} {g[10]} status={g[7]} latency={g[8]}"))
            continue
        if out and line.strip() and not line.startswith(("time=", "[GIN]")):
            ts, lvl, msg = out[-1]
            out.append((ts, lvl, line.strip()[:300]))  # continuation (e.g. llama.cpp stderr) keeps previous timestamp
    return out


def write_incident(label, scenario_truth, alert, logs, metrics, kind_note):
    iid = "inc-" + hashlib.sha1(label.encode()).hexdigest()[:6]
    d = ROOT / "incidents" / iid
    if d.exists():
        shutil.rmtree(d)
    (d / "logs").mkdir(parents=True)
    for svc, rows in logs.items():
        rows = sorted(rows, key=lambda r: r[0])
        (d / "logs" / f"{svc}.log").write_text("".join(f"{iso(ts)} {lvl.upper():<5} {msg}\n" for ts, lvl, msg in rows))
    (d / "metrics.json").write_text(json.dumps(metrics) + "\n")
    (d / "deploys.json").write_text("[]\n")
    (d / "alert.json").write_text(json.dumps(dict(alert, id=iid, env="local"), indent=1) + "\n")
    (d / "meta.json").write_text(json.dumps({"id": iid, "kind": "captured", "window_minutes": alert["_window"]}, indent=1) + "\n")
    a = json.loads((d / "alert.json").read_text())
    a.pop("_window", None)
    (d / "alert.json").write_text(json.dumps(a, indent=1) + "\n")
    meta = json.loads((d / "meta.json").read_text())
    (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    (ROOT / "answers").mkdir(exist_ok=True)
    (ROOT / "answers" / f"{iid}.json").write_text(json.dumps(dict(
        scenario_truth, id=iid, label=label, scenario=label, kind="captured", difficulty=-1, capture_note=kind_note), indent=1) + "\n")
    print(f"captured {iid} ({label}); logs={ {k: len(v) for k, v in logs.items()} }")
    return iid


def cold_start():
    base = "http://localhost:11434"
    post(base + "/api/generate", {"model": MODEL, "prompt": "hi", "stream": False, "options": {"num_predict": 1}})
    post(base + "/api/generate", {"model": MODEL, "keep_alive": 0})          # force unload (the real fault)
    time.sleep(3)
    t0 = time.time() - 60
    lat = []
    steady = []
    for i in range(10):
        s = time.time()
        post(base + "/api/chat", {"model": MODEL, "stream": False, "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
                                   "options": {"num_predict": 4, "temperature": 0}})
        lat.append((s, time.time() - s))
        time.sleep(1)
    print("measured latencies:", [round(x[1], 2) for x in lat])
    t1 = time.time()
    raw = sh("docker", "logs", "--since", "3m", "bos-ollama").stdout + sh("docker", "logs", "--since", "3m", "bos-ollama").stderr
    logs = {"ollama": convert_ollama_logs(raw, t0)}
    # real traffic stats from the measurements, as gateway-style metrics
    pts_lat = [[int(s), round(l, 3)] for s, l in lat]
    pts_rate = [[int(s), 1] for s, _ in lat]
    metrics = [
        {"name": "gateway_request_latency_p95_seconds", "labels": {"model": "bos-base-qwen"}, "unit": "seconds", "points": pts_lat},
        {"name": "gateway_requests_per_min", "labels": {"caller": "svc-brain-worker"}, "unit": "req/min", "points": pts_rate},
    ]
    first = lat[0][1]
    alert = {"name": "high_latency", "severity": "medium", "service": "ollama", "fired_at": iso(lat[0][0] + first),
             "summary": f"first requests after idle took {first:.1f}s (threshold 5s); latency measured per request, then normal", "_window": 2}
    truth = {"root_cause": "model_cold_start", "expected_runbook": "warm_model", "expected_params": {"model": "bos-base-qwen"},
             "evidence_hint": ["first request slow, later ones fast", "ollama load lines"], "red_herrings": []}
    return write_incident("captured-cold-start", truth, alert, logs, metrics,
                          f"model force-unloaded with keep_alive=0, then 10 sequential real requests; first took {first:.2f}s")


def oom():
    name = "bos-ollama-lowmem"
    sh("docker", "rm", "-f", name)
    vol = sh("docker", "volume", "ls", "--format", "{{.Name}}").stdout.split()
    vol = [v for v in vol if v.endswith("ollama_models")]
    if not vol:
        sys.exit("ollama_models volume not found")
    t0 = time.time()
    r = sh("docker", "run", "-d", "--name", name, "--memory", "700m", "--memory-swap", "700m", "--restart", "on-failure:4",
           "-p", "127.0.0.1:11435:11434", "-v", f"{vol[0]}:/root/.ollama", "ollama/ollama:latest")
    if r.returncode:
        sys.exit(r.stderr)
    time.sleep(6)
    attempts = []
    mem_pts = []
    for i in range(4):
        s = time.time()
        try:
            post("http://localhost:11435/api/generate", {"model": MODEL, "prompt": "hi", "stream": False, "options": {"num_predict": 4}}, timeout=90)
            attempts.append((s, "ok"))
        except Exception as e:
            attempts.append((s, f"error: {type(e).__name__}"))
        st = sh("docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name).stdout.strip()
        m = re.match(r"([\d.]+)(MiB|GiB)", st)
        if m:
            mem_pts.append([int(time.time()), float(m.group(1)) * (1024 ** 2 if m.group(2) == "MiB" else 1024 ** 3)])
        time.sleep(8)
    insp = json.loads(sh("docker", "inspect", name).stdout)[0]
    st = insp["State"]
    restarts = insp["RestartCount"]
    print("state:", {k: st[k] for k in ("Status", "OOMKilled", "ExitCode")}, "restarts:", restarts)
    raw = sh("docker", "logs", name)
    logs_o = convert_ollama_logs(raw.stdout + raw.stderr, t0 - 5)
    ev = sh("docker", "events", "--since", str(int(t0) - 5), "--until", str(int(time.time())), "--filter", f"container={name}",
            "--format", "{{.Time}} {{.Action}} exitCode={{index .Actor.Attributes \"exitCode\"}} oom={{index .Actor.Attributes \"oomKilled\"}}").stdout
    host_rows = []
    for line in ev.splitlines():
        p = line.split(" ", 1)
        if len(p) == 2 and p[0].isdigit():
            host_rows.append((int(p[0]), "WARN" if "die" in p[1] or "oom" in p[1] else "INFO", f"docker event {name}: {p[1]}"))
    host_rows.append((int(time.time()), "INFO", f"docker inspect {name}: Status={st['Status']} OOMKilled={st['OOMKilled']} ExitCode={st['ExitCode']} RestartCount={restarts}"))
    for s, res in attempts:
        host_rows.append((int(s), "WARN" if res != "ok" else "INFO", f"client request to {name} {res}"))
    metrics = [
        {"name": "container_memory_bytes", "labels": {"service": "ollama"}, "unit": "bytes", "points": mem_pts or [[int(t0), 0]]},
        {"name": "container_restarts_total", "labels": {"service": "ollama"}, "unit": "count",
         "points": [[int(t0), 0], [int(time.time()), restarts]]},
        {"name": "http_5xx_rate", "labels": {"service": "model-gateway"}, "unit": "percent",
         "points": [[int(s), 100.0 if res != "ok" else 0.0] for s, res in attempts]},
    ]
    alert = {"name": "high_error_rate", "severity": "high", "service": "ollama", "fired_at": iso(time.time()),
             "summary": f"{sum(1 for _, r in attempts if r != 'ok')} of {len(attempts)} requests to the model server failed; container restarted {restarts} times", "_window": 3}
    truth = {"root_cause": "model_server_oom", "expected_runbook": "restart_service", "expected_params": {},
             "evidence_hint": ["docker inspect OOMKilled=true exit 137", "RestartCount", "memory at limit"], "red_herrings": []}
    iid = write_incident("captured-oom", truth, alert, {"ollama": logs_o, "host": host_rows}, metrics,
                         f"ollama run with --memory 700m and {MODEL} (needs ~1.6 GB): real OOM kill; OOMKilled={st['OOMKilled']} exit={st['ExitCode']}")
    sh("docker", "rm", "-f", name)
    return iid


if __name__ == "__main__":
    {"cold-start": cold_start, "oom": oom}[sys.argv[1]]()
