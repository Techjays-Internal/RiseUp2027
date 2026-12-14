#!/usr/bin/env bash
# Runs ON a host through SSM (agentops/collect/record.sh sends it). Read-only: it changes nothing.
#   snapshot.sh <bucket> <name> <incident-id> <bos|model>
# Collects what the triage agent's tools return, into one bundle:
#   containers.json   every container: state, health, restarts, exit code, OOM-killed, image, started
#   events.json       docker events of the last 45 minutes (starts, dies, kills, OOMs, health changes)
#   logs/<c>.log      the last 45 minutes of each container's log (at most 400 lines), timestamped
#   host.json         disk, memory, swap, load, top processes, kernel OOM lines
#   bos.json          (bos) Brain queue and failed events per workspace, as BOS's own alerter reads them
#   preflight.txt     (bos) BOS's preflight, as releases run it
#   gateway.json      (model) gateway readiness, its Prometheus counters, llama.cpp slots
#   changes.json      the host's change log (/var/log/bos-changes.log) and config files' last-modified times
# Key-shaped strings are masked before upload. Uploads <bucket>/<name>/evidence/<incident-id>.tgz.
set -uo pipefail
BUCKET="${1:?bucket}"; NAME="${2:?name}"; ID="${3:?incident id}"; ROLE="${4:?bos|model}"
export AWS_DEFAULT_REGION=us-east-1
OUT=/tmp/evidence-$ID
rm -rf "$OUT" && mkdir -p "$OUT/logs"

python3 - "$OUT" <<'PY'
import json, subprocess, sys
out = sys.argv[1]
names = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split()
rows = []
for n in names:
    i = json.loads(subprocess.run(["docker", "inspect", n], capture_output=True, text=True).stdout or "[{}]")[0]
    st = i.get("State", {})
    rows.append({"name": n, "image": i.get("Config", {}).get("Image"), "status": st.get("Status"),
                 "running": st.get("Running"), "restarting": st.get("Restarting"), "exit_code": st.get("ExitCode"),
                 "oom_killed": st.get("OOMKilled"), "error": st.get("Error"), "started_at": st.get("StartedAt"),
                 "finished_at": st.get("FinishedAt"), "restart_count": i.get("RestartCount"),
                 "health": (st.get("Health") or {}).get("Status"),
                 "last_health_output": ((st.get("Health") or {}).get("Log") or [{}])[-1].get("Output", "")[-300:],
                 "memory_limit": i.get("HostConfig", {}).get("Memory")})
json.dump({"captured_at": subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True).stdout.strip(),
           "containers": rows}, open(f"{out}/containers.json", "w"), indent=1)
PY

for c in $(docker ps -a --format '{{.Names}}'); do
  docker logs --since 45m --timestamps "$c" 2>&1 | tail -400 > "$OUT/logs/$c.log"
done
# From the durable event log (agentops/collect/event-logger.sh): docker's own memory holds only 256 events.
python3 -c '
import json, time
keep, since = [], time.time() - 45 * 60
try:
    for line in open("/var/log/docker-events.log"):
        try: e = json.loads(line)
        except ValueError: continue
        if e.get("time", 0) < since: continue
        a = e.get("Actor", {}).get("Attributes", {})
        keep.append({"time": e.get("time"), "action": e.get("Action"), "container": a.get("name"), "exit_code": a.get("exitCode")})
except FileNotFoundError:
    pass
print(json.dumps(keep[-300:], indent=1))' > "$OUT/events.json"

python3 - "$OUT" <<'PY'
import json, os, shutil, subprocess, sys
out = sys.argv[1]
def sh(cmd): return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout
du = shutil.disk_usage("/")
mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo") if l.split(":")[0] in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")}
json.dump({
    "disk": {"used_pct": round(du.used / du.total * 100, 1), "used_gb": round(du.used / 1e9, 1), "total_gb": round(du.total / 1e9, 1)},
    "biggest_dirs": sh("du -xh --max-depth=2 /var/lib/docker /var/log /opt /tmp 2>/dev/null | sort -rh | head -8").splitlines(),
    "memory_mb": {k: v // 1024 for k, v in mem.items()},
    "load": open("/proc/loadavg").read().split()[:3],
    "cpus": os.cpu_count(),
    "uptime_s": float(open("/proc/uptime").read().split()[0]),
    "top_memory": sh("ps -eo pid,comm,%mem,%cpu --sort=-%mem | head -8").splitlines(),
    "biggest_files": [f"{int(l.split()[0]) / 1e9:.1f}G {l.split(None, 1)[1]}" for l in sorted(sh("find / -xdev -type f -size +500M -printf '%s %p\\n' 2>/dev/null").splitlines(), key=lambda l: -int(l.split()[0]))[:5]],   # added after r3: inc-04's file name was not in the evidence
    "top_cpu": sh("ps -eo pid,args:40,%cpu,%mem --sort=-%cpu | head -8").splitlines(),   # added after r1 missed inc-10
    "kernel_oom": sh("journalctl -k --since '-2h' --no-pager 2>/dev/null | grep -iE 'out of memory|oom-kill|killed process' | tail -10").splitlines(),
    "docker_df": sh("docker system df 2>/dev/null").splitlines(),
}, open(f"{out}/host.json", "w"), indent=1)
PY

# Recent changes on the host: the operator change log (releases and hand changes append to it) and
# when the config files last changed.
python3 - "$OUT" <<'PY'
import json, os, sys, time
out = sys.argv[1]
log = "/var/log/bos-changes.log"
lines = open(log).read().splitlines()[-20:] if os.path.exists(log) else []
files = {}
for f in ("/opt/salesops-v15/bos-v1.5/.env", "/opt/salesops-v15/bos-v1.5/docker-compose.yml", "/opt/salesops-v15/bos-v1.5/env/brain.env",
          "/opt/bos-model/release/serving/.env", "/opt/bos-model/release/serving/compose.yml", "/opt/bos-model/release/serving/compose.override.yml", "/opt/bos-model/release/gateway/routes.yaml"):
    if os.path.exists(f):
        files[f] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(f)))
json.dump({"change_log": lines, "config_modified": files}, open(f"{out}/changes.json", "w"), indent=1)
PY

if [[ "$ROLE" == "bos" ]]; then
  python3 - "$OUT" <<'PY'
import json, re, subprocess, sys
out = sys.argv[1]
pg = next((n for n in subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split() if n.endswith("postgres-1")), None)
def psql(db, sql):
    r = subprocess.run(["docker", "exec", pg, "psql", "-U", "postgres", "-d", db, "-At", "-F", "\t", "-c", sql], capture_output=True, text=True, timeout=30)
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return [l.split("\t") for l in r.stdout.splitlines() if l]
res = {"postgres_container": pg}
try:
    spaces = [r[0] for r in psql("bos_brain", "select table_schema from information_schema.tables where table_name='events' and table_schema like 'w\\_%'") if re.fullmatch(r"w_[0-9a-f]{20}", r[0])]
    res["workspaces"] = []
    for ws in spaces:
        # As BOS's own alerter (salesops-v15-alerts.py brain_due_sql / failed_sql): events due now, and
        # seconds since the Brain last started anything in this workspace.
        rows = psql("bos_brain", f"select status, count(*) from {ws}.events group by status")
        traced = psql("bos_brain", f"select count(*) from information_schema.tables where table_schema='{ws}' and table_name='trace_spans'")[0][0] != "0"
        idle = psql("bos_brain", f"select coalesce(extract(epoch from now() - max(started_at::timestamptz))::int, -1) from {ws}.trace_spans")[0][0] if traced else None
        failed = psql("bos_brain", f"select coalesce(reason,''), count(*) from {ws}.events where status='failed' and key not like '%preflight-%' group by 1 order by 2 desc limit 5")
        res["workspaces"].append({"workspace": ws[:8] + "...", "events_by_status": {s: int(c) for s, c in rows},
                                  "seconds_since_brain_last_started_work": int(idle) if idle not in (None, "-1") else None,
                                  "failed_reasons": [{"reason": r[:160], "count": int(c)} for r, c in failed]})
except Exception as e:  # noqa: BLE001 - a broken database is itself evidence
    res["error"] = f"{type(e).__name__}: {e}"
json.dump(res, open(f"{out}/bos.json", "w"), indent=1)
PY
  if [[ -f /opt/salesops-v15/bos-v1.5/scripts/preflight.sh ]]; then
    (cd /opt/salesops-v15/bos-v1.5 && HOME=/root PREFLIGHT_HUBSPOT=false timeout 240 scripts/preflight.sh --skip-email 2>&1 \
      | sed 's/\x1b\[[0-9;]*m//g' | tail -40) > "$OUT/preflight.txt" || true
  fi
fi

if [[ "$ROLE" == "model" ]]; then
  python3 - "$OUT" <<'PY'
import json, subprocess, sys, urllib.request
out = sys.argv[1]
def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r: return r.status, r.read().decode()
    except Exception as e:  # noqa: BLE001
        return getattr(e, "code", 0), str(e)[:200]
res = {}
res["ready_status"], res["ready"] = get("http://127.0.0.1:8088/health/ready")
_, m = get("http://127.0.0.1:8088/metrics")
res["gateway_metrics"] = [l for l in m.splitlines() if l.startswith(("gateway_requests_total", "gateway_rejected_total", "gateway_inflight", "gateway_request_seconds_sum", "gateway_request_seconds_count"))]
for name, port in (("llm-base", 8081), ("llm-ft", 8082)):
    s, body = get(f"http://127.0.0.1:{port}/health")
    _, met = get(f"http://127.0.0.1:{port}/metrics")
    res[name] = {"health_status": s, "health": body[:200],
                 "metrics": [l for l in met.splitlines() if l.startswith(("llamacpp:requests_processing", "llamacpp:requests_deferred", "llamacpp:prompt_tokens_total", "llamacpp:tokens_predicted_total"))]}
res["docker_stats"] = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}"], capture_output=True, text=True).stdout.splitlines()
json.dump(res, open(f"{out}/gateway.json", "w"), indent=1)
PY
fi

# Mask anything key-shaped before the bundle leaves the host.
python3 - "$OUT" <<'PY'
import pathlib, re, sys
pat = [(re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "[masked-google-key]"), (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[masked]"),
       (re.compile(r"(?i)((?:password|secret|token|api[_-]?key)\s*[=:]\s*)[^\s,'\"]{6,}"), r"\1[masked]"),
       (re.compile(r"gAAAA[0-9A-Za-z_\-]{40,}"), "[masked-fernet]")]
for f in pathlib.Path(sys.argv[1]).rglob("*"):
    if f.is_file():
        t = f.read_text(errors="replace")
        for p, r in pat: t = p.sub(r, t)
        f.write_text(t)
PY

tar -czf "/tmp/evidence-$ID.tgz" -C "$OUT" .
aws s3 cp --only-show-errors "/tmp/evidence-$ID.tgz" "s3://$BUCKET/$NAME/evidence/$ID.tgz"
echo "evidence: s3://$BUCKET/$NAME/evidence/$ID.tgz ($(du -h "/tmp/evidence-$ID.tgz" | cut -f1))"
rm -rf "$OUT" "/tmp/evidence-$ID.tgz"
