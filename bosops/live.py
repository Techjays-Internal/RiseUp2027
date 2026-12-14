"""LiveEnv: run two runbooks FOR REAL against the Week 2 local Docker stack.

  restart_service  -> `docker restart <container>` for allow-listed containers
  warm_model       -> tiny generate request to Ollama with keep_alive

Everything else falls back to SimEnv and says mode="simulated". Container names
map explicitly (no string building from model output): the runbook layer has
already validated the param against an enum, and we map it again here.
"""
import json
import subprocess
import time
import urllib.request

from .runbooks import RunbookError, SimEnv

CONTAINERS = {"finetuned-server": "bos-finetuned-server", "model-gateway": "bos-gateway", "ollama": "bos-ollama"}
LIVE_RUNBOOKS = {"restart_service", "warm_model"}
OLLAMA = "http://localhost:11434"


def _docker(*args, timeout=30):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


class LiveEnv(SimEnv):
    mode = "live+simulated"

    def _live(self, rid, p):
        return rid == "restart_service" and p["service"] in CONTAINERS or rid == "warm_model"

    def pre_service_known(self, p):
        super().pre_service_known(p)

    def plan(self, rid, p):
        if rid == "restart_service" and p["service"] in CONTAINERS:
            r = _docker("inspect", "-f", "{{.State.Status}} restarts={{.RestartCount}}", CONTAINERS[p["service"]])
            return f"LIVE: would `docker restart {CONTAINERS[p['service']]}` (now: {r.stdout.strip() or r.stderr.strip()})"
        if rid == "warm_model":
            return f"LIVE: would POST /api/generate keep_alive=30m to Ollama for a tiny prompt ({p['model']} -> qwen2.5 local tag)"
        return "SIMULATED: " + super().plan(rid, p)

    def do(self, rid, p):
        if rid == "restart_service" and p["service"] in CONTAINERS:
            name = CONTAINERS[p["service"]]
            before = _docker("inspect", "-f", "{{.State.StartedAt}}", name).stdout.strip()
            r = _docker("restart", name, timeout=60)
            if r.returncode != 0:
                raise RunbookError(f"docker restart failed: {r.stderr.strip()}")
            return {"container": name, "started_at_before": before, "live": True}
        if rid == "warm_model":
            t0 = time.time()
            body = json.dumps({"model": "qwen2.5:1.5b", "prompt": "ok", "stream": False, "keep_alive": "30m",
                               "options": {"num_predict": 1}}).encode()
            urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", body, {"Content-Type": "application/json"}), timeout=120).read()
            return {"was": False, "live": True, "warm_s": round(time.time() - t0, 2)}
        return super().do(rid, p)

    def verify(self, rid, p):
        if rid == "restart_service" and p["service"] in CONTAINERS:
            name = CONTAINERS[p["service"]]
            for _ in range(30):
                r = _docker("inspect", "-f", "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}", name)
                st, _, health = r.stdout.strip().partition("|")
                if st == "running" and health in ("", "healthy"):
                    return True
                time.sleep(2)
            return False
        if rid == "warm_model":
            out = json.load(urllib.request.urlopen(OLLAMA + "/api/ps", timeout=10))
            return any(m["name"].startswith("qwen2.5") for m in out.get("models", []))
        return super().verify(rid, p)

    def undo(self, rid, p, tok):
        if tok.get("live") and rid == "restart_service":
            return  # a restart cannot be un-done; the rollback is "recreate previous container", which compose restart already did
        if tok.get("live") and rid == "warm_model":
            body = json.dumps({"model": "qwen2.5:1.5b", "keep_alive": 0}).encode()
            urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", body, {"Content-Type": "application/json"}), timeout=30).read()
            return
        super().undo(rid, p, tok)
