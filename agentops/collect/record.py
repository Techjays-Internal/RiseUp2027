"""Record one incident's evidence so it can be replayed offline (run from the laptop).

  python agentops/collect/record.py <incident-id> staging [staging-model]

For each environment:
  - runs agentops/collect/snapshot.sh on its host through SSM (read-only) and downloads the bundle
  - CloudWatch, last 60 minutes, 1-minute points: host CPU, memory, disk, status checks, and for
    staging-model the gateway's latency p95, requests and 5xx errors
  - alarms in ALARM state right now
  - deploy history: the last releases (evidence/deploys/) and approved infrastructure changes
    (evidence/approvals/) for that environment
into agentops/incidents/<incident-id>/evidence/<env>/. Uses the sandbox profile from config.aws.env.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
cfg = dict(re.findall(r"^([A-Z_]+)=['\"]?([^'\"\n]*)", (ROOT / "config.aws.env").read_text(), re.M))
ENV = {**os.environ, "AWS_PROFILE": cfg["AWS_PROFILE"], "AWS_REGION": cfg["AWS_REGION"], "AWS_DEFAULT_REGION": cfg["AWS_REGION"]}
BUCKET = cfg["ARTIFACT_BUCKET"]
ROLE = {"staging": "bos", "staging-model": "model"}


def aws(*args: str) -> dict:
    r = subprocess.run(["aws", *args, "--output", "json"], capture_output=True, text=True, env=ENV, check=True)
    return json.loads(r.stdout or "{}")


def instance_id(env: str) -> str:
    return subprocess.run(["terraform", "output", "-raw", "instance_id"], cwd=ROOT / "envs" / "bos" / env,
                          capture_output=True, text=True, env=ENV, check=True).stdout.strip()


def metrics(env: str, iid: str, now: dt.datetime) -> dict:
    q = [("cpu_pct", "AWS/EC2", "CPUUtilization", [("InstanceId", iid)], "Average"),
         ("status_check_failed", "AWS/EC2", "StatusCheckFailed", [("InstanceId", iid)], "Maximum")]
    for m in aws("cloudwatch", "list-metrics", "--namespace", "CWAgent", "--dimensions", f"Name=InstanceId,Value={iid}")["Metrics"]:
        label = {"mem_used_percent": "memory_used_pct", "disk_used_percent": "disk_used_pct"}.get(m["MetricName"])
        if label:
            q.append((label, "CWAgent", m["MetricName"], [(d["Name"], d["Value"]) for d in m["Dimensions"]], "Average"))
    if env == "staging-model":
        for label, name, stat in (("gateway_latency_p95_ms", "Latency", "p95"), ("gateway_requests", "Requests", "Sum"),
                                  ("gateway_errors_5xx", "Errors", "Sum")):
            q.append((label, "BOS/ModelGateway", name, [("Environment", "staging-model")], stat))
    queries = [{"Id": f"m{i}", "Label": label, "ReturnData": True, "MetricStat": {
        "Metric": {"Namespace": ns, "MetricName": name, "Dimensions": [{"Name": k, "Value": v} for k, v in dims]},
        "Period": 60, "Stat": stat}} for i, (label, ns, name, dims, stat) in enumerate(q)]
    data = aws("cloudwatch", "get-metric-data", "--metric-data-queries", json.dumps(queries),
               "--start-time", (now - dt.timedelta(minutes=60)).isoformat(), "--end-time", now.isoformat())
    out = {}
    for r in data.get("MetricDataResults", []):
        pts = sorted(zip(r["Timestamps"], r["Values"]))
        out[r["Label"]] = [{"t": t[11:16], "v": round(v, 2)} for t, v in pts]
    return out


def alarms() -> list[dict]:
    return [{"name": a["AlarmName"], "since": a["StateUpdatedTimestamp"], "reason": a["StateReason"][:240]}
            for a in aws("cloudwatch", "describe-alarms", "--state-value", "ALARM")["MetricAlarms"]]


def deploys(env: str) -> dict:
    tag = "bos-staging-model" if env == "staging-model" else "bos-staging"
    rel = []
    for f in sorted((ROOT / "evidence" / "deploys").glob(f"{tag}-2*.log"))[-6:]:
        text = f.read_text(errors="replace")
        rel.append({"release_log": f.name, "at": f.name.split("-")[-1].removesuffix(".log"),
                    "result": "Success" if "--- Success" in text else ("Failed" if "--- Failed" in text else "unknown"),
                    "last_lines": text.strip().splitlines()[-4:]})
    log = ROOT / "evidence" / "approvals" / f"{tag}.log"
    infra = [dict(zip(("at", "action", "env", "who", "changes", "destroys", "plan"), l.split("\t")))
             for l in log.read_text().splitlines()[-6:]] if log.exists() else []
    for r in infra:
        r.pop("who", None)
    return {"releases": rel, "infrastructure_changes": infra}


def main() -> None:
    incident, envs = sys.argv[1], sys.argv[2:] or ["staging"]
    base = ROOT / "agentops" / "incidents" / incident / "evidence"
    now = dt.datetime.now(dt.timezone.utc)
    for env in envs:
        name = "bos-staging-model" if env == "staging-model" else "bos-staging"
        d = base / env
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(ROOT / "scripts" / "aws" / "run-on-host.sh"), "bos", env, str(ROOT / "agentops" / "collect" / "snapshot.sh"),
                        BUCKET, name, incident, ROLE[env]], env=ENV, check=True, stdout=subprocess.DEVNULL)
        tgz = d / "bundle.tgz"
        subprocess.run(["aws", "s3", "cp", "--only-show-errors", f"s3://{BUCKET}/{name}/evidence/{incident}.tgz", str(tgz)], env=ENV, check=True)
        with tarfile.open(tgz) as t:
            t.extractall(d, filter="data")
        tgz.unlink()
        (d / "metrics.json").write_text(json.dumps(metrics(env, instance_id(env), now), indent=1))
        (d / "deploys.json").write_text(json.dumps(deploys(env), indent=1))
        print(f"{incident}/{env}: {sum(1 for _ in d.rglob('*') if _.is_file())} files")
    (base / "alarms.json").write_text(json.dumps(alarms(), indent=1, default=str))
    (base.parent / "recorded_at.txt").write_text(now.isoformat() + "\n")


if __name__ == "__main__":
    main()
