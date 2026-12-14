"""Server-side latency for each benchmark window, from the load balancer's own metrics.

The benchmark runs from the engineer's laptop over the internet, so its latency includes the network.
TargetResponseTime (AWS/ApplicationELB) is measured inside AWS: from the load balancer sending the
request to the gateway until the response headers come back. Also reads the model service's CPU.

CloudWatch keeps these metrics at one-minute resolution, and the benchmark windows run back to back, so
a minute can contain traffic from two windows (two routes or two concurrency levels). Mixing them would
attribute one window's latency to another. Rule used here:
  - only minutes touched by exactly one benchmark window (across every bench-*.json with timestamps)
    are used for that window;
  - a window with no such minute gets server_p50_ms / server_p95_ms / model_cpu_max_pct = null and
    server_shared_minute = true (shown as "—" in live-benchmark.md);
  - model CPU is only recorded for the self-hosted model route (Bedrock routes do not use that task).
The per-window value is the median of the per-minute p50s and the maximum of the per-minute p95s.

Read-only AWS calls only (describe/list/get). If the load balancer has since been destroyed, its
dimensions are recovered from CloudWatch list_metrics (metrics are kept for 15 days).

  python alb_latency.py --bench aws-internet --app llm-gateway-demo
  python alb_latency.py --bench aws-internet --offline   # only apply the shared-minute rule to stored values
"""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from common import RESULTS, rel

SERVER_KEYS = ("server_p50_ms", "server_p95_ms", "model_cpu_max_pct")


def minutes(lvl: dict) -> set[int]:
    """CloudWatch minute buckets (epoch minutes) a benchmark window touches."""
    return set(range(int(lvl["started_at"] // 60), int(lvl["ended_at"] // 60) + 1))


def all_windows(results: Path = RESULTS) -> list[tuple[str, str, int, set[int]]]:
    """(bench label, route, concurrency, minutes) for every timed window in every benchmark file."""
    out = []
    for p in sorted(results.glob("bench-*.json")):
        b = json.loads(p.read_text())
        for route, data in b.get("routes", {}).items():
            for lvl in data["levels"]:
                if "started_at" in lvl and "ended_at" in lvl:
                    out.append((b.get("label", p.stem), route, lvl["concurrency"], minutes(lvl)))
    return out


def exclusive_minutes(key: tuple[str, str, int], windows: list[tuple[str, str, int, set[int]]]) -> list[int]:
    """Minutes of window `key` that no other window touches."""
    own = next(m for (*k, m) in windows if tuple(k) == key)
    others = set().union(*(m for (*k, m) in windows if tuple(k) != key))
    return sorted(own - others)


def mark_shared(lvl: dict) -> None:
    for k in SERVER_KEYS:
        lvl[k] = None
    lvl["server_shared_minute"] = True


class Metrics:
    """Thin read-only CloudWatch reader for one load balancer + target group and the ECS model service."""

    def __init__(self, app: str, model_service: str = "model"):
        import boto3
        self.cw, self.app, self.model_service = boto3.client("cloudwatch"), app, model_service
        self.dims = self._alb_dims(boto3.client("elbv2"))

    def _alb_dims(self, elb) -> list[list[dict]]:
        try:
            lb = elb.describe_load_balancers(Names=[f"{self.app}-gateway"])["LoadBalancers"][0]
            tg = elb.describe_target_groups(LoadBalancerArn=lb["LoadBalancerArn"])["TargetGroups"][0]
            return [[{"Name": "LoadBalancer", "Value": lb["LoadBalancerArn"].split("loadbalancer/")[1]},
                     {"Name": "TargetGroup", "Value": tg["TargetGroupArn"].split(":")[-1]}]]
        except elb.exceptions.LoadBalancerNotFoundException:
            pass
        found = []                    # stack destroyed: every LB+TG pair of this app that still has metrics
        for page in self.cw.get_paginator("list_metrics").paginate(Namespace="AWS/ApplicationELB",
                                                                   MetricName="TargetResponseTime"):
            for m in page["Metrics"]:
                d = {x["Name"]: x["Value"] for x in m["Dimensions"]}
                if set(d) == {"LoadBalancer", "TargetGroup"} and d["LoadBalancer"].startswith(f"app/{self.app}-gateway/"):
                    found.append(m["Dimensions"])
        return found

    def minute(self, m: int) -> tuple[dict | None, float | None]:
        start = datetime.fromtimestamp(m * 60, UTC)
        end = start + timedelta(minutes=1)
        point = None
        for dims in self.dims:        # the LB that was serving at that minute is the one with data
            pts = self.cw.get_metric_statistics(Namespace="AWS/ApplicationELB", MetricName="TargetResponseTime", Dimensions=dims,
                                                StartTime=start, EndTime=end, Period=60, ExtendedStatistics=["p50", "p95"])["Datapoints"]
            if pts:
                point = pts[0]["ExtendedStatistics"]
                break
        cpu = self.cw.get_metric_statistics(Namespace="AWS/ECS", MetricName="CPUUtilization",
                                            Dimensions=[{"Name": "ClusterName", "Value": self.app},
                                                        {"Name": "ServiceName", "Value": self.model_service}],
                                            StartTime=start, EndTime=end, Period=60, Statistics=["Maximum"])["Datapoints"]
        return point, (cpu[0]["Maximum"] if cpu else None)


def summarise(per_minute: list[tuple[dict | None, float | None]], model_route: bool) -> dict:
    lat = [p for p, _ in per_minute if p]
    cpu = [c for _, c in per_minute if c is not None]
    p50s = sorted(p["p50"] for p in lat)
    return {"server_p50_ms": round(1000 * p50s[len(p50s) // 2], 1) if lat else None,
            "server_p95_ms": round(1000 * max(p["p95"] for p in lat), 1) if lat else None,
            "model_cpu_max_pct": round(max(cpu), 1) if cpu and model_route else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", required=True)
    ap.add_argument("--app", default="llm-gateway-demo")
    ap.add_argument("--model-route", default="finance-local", help="route served by the self-hosted model task")
    ap.add_argument("--offline", action="store_true", help="no AWS calls: null the stored values of windows with no exclusive minute")
    a = ap.parse_args()

    path = RESULTS / f"bench-{a.bench}.json"
    bench = json.loads(path.read_text())
    windows = all_windows()
    cw = None if a.offline else Metrics(a.app)
    for route, data in bench["routes"].items():
        for lvl in data["levels"]:
            if "started_at" not in lvl:
                continue
            own = exclusive_minutes((bench["label"], route, lvl["concurrency"]), windows)
            lvl["server_minutes_used"] = len(own)
            lvl["server_minutes_total"] = len(minutes(lvl))
            if not own:
                mark_shared(lvl)
            elif cw is not None:
                lvl.update(summarise([cw.minute(m) for m in own], route == a.model_route))
                lvl["server_shared_minute"] = False
            elif lvl["server_minutes_used"] < lvl["server_minutes_total"]:
                mark_shared(lvl)      # stored values were averaged over shared minutes; cannot separate offline
            print(route, lvl["concurrency"], {k: lvl.get(k) for k in ("p50_ms", "server_p50_ms", "p95_ms", "server_p95_ms",
                                                                    "rps", "model_cpu_max_pct", "server_minutes_used")})
    bench["server_side_note"] = (
        "server_* = ALB TargetResponseTime (inside AWS) over the minutes that belong to this window only "
        "(server_minutes_used of server_minutes_total); null when every minute is shared with another window. "
        "p50_ms/p95_ms = measured at the client over the internet.")
    path.write_text(json.dumps(bench, indent=2))
    print("wrote", rel(path))


if __name__ == "__main__":
    main()
