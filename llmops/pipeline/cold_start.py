"""Cold start of the llm-gateway-demo services on ECS Fargate: scale-out decision -> task running ->
first healthy -> first token. For the live run on the dev stack (it changes the service's task count and
restores it; never run it on a stack that serves real traffic).

  model    0 -> 1 model task (the model is the slow one: image ~780 MB compressed, GGUF load). Timeline:
           update-service -> task created -> image pulled -> container started (ECS timestamps) ->
           first successful finance-local completion through the gateway (= first token; max_tokens 5).
  gateway  N -> N+1 gateway tasks (what a scale-out does). Timeline: update-service -> task created ->
           image pulled -> started -> the new task's IP is healthy in the load balancer's target group.

Application Auto Scaling is suspended on the service for the measurement and resumed afterwards, and the
original desired count is restored, also on error or Ctrl-C.

  python cold_start.py --service model --base-url http://<alb>/v1 --i-own-this-dev-stack --repeat 3
  python cold_start.py --service gateway --i-own-this-dev-stack --repeat 3

Writes results/cold-start-<label>.json. Needs AWS credentials for the dev account (ecs, elbv2,
application-autoscaling) and, for --service model, the gateway key in $LITELLM_MASTER_KEY.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from datetime import datetime

from common import RESULTS, SYSTEM
from versions import versions

POLL = 1.0
TIMEOUT = 900


def seconds(start: float, ts) -> float | None:
    """Seconds from start (epoch) to an ECS timestamp (datetime) or epoch float; None if missing."""
    if ts is None:
        return None
    t = ts.timestamp() if isinstance(ts, datetime) else float(ts)
    return round(t - start, 1)


def timeline(t0: float, task: dict, ready_at: float | None, ready_name: str) -> dict:
    """Seconds from the update-service call to each step of the new task's start."""
    return {"task_created_s": seconds(t0, task.get("createdAt")),
            "image_pull_started_s": seconds(t0, task.get("pullStartedAt")),
            "image_pulled_s": seconds(t0, task.get("pullStoppedAt")),
            "container_started_s": seconds(t0, task.get("startedAt")),
            f"{ready_name}_s": seconds(t0, ready_at)}


def summarise(runs: list[dict]) -> dict:
    keys = [k for k in runs[0] if k.endswith("_s")] if runs else []
    out = {}
    for k in keys:
        vals = [r[k] for r in runs if r.get(k) is not None]
        if vals:
            out[k] = {"median": round(statistics.median(vals), 1), "min": min(vals), "max": max(vals), "n": len(vals)}
    return out


class Stack:
    def __init__(self, cluster: str, service: str):
        import boto3
        self.ecs, self.elb, self.aas = boto3.client("ecs"), boto3.client("elbv2"), boto3.client("application-autoscaling")
        self.cluster, self.service = cluster, service
        self.resource_id = f"service/{cluster}/{service}"

    def describe(self) -> dict:
        return self.ecs.describe_services(cluster=self.cluster, services=[self.service])["services"][0]

    def task_arns(self) -> set[str]:
        return set(self.ecs.list_tasks(cluster=self.cluster, serviceName=self.service, desiredStatus="RUNNING")["taskArns"])

    def task(self, arn: str) -> dict:
        return self.ecs.describe_tasks(cluster=self.cluster, tasks=[arn])["tasks"][0]

    def set_desired(self, n: int) -> float:
        t0 = time.time()
        self.ecs.update_service(cluster=self.cluster, service=self.service, desiredCount=n)
        return t0

    def scaling(self, suspended: bool) -> bool:
        """Suspend or resume Application Auto Scaling; False when the service has no scalable target."""
        found = self.aas.describe_scalable_targets(ServiceNamespace="ecs", ResourceIds=[self.resource_id])["ScalableTargets"]
        if not found:
            return False
        state = {k: suspended for k in ("DynamicScalingInSuspended", "DynamicScalingOutSuspended", "ScheduledScalingSuspended")}
        self.aas.register_scalable_target(ServiceNamespace="ecs", ResourceId=self.resource_id,
                                          ScalableDimension="ecs:service:DesiredCount", SuspendedState=state)
        return True

    def wait(self, cond, what: str):
        end = time.time() + TIMEOUT
        while time.time() < end:
            v = cond()
            if v:
                return v
            time.sleep(POLL)
        raise TimeoutError(f"{what} not reached within {TIMEOUT} s")

    def target_healthy(self, ip: str) -> bool:
        tg = self.describe()["loadBalancers"][0]["targetGroupArn"]
        targets = self.elb.describe_target_health(TargetGroupArn=tg)["TargetHealthDescriptions"]
        return any(d["Target"]["Id"] == ip and d["TargetHealth"]["State"] == "healthy" for d in targets)


def task_ip(task: dict) -> str | None:
    for att in task.get("attachments", []):
        for d in att.get("details", []):
            if d["name"] == "privateIPv4Address":
                return d["value"]
    return None


def first_token(base_url: str, key: str) -> bool:
    import urllib.request
    body = {"model": "finance-local", "temperature": 0, "max_tokens": 5,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "Stocks rally after earnings beat"}]}
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001 - not ready yet
        return False


def measure_once(st: Stack, service: str, base_url: str, key: str, original: int) -> dict:
    if service == "model":
        st.set_desired(0)
        st.wait(lambda: not st.task_arns() and st.describe()["runningCount"] == 0, "model scaled to 0")
        before = set()
        t0 = st.set_desired(max(original, 1))
    else:
        before = st.task_arns()
        t0 = st.set_desired(original + 1)
    arn = st.wait(lambda: next(iter(st.task_arns() - before), None), "new task")
    if service == "model":
        st.wait(lambda: first_token(base_url, key), "first finance-local completion")
        ready, name = time.time(), "first_token"
    else:
        ip = st.wait(lambda: task_ip(st.task(arn)), "task IP")
        st.wait(lambda: st.target_healthy(ip), "healthy target")
        ready, name = time.time(), "first_healthy"
    task = st.wait(lambda: (t := st.task(arn)).get("startedAt") and t, "task started")
    return {"started_at": round(t0, 1), **timeline(t0, task, ready, name)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--service", choices=["model", "gateway"], required=True)
    ap.add_argument("--cluster", default="llm-gateway-demo")
    ap.add_argument("--base-url", default="", help="gateway base URL ending in /v1 (needed for --service model)")
    ap.add_argument("--api-key-env", default="LITELLM_MASTER_KEY")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--settle-seconds", type=float, default=60, help="pause between repeats")
    ap.add_argument("--label", default="aws")
    ap.add_argument("--i-own-this-dev-stack", action="store_true", help="required: the script changes the task count")
    a = ap.parse_args()
    if not a.i_own_this_dev_stack:
        raise SystemExit("refusing: this changes the service's task count; pass --i-own-this-dev-stack on a dev stack")
    key = os.environ.get(a.api_key_env, "")
    if a.service == "model" and not (a.base_url and key):
        raise SystemExit("--service model needs --base-url and the gateway key in $" + a.api_key_env)

    st = Stack(a.cluster, a.service)
    original = st.describe()["desiredCount"]
    suspended = st.scaling(True)
    runs = []
    try:
        for i in range(a.repeat):
            if i:
                st.set_desired(original)
                time.sleep(a.settle_seconds)
            r = measure_once(st, a.service, a.base_url, key, original)
            runs.append(r)
            print(json.dumps(r), flush=True)
    finally:
        st.set_desired(original)
        if suspended:
            st.scaling(False)
    out = {"label": a.label, "service": a.service, "cluster": a.cluster, "runs": runs, "summary": summarise(runs),
           "versions": versions()}
    path = RESULTS / f"cold-start-{a.service}-{a.label}.json"
    path.write_text(json.dumps(out, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()
