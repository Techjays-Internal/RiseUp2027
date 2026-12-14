"""Rule-based triage baseline ("v0-rules"): no LLM, deterministic, offline.

Same read-only tools, same output shape as the LLM agent, so eval.py can score
both identically. It is the control: an LLM agent is only worth adopting if it
beats what a page of if-statements already does.

HONEST CAVEAT (also in WRITEUP/HANDOVER): the same person wrote these rules and
the incident generator. The rules use generic keywords/thresholds rather than
per-scenario tuning, but their accuracy is still an optimistic upper bound for
a rules engine facing real BOS logs.
"""
import json
import re
import time

from .store import call_tool

FIX_TEXT = {
    "confirm": "re-run the check that produced the cited evidence and confirm it still holds",
    "rule_out": "the cited signal is absent or started after the symptom",
}


class _Ctx:
    def __init__(self, store, trace, t0):
        self.s, self.trace, self.t0 = store, trace, t0
        self.ids = set()

    def tool(self, _tool, **args):
        name = _tool
        try:
            out = call_tool(self.s, name, args)
            err = None
        except Exception as e:
            out, err = {"error": str(e)}, str(e)
        blob = json.dumps(out)
        self.ids |= set(re.findall(r'"evidence_id": "([^"]+)"', blob))
        self.trace.append({"step": len(self.trace), "type": "tool", "tool": name, "args": args, "error": err,
                           "result": blob[:600], "t": round(time.time() - self.t0, 2)})
        return out

    def logs(self, svc, q, level=""):
        r = self.tool("search_logs", service=svc, query=q, level=level, limit=40)
        return [x["evidence_id"] for x in r.get("lines", [])]

    def metric(self, name, **lab):
        r = self.tool("get_metric", name=name, **lab)
        return r.get("series", []) if "series" in r else []


def triage_rules(store, taxonomy, specs, guardrails, flags=None, trace_sink=None):
    t0 = time.time()
    trace = []
    c = _Ctx(store, trace, t0)
    alert = c.tool("get_alert")
    deploys = c.tool("recent_deploys", hours=24)["deploys"]
    svc_lines = c.tool("list_services")["services"]
    asvc = alert["service"]
    near = [d for d in deploys if d["minutes_before_alert"] <= 90]

    def m1(name, **lab):
        s = c.metric(name, **lab)
        return s[0] if s else None

    sc = {k: [0.0, []] for k in taxonomy["root_causes"]}

    def add(k, w, ev):
        sc[k][0] += w
        sc[k][1] += [e for e in ev if e]

    # --- mail oauth
    e = c.logs("mail-poller", r"invalid_grant|oauth|token|401")
    if e: add("mail_oauth_expired", 0.5, e[-3:])
    mm = m1("mail_poller_last_success_age_seconds")
    if mm and mm["last"] > 1800: add("mail_oauth_expired", 0.3, [mm["evidence_id"]])
    if alert["name"] == "mail_not_read": add("mail_oauth_expired", 0.2, ["alert"])
    # --- migration lock
    e = c.logs("postgres", r"waiting for .*lock") + c.logs("brain", r"lock_timeout|blocked")
    if e: add("migration_lock_stuck_consumer", 0.4, e[-3:])
    mm = m1("postgres_active_locks")
    if mm and mm["mean_last_10pct"] >= 2: add("migration_lock_stuck_consumer", 0.3, [mm["evidence_id"]])
    mig = [d for d in near if d["service"] == "brain" and "migration" in d["summary"].lower()]
    if mig: add("migration_lock_stuck_consumer", 0.2, [mig[0]["evidence_id"]])
    if alert["name"] == "brain_events_stuck": add("migration_lock_stuck_consumer", 0.1, ["alert"])
    # --- upstream quota
    e = c.logs("brain", r"429|RESOURCE_EXHAUSTED|quota")
    if len(e) >= 4: add("upstream_quota_exhausted", 0.5, e[-3:])
    mm = m1("gemini_429_per_min")
    if mm and mm["mean_last_10pct"] > 5: add("upstream_quota_exhausted", 0.4, [mm["evidence_id"]])
    e2 = c.logs("brain", r"upstream=gemini|backoff")
    if len(e2) >= 4: add("upstream_quota_exhausted", 0.2, e2[-2:])
    # --- log flood
    mm = m1("log_lines_per_min", service="brain")
    if mm and mm["last"] > 20 * max(1, mm["first"]): add("debug_log_flood", 0.5, [mm["evidence_id"]])
    mm = m1("disk_used_percent")
    if mm and mm["last"] > mm["first"] + 15: add("debug_log_flood", 0.3, [mm["evidence_id"]])
    if alert["name"] == "disk_filling": add("debug_log_flood", 0.2, ["alert"])
    # --- cert
    mm = m1("tls_cert_expiry_days")
    if mm and mm["last"] < 14: add("cert_renewal_failed", 0.4, [mm["evidence_id"]])
    e = c.logs("host", r"certbot|renew")
    if e: add("cert_renewal_failed", 0.4, e[-3:])
    if alert["name"] == "cert_expiring": add("cert_renewal_failed", 0.2, ["alert"])
    # --- bad deploy
    mm = m1("container_restarts_total", service=asvc)
    rest = bool(mm and mm["last"] >= 3)
    if rest: add("bad_deploy_missing_config", 0.3, [mm["evidence_id"]])
    dd = [d for d in near if d["service"] == asvc and d["minutes_before_alert"] <= 60]
    if dd: add("bad_deploy_missing_config", 0.3, [dd[0]["evidence_id"]])
    e = c.logs(asvc, r"startup failed|KeyError|required setting|configuration error") if asvc in svc_lines else []
    if e: add("bad_deploy_missing_config", 0.4, e[-3:])
    # --- oom
    mm = m1("container_restarts_total", service="finetuned-server")
    if mm and mm["last"] >= 3: add("model_server_oom", 0.4, [mm["evidence_id"]])
    e = c.logs("finetuned-server", r"OOM|137|Killed")
    if e: add("model_server_oom", 0.4, e[-3:])
    mm = m1("container_memory_bytes", service="finetuned-server")
    if mm and mm["max"] > 1.9e9: add("model_server_oom", 0.2, [mm["evidence_id"]])
    # --- retry storm
    worst = None
    for caller in ("svc-brain-worker", "svc-salesops", "svc-mission-control"):
        mm = m1("gateway_requests_per_min", caller=caller)
        if mm and mm["last"] > 10 * max(1, mm["first"]) and (worst is None or mm["last"] > worst[1]["last"]):
            worst = (caller, mm)
    if worst: add("client_retry_storm", 0.6, [worst[1]["evidence_id"]])
    e = c.logs("model-gateway", r"429|rate limit")
    if e: add("client_retry_storm", 0.2, e[-2:])
    # --- cold start
    zero_idle = False
    mm = m1("gateway_requests_per_min", caller="svc-brain-worker")
    if mm and mm["min"] == 0: zero_idle = True; add("model_cold_start", 0.4, [mm["evidence_id"]])
    e = c.logs("ollama", r"loading model|runner started")
    if e and zero_idle: add("model_cold_start", 0.4, e[-2:])
    elif e: add("model_cold_start", 0.15, e[-1:])
    # --- snapshot io
    mm = m1("host_disk_io_util_percent")
    if mm and mm["mean_last_10pct"] > 80: add("nightly_snapshot_io", 0.6, [mm["evidence_id"]])
    e = c.logs("host", r"snapshot|iowait")
    if e: add("nightly_snapshot_io", 0.3, e[-2:])
    # --- insufficient evidence: alert service has no logs near the alert
    last = c.tool("search_logs", service=asvc, query="", limit=1) if asvc in svc_lines else {"lines": []}
    stale = True
    if last.get("lines"):
        from .store import _parse
        ts = _parse(last["lines"][0]["line"][:20])
        stale = (store.fired_at - ts).total_seconds() > 40 * 60
    if stale: add("insufficient_evidence", 0.7, [])

    ranked = sorted(((min(v[0], 0.95), k, v[1]) for k, v in sc.items() if v[0] > 0), reverse=True)
    if not ranked or ranked[0][0] < 0.4:
        ranked = [(0.3, "insufficient_evidence", [])] + ranked
    hyps = []
    for score, k, ev in ranked[:3]:
        ev = [x for x in dict.fromkeys(ev) if x in c.ids]
        hyps.append({"root_cause": k, "confidence": round(score, 2),
                     "summary": taxonomy["root_causes"][k]["description"], "evidence": ev, "evidence_invalid": [],
                     "confirm_with": FIX_TEXT["confirm"], "rule_out_if": FIX_TEXT["rule_out"]})
    top = hyps[0]["root_cause"]
    fix = None
    rb = taxonomy["root_causes"][top]["fix_runbook"]
    if rb:
        P = {"refresh_oauth_token": {"service": "mail-poller"},
             "failover_route": {"route": "brain-llm", "target": "bos-base-qwen"},
             "warm_model": {"model": "bos-base-qwen"}, "reschedule_snapshot": {"new_hour_utc": 22},
             "rotate_logs": {"service": "brain"}}.get(rb)
        if rb == "restart_service":
            P = {"service": "finetuned-server" if top == "model_server_oom" else "brain-worker"}
        elif rb == "renew_certificate":
            P = {"host": "mission-control.bos.example"}
        elif rb == "throttle_caller":
            P = {"caller": worst[0] if worst else "svc-brain-worker", "rpm": 20}
        elif rb == "rollback_deploy" and dd:
            P = {"service": dd[0]["service"], "to_version": dd[0]["from_version"]}
        if P:
            fix = {"runbook": rb, "params": P, "rationale": f"top hypothesis {top}"}
    result = {"incident": store.id, "status": "ok", "problems": [], "proposed_fix_rejected": None,
              "answer": {"hypotheses": hyps, "proposed_fix": fix, "proposed_fix_rejected": None},
              "tool_calls": len([t for t in trace if t["type"] == "tool"]), "llm_calls": 0, "repairs": 0,
              "tokens": {"in": 0, "out": 0}, "llm_latency_s": 0.0, "wall_s": round(time.time() - t0, 2), "trace_len": len(trace)}
    trace.append({"step": len(trace), "type": "final", "status": "ok", "answer": result["answer"]})
    return result, trace
