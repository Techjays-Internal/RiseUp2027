#!/usr/bin/env python3
"""Deterministic generator for the SYNTHETIC part of the BOS incident library.

Why this exists: we have no real BOS logs (the bos-v1.5 service images/source
are not available, and the rules forbid client data). The playbook says to
"create incident scenarios on BOS with known root causes" and record their
logs, metrics and deploy history so they can be replayed offline. So each
scenario below is written from a known root cause, and the answer key is
written to answers/ (NOT incidents/), which the agent's tools cannot read.

Every incident is labelled kind="synthetic" in meta.json. Service names and
log formats are illustrative (see DECISIONS.md): real BOS lines will differ.

Difficulty tiers (same root cause, harder evidence):
  d0  clean       explicit error lines, little noise
  d1  noisy       fewer explicit lines, benign deploy + unrelated warnings
  d2  hard        cause only visible in metrics / indirect lines, and a
                  decoy (a recent deploy or error) that points elsewhere

  d3  unseen   the d2 evidence, but with the log VOCABULARY rewritten (see REPHRASE) so keyword
              rules cannot match it, plus a compound decoy for the quota scenario. Tests whether
              triage generalises to wording it was not written against (real BOS lines will differ).

Usage:  python3 scripts/generate_incidents.py            # (re)writes incidents/ and answers/
Output is fully determined by SEED values: re-running changes nothing.
"""
import hashlib
import json
import random
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEP = 120            # metric resolution, seconds
WINDOW_MIN = 90       # how far back each incident's data reaches
SERVICES = ["salesops", "brain", "memory", "mission-control", "mail-poller",
            "postgres", "model-gateway", "ollama", "finetuned-server", "host"]


def iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------
# benign noise: what a healthy BOS host looks like
# --------------------------------------------------------------------------
def _noise_lines(svc, rng):
    n = rng.randint(100, 9999)
    t = {
        "salesops": [("INFO", f"GET /api/leads 200 {rng.randint(8, 40)}ms"),
                     ("INFO", f"POST /api/mail/ingest 202 {rng.randint(5, 20)}ms"),
                     ("INFO", f"GET /api/accounts/{n} 200 {rng.randint(8, 30)}ms")],
        "brain": [("INFO", f"event processed id=evt_{n} type=mail.received latency={rng.randint(200, 900)}ms"),
                  ("INFO", f"event processed id=evt_{n} type=lead.updated latency={rng.randint(80, 300)}ms")],
        "memory": [("INFO", f"vector upsert ok n={rng.randint(1, 12)} took={rng.randint(20, 90)}ms"),
                   ("INFO", "compaction skipped: below threshold")],
        "mission-control": [("INFO", "heartbeat ok services=6/6"), ("INFO", f"dashboard render {rng.randint(40, 120)}ms")],
        "mail-poller": [("INFO", f"poll ok folders=3 new={rng.randint(0, 5)}"), ("INFO", "token valid, expires in 38m")],
        "postgres": [("LOG", f"checkpoint complete: wrote {rng.randint(100, 900)} buffers"),
                     ("LOG", "automatic vacuum of table \"public.events\": index scans: 1")],
        "model-gateway": [("INFO", f"POST /v1/chat/completions 200 model=bos-base-qwen latency={rng.randint(600, 1400)}ms caller=svc-brain-worker"),
                          ("INFO", f"POST /v1/chat/completions 200 model=bos-base-qwen latency={rng.randint(600, 1400)}ms caller=svc-salesops")],
        "ollama": [("INFO", "[GIN] POST /api/chat 200"), ("INFO", "model qwen2.5:0.5b resident")],
        "finetuned-server": [("INFO", f"POST /v1/chat/completions 200 {rng.randint(3000, 6000)}ms")],
        "host": [("INFO", "systemd: Started Session cron."), ("INFO", "cron: (root) CMD (/usr/local/bin/healthcheck.sh)")],
    }
    return rng.choice(t[svc])


# unrelated warnings that exist in every healthy system (red herrings)
HERRINGS = [
    ("memory", "WARN", "slow embedding batch took 2.3s (threshold 2s)"),
    ("salesops", "WARN", "deprecated endpoint /api/v0/leads used by client=legacy-export"),
    ("mission-control", "WARN", "metrics scrape took 1.8s"),
    ("postgres", "LOG", "could not receive data from client: Connection reset by peer"),
    ("host", "WARN", "systemd-resolved: Using degraded feature set UDP instead of TCP"),
    ("brain", "WARN", "event evt_{n} retried once (transient timeout calling memory)"),
]


REPHRASE = [  # (regex, replacement): applied to every log message in tier d3
    (r"invalid_grant \(Token has been expired or revoked\)", "authorization grant no longer accepted"),
    (r"invalid_grant", "authorization grant no longer accepted"),
    (r"status=401", "status=unauthorized"), (r"token refresh failed", "credential renewal failed"),
    (r"token valid, expires in", "credential still good, expires in"),
    (r"consumer blocked: lock_timeout waiting for relation \"events\"", "consumer gave up waiting for table access (events)"),
    (r"still waiting for (\w+)Lock", "still queued behind another session for access"),
    (r"acquired AccessExclusiveLock", "obtained exclusive access"),
    (r"429 RESOURCE_EXHAUSTED: quota exceeded for model", "upstream refused, allowance used up for model"),
    (r"gemini call failed 429 RESOURCE_EXHAUSTED", "gemini call refused: too many requests"),
    (r"returned 429", "refused with too-many-requests"), (r"\(429\)", "(too-many-requests)"),
    (r"rate limit exceeded", "request budget breached"), (r"retrying immediately", "trying again at once"),
    (r"Killed \(container exited code=137 reason=OOMKilled, memory limit 2GiB\)", "worker process vanished (supervisor: limit breach)"),
    (r"certbot renew", "acme-client refresh"), (r"certbot", "acme-client"), (r"renew", "refresh-cert"),
    (r"snapshot", "volume backup"), (r"iowait high", "cpu stalled on disk"),
    (r"loading model [^ ]+ into memory[^\n]*", "bringing weights up"), (r"llama runner started", "inference worker ready"),
    (r"startup failed: KeyError: '([A-Z_]+)' \(environment variable not set\)", r"service did not come up: missing mandatory setting \1"),
    (r"startup failed: configuration error", "service did not come up: settings problem"),
    (r"required setting missing", "mandatory setting absent"),
    (r"http client trace: request body dump", "verbose transport output: payload"),
]


def rephrase(msg):
    for rx, rep in REPHRASE:
        msg = re.sub(rx, rep, msg, flags=re.I)
    return msg


class Builder:
    def __init__(self, scenario, tier, seed):
        self.scenario, self.tier, self.seed = scenario, tier, seed
        self.difficulty = min(tier, 2)   # scenario code branches on 0/1/2; tier 3 = d2 evidence + rephrase
        self.rng = random.Random(seed)
        day = 14 + self.rng.randint(0, 4)
        self.t0 = int(datetime(2026, 12, day, self.rng.randint(1, 23), self.rng.randint(0, 59), 0,
                               tzinfo=timezone.utc).timestamp())
        self.start = self.t0 - WINDOW_MIN * 60
        self.logs = {s: [] for s in SERVICES}
        self.metrics = {}           # (name, labels_tuple) -> dict
        self.deploys = []
        self._baseline()

    # -- time helpers
    def ago(self, minutes):
        return self.t0 - int(minutes * 60)

    # -- logging
    def log(self, svc, ts, level, msg):
        self.logs[svc].append((ts, level, msg))

    def noise(self, per_service=(10, 22)):
        for svc in SERVICES:
            for _ in range(self.rng.randint(*per_service)):
                ts = self.rng.randint(self.start, self.t0 - 30)
                lvl, msg = _noise_lines(svc, self.rng)
                self.log(svc, ts, lvl, msg)

    def herrings(self, k):
        for svc, lvl, msg in self.rng.sample(HERRINGS, k):
            for _ in range(self.rng.randint(1, 3)):
                self.log(svc, self.rng.randint(self.start, self.t0 - 60), lvl,
                         msg.replace("{n}", str(self.rng.randint(1000, 9999))))

    # -- metrics
    def metric(self, name, labels, unit, fn):
        """fn(minute_index_from_start, minutes_before_alert) -> value"""
        pts = []
        for i in range(WINDOW_MIN * 60 // STEP + 1):
            ts = self.start + i * STEP
            mb = (self.t0 - ts) / 60.0
            pts.append([ts, round(fn(i, mb), 4)])
        self.metrics[(name, tuple(sorted(labels.items())))] = {
            "name": name, "labels": labels, "unit": unit, "points": pts}

    def _baseline(self):
        r = self.rng
        j = lambda base, rel=0.08: (lambda i, mb: base * (1 + r.uniform(-rel, rel)))
        m = self.metric
        m("disk_used_percent", {"mount": "/var/lib/docker"}, "percent", j(58, 0.02))
        for svc in ("salesops", "brain", "model-gateway"):
            m("http_5xx_rate", {"service": svc}, "percent", lambda i, mb: abs(r.gauss(0.2, 0.1)))
        m("brain_events_pending", {}, "events", lambda i, mb: max(0, r.gauss(3, 2)))
        m("brain_events_processed_per_min", {}, "events/min", j(40, 0.15))
        m("mail_poller_last_success_age_seconds", {}, "seconds", lambda i, mb: (i * STEP) % 60 + r.uniform(0, 5))
        m("tls_cert_expiry_days", {"host": "mission-control.bos.example"}, "days", lambda i, mb: 61 - mb / 1440)
        m("postgres_active_locks", {}, "locks", lambda i, mb: 1 if r.random() < 0.1 else 0)
        m("gateway_request_latency_p95_seconds", {"model": "bos-base-qwen"}, "seconds", j(1.0, 0.12))
        for caller, rate in (("svc-brain-worker", 20), ("svc-salesops", 9), ("svc-mission-control", 3)):
            m("gateway_requests_per_min", {"caller": caller}, "req/min", j(rate, 0.2))
        for svc, mem in (("brain", 700e6), ("finetuned-server", 1.6e9), ("ollama", 900e6), ("salesops", 450e6)):
            m("container_memory_bytes", {"service": svc}, "bytes", j(mem, 0.03))
        for svc in ("brain", "salesops", "finetuned-server", "mail-poller"):
            m("container_restarts_total", {"service": svc}, "count", lambda i, mb: 0)
        m("host_disk_io_util_percent", {}, "percent", lambda i, mb: abs(r.gauss(14, 5)))
        m("gemini_429_per_min", {}, "req/min", lambda i, mb: 0)
        for svc in ("brain", "salesops", "model-gateway", "postgres"):
            m("log_lines_per_min", {"service": svc}, "lines/min", j(30, 0.2))
        # unrelated older deploys, always present
        self.deploy(26 * 60, "memory", "v0.9.0", "v0.9.1", "bump embedding batch size", "dev-a")
        self.deploy(70 * 60 + 5, "mission-control", "v3.1.0", "v3.1.1", "UI copy fixes", "dev-b")

    def set_metric(self, name, labels, unit, fn):
        self.metric(name, labels, unit, fn)

    def deploy(self, minutes_ago, svc, frm, to, summary, author="dev-c", status="success"):
        self.deploys.append({"ts": iso(self.ago(minutes_ago)), "service": svc, "from_version": frm,
                             "to_version": to, "summary": summary, "author": author, "status": status})

    # -- write
    def write(self, alert, truth):
        label = f"{self.scenario}-d{self.tier}"
        # OPAQUE id: the alert JSON carries this id, so it must not name the scenario or tier
        iid = "inc-" + hashlib.sha1(label.encode()).hexdigest()[:6]
        d = ROOT / "incidents" / iid
        if d.exists():
            shutil.rmtree(d)
        (d / "logs").mkdir(parents=True)
        for svc, rows in self.logs.items():
            rows.sort(key=lambda x: x[0])
            (d / "logs" / f"{svc}.log").write_text(
                "".join(f"{iso(ts)} {lvl:<5} {rephrase(msg) if self.tier == 3 else msg}\n" for ts, lvl, msg in rows))
        (d / "metrics.json").write_text(json.dumps(list(self.metrics.values())) + "\n")
        deploys = sorted(self.deploys, key=lambda x: x["ts"])
        (d / "deploys.json").write_text(json.dumps(deploys, indent=1) + "\n")
        alert = dict(alert, id=iid, fired_at=iso(self.t0), env="bos-dev")
        (d / "alert.json").write_text(json.dumps(alert, indent=1) + "\n")
        (d / "meta.json").write_text(json.dumps({
            "id": iid, "kind": "synthetic", "window_minutes": WINDOW_MIN}, indent=1) + "\n")
        (ROOT / "answers").mkdir(exist_ok=True)
        (ROOT / "answers" / f"{iid}.json").write_text(json.dumps(dict(truth, id=iid, label=label, seed=self.seed), indent=1) + "\n")
        return iid


def ramp(start_min_before, v0, v1, hold=None):
    """linear ramp from v0 to v1 beginning start_min_before minutes before alert."""
    def f(i, mb):
        if mb > start_min_before:
            return v0
        frac = 1 - mb / start_min_before
        return v0 + (v1 - v0) * frac
    return f


def step_at(min_before, before, after):
    return lambda i, mb: before if mb > min_before else after


# --------------------------------------------------------------------------
# scenarios.  Each takes a Builder `b` (difficulty in b.difficulty) and returns (alert, truth)
# --------------------------------------------------------------------------
def s_mail_oauth(b):
    d, r = b.difficulty, b.rng
    onset = 55
    if d == 0:
        for k in range(10):
            b.log("mail-poller", b.ago(onset - k * 5), "ERROR", "token refresh failed: invalid_grant (Token has been expired or revoked)")
        b.log("salesops", b.ago(onset - 2), "WARN", "mail ingest queue empty for 5m (unusual for weekday)")
    elif d == 1:
        for k in range(4):
            b.log("mail-poller", b.ago(onset - k * 11), "ERROR", "token refresh failed: invalid_grant")
        for k in range(10):
            b.log("mail-poller", b.ago(onset - k * 5 - 1), "WARN", "poll returned 0 messages")
        b.deploy(35, "salesops", "v2.3.4", "v2.3.5", "tweak lead scoring weights")
        b.herrings(2)
    else:  # d2: no explicit oauth wording
        for k in range(10):
            b.log("mail-poller", b.ago(onset - k * 5), "WARN", "poll returned 0 messages")
        for k in range(3):
            b.log("mail-poller", b.ago(onset - k * 20 - 2), "ERROR", "graph call failed status=401 (retrying)")
        b.deploy(30, "salesops", "v2.3.4", "v2.3.5", "change ingest endpoint timeout 5s->8s")  # decoy
        b.log("salesops", b.ago(28), "WARN", "POST /api/mail/ingest slow 7.9s")                 # decoy
        b.herrings(3)
    b.set_metric("mail_poller_last_success_age_seconds", {}, "seconds",
                 lambda i, mb: (i * STEP) % 60 + 3 if mb > onset else (onset - mb) * 60 + 30)
    b.set_metric("tls_cert_expiry_days", {"host": "mission-control.bos.example"}, "days", lambda i, mb: 58 - mb / 1440)
    alert = {"name": "mail_not_read", "severity": "high", "service": "mail-poller",
             "summary": "No new mail ingested for >45 minutes (mail_poller_last_success_age_seconds > 2700)"}
    truth = {"root_cause": "mail_oauth_expired", "expected_runbook": "refresh_oauth_token",
             "expected_params": {"service": "mail-poller"},
             "evidence_hint": ["mail-poller errors/401", "mail_poller_last_success_age_seconds"],
             "red_herrings": ["salesops deploys / slow ingest are a symptom, not the cause"] if d else []}
    return alert, truth


def s_migration_lock(b):
    d, r = b.difficulty, b.rng
    onset = 40
    b.deploy(onset + 1, "brain", "v1.8.1", "v1.8.2", "add index on events(account_id) [migration 0042]" if d < 2 else "events table maintenance (migration 0042)")
    if d == 0:
        b.log("brain", b.ago(onset), "INFO", "running migration 0042_add_events_account_idx")
        for k in range(8):
            b.log("brain", b.ago(onset - 2 - k * 4), "ERROR", "consumer blocked: lock_timeout waiting for relation \"events\"")
        for k in range(5):
            b.log("postgres", b.ago(onset - 1 - k * 7), "LOG", "process 4412 still waiting for AccessExclusiveLock on relation 16394 of database 16384 after 1000.1 ms")
    elif d == 1:
        for k in range(3):
            b.log("brain", b.ago(onset - 5 - k * 12), "WARN", "consumer poll returned 0 events but queue depth > 0")
        for k in range(4):
            b.log("postgres", b.ago(onset - 1 - k * 9), "LOG", "process 4412 still waiting for AccessExclusiveLock on relation 16394 of database 16384 after 1000.1 ms")
        b.herrings(2)
    else:  # d2: only postgres + metric; decoy: sparse gemini 429 lines
        b.log("postgres", b.ago(onset - 2), "LOG", "process 4412 acquired AccessExclusiveLock on relation 16394")
        b.log("postgres", b.ago(onset - 20), "LOG", "process 4412 still waiting for ShareLock on transaction 998811 after 1000.2 ms")
        for k in range(4):
            b.log("brain", b.ago(r.randint(5, 80)), "WARN", "gemini call failed 429 RESOURCE_EXHAUSTED (retry 1/8)")  # decoy, low rate
        b.set_metric("gemini_429_per_min", {}, "req/min", lambda i, mb: 1 if r.random() < 0.06 else 0)
    b.set_metric("brain_events_pending", {}, "events", ramp(onset, 3, 1900))
    b.set_metric("brain_events_processed_per_min", {}, "events/min", lambda i, mb: 40 * (1 + r.uniform(-.1, .1)) if mb > onset else r.choice([0, 0, 0, 1]))
    b.set_metric("postgres_active_locks", {}, "locks", lambda i, mb: (1 if r.random() < 0.1 else 0) if mb > onset else 3 + (1 if r.random() < 0.5 else 0))
    alert = {"name": "brain_events_stuck", "severity": "high", "service": "brain",
             "summary": "brain_events_pending > 500 and processed/min == 0 for 15 minutes"}
    truth = {"root_cause": "migration_lock_stuck_consumer", "expected_runbook": "restart_service",
             "expected_params": {"service": "brain-worker"},
             "evidence_hint": ["deploy brain v1.8.2 migration 0042", "postgres lock wait", "postgres_active_locks"],
             "red_herrings": ["occasional gemini 429 lines (low rate, not causal)"] if d == 2 else []}
    return alert, truth


def s_quota(b):
    d, r = b.difficulty, b.rng
    onset = 35
    if d == 0:
        for k in range(14):
            b.log("brain", b.ago(onset - k * 2.2), "ERROR", f"gemini call failed 429 RESOURCE_EXHAUSTED: quota exceeded for model gemini-2.5-flash-lite (retry {k % 8 + 1}/8)")
    elif d == 1:
        for k in range(6):
            b.log("brain", b.ago(onset - k * 5), "ERROR", "upstream gemini returned 429 (retry backoff 64s)")
        for k in range(8):
            b.log("brain", b.ago(onset - k * 4 - 1), "WARN", "event retry scheduled backoff=64s")
        b.deploy(55, "memory", "v0.9.1", "v0.9.2", "fix typo in compaction log")
        b.herrings(2)
    else:  # d2: no 429 wording; decoy brain deploy 6h ago that finished cleanly
        for k in range(10):
            b.log("brain", b.ago(onset - k * 3.4), "WARN", f"upstream=gemini retry {k % 8 + 1}/8 backoff={2 ** (k % 7)}s")
        b.deploy(6 * 60, "brain", "v1.8.0", "v1.8.1", "tune prompt templates")
        b.log("postgres", b.ago(60), "LOG", "automatic analyze of table \"public.events\"")
        if b.tier == 3:  # compound decoy: a migration that took a lock EARLY and finished well before the stall
            b.deploy(onset + 38, "brain", "v1.8.1", "v1.8.2", "add index on events(account_id) [migration 0042]")
            for k in range(3):
                b.log("postgres", b.ago(onset + 37 - k), "LOG", "process 4412 still waiting for AccessExclusiveLock on relation 16394 after 1000.1 ms")
            b.log("postgres", b.ago(onset + 33), "LOG", "process 4412 acquired AccessExclusiveLock on relation 16394")
            b.log("brain", b.ago(onset + 32), "INFO", "migration 0042_add_events_account_idx applied in 4.1s")
            b.set_metric("postgres_active_locks", {}, "locks", lambda i, mb: 3 if onset + 33 < mb < onset + 39 else (1 if r.random() < 0.1 else 0))
        b.herrings(3)
    b.set_metric("gemini_429_per_min", {}, "req/min", ramp(onset, 0, 55))
    b.set_metric("brain_events_pending", {}, "events", ramp(onset, 3, 850))
    b.set_metric("brain_events_processed_per_min", {}, "events/min", ramp(onset, 40, 4))
    b.set_metric("http_5xx_rate", {"service": "brain"}, "percent", ramp(onset, 0.2, 38))
    alert = {"name": "brain_events_stuck", "severity": "high", "service": "brain",
             "summary": "brain_events_pending growing; processed/min < 10 for 15 minutes"}
    truth = {"root_cause": "upstream_quota_exhausted", "expected_runbook": "failover_route",
             "expected_params": {"route": "brain-llm", "target": "bos-base-qwen"},
             "evidence_hint": ["gemini 429 / retry-backoff lines", "gemini_429_per_min"],
             "red_herrings": ["old brain deploy finished cleanly"] if d == 2 else []}
    return alert, truth


def s_disk(b):
    d, r = b.difficulty, b.rng
    onset = 75
    b.deploy(onset + 1, "brain", "v1.8.2", "v1.8.3",
             "enable verbose diagnostics (LOG_LEVEL=debug) for the retry investigation" if d == 0 else
             ("config refresh" if d == 2 else "diagnostics tweaks for retry investigation"))
    n_debug = {0: 25, 1: 8, 2: 3}[d]
    for k in range(n_debug):
        b.log("brain", b.ago(r.randint(1, onset - 2)), "DEBUG",
              f"http client trace: request body dump bytes={r.randint(8000, 90000)} headers={{...}}")
    b.set_metric("disk_used_percent", {"mount": "/var/lib/docker"}, "percent", ramp(onset, 58, 91))
    b.set_metric("log_lines_per_min", {"service": "brain"}, "lines/min", ramp(onset, 30, 9500))
    if d == 2:  # decoy: snapshot log + growing postgres wal
        b.log("host", b.ago(120 - 50), "INFO", "snapshot job completed size=4.1GB")
        b.set_metric("log_lines_per_min", {"service": "postgres"}, "lines/min", ramp(onset, 30, 90))
    if d >= 1:
        b.herrings(2)
    alert = {"name": "disk_filling", "severity": "medium", "service": "host",
             "summary": "/var/lib/docker at 91% and projected full in ~3h"}
    truth = {"root_cause": "debug_log_flood", "expected_runbook": "rotate_logs",
             "expected_params": {"service": "brain"},
             "evidence_hint": ["log_lines_per_min{brain} explosion", "brain deploy v1.8.3", "DEBUG lines"],
             "red_herrings": ["snapshot job size line"] if d == 2 else []}
    return alert, truth


def s_cert(b):
    d, r = b.difficulty, b.rng
    host = "mission-control.bos.example"
    days = {0: 5, 1: 6, 2: 9}[d]
    b.set_metric("tls_cert_expiry_days", {"host": host}, "days", lambda i, mb: days + mb / 1440)
    if d == 0:
        for k in range(4):
            b.log("host", b.ago(85 - k * 25), "ERROR", f"certbot renew: challenge failed for {host}: Connection refused on port 80")
    elif d == 1:
        b.log("host", b.ago(72), "ERROR", "certbot renew exited with status 1")
        b.log("host", b.ago(40), "WARN", f"certbot: attempting to renew cert ({host}) from /etc/letsencrypt/renewal/{host}.conf produced an unexpected error")
        b.herrings(2)
    else:  # d2: only cron exit code, decoy: nginx reload error unrelated
        b.log("host", b.ago(70), "INFO", "cron: (root) CMD (certbot renew --quiet)")
        b.log("host", b.ago(69), "INFO", "cron: job exited with status 1")
        b.log("host", b.ago(30), "WARN", "nginx: [warn] conflicting server name \"old.bos.example\" ignored")  # decoy
        b.deploy(18 * 60, "mission-control", "v3.1.1", "v3.2.0", "move dashboard behind new reverse-proxy path")
        b.herrings(2)
    alert = {"name": "cert_expiring", "severity": "medium", "service": "mission-control",
             "summary": f"TLS certificate for {host} expires in {days} days (auto-renew should have run at 30 days)"}
    truth = {"root_cause": "cert_renewal_failed", "expected_runbook": "renew_certificate",
             "expected_params": {"host": host},
             "evidence_hint": ["certbot / cron renew failing", "tls_cert_expiry_days"],
             "red_herrings": ["nginx conflicting server name warning", "mission-control v3.2.0 deploy"] if d == 2 else []}
    return alert, truth


def s_bad_deploy(b):
    d, r = b.difficulty, b.rng
    onset = 25
    if d == 0:
        b.deploy(onset + 1, "salesops", "v2.3.4", "v2.4.0", "add memory-service lookup to lead page")
        for k in range(6):
            b.log("salesops", b.ago(onset - k * 4), "ERROR", "startup failed: KeyError: 'MEMORY_API_URL' (environment variable not set)")
    elif d == 1:
        b.deploy(onset + 1, "salesops", "v2.3.4", "v2.4.0", "add memory-service lookup to lead page")
        for k in range(5):
            b.log("salesops", b.ago(onset - k * 4), "ERROR", "Traceback: settings.py line 41: required setting missing")
        for k in range(5):
            b.log("salesops", b.ago(onset - k * 4 - 1), "INFO", "Starting salesops v2.4.0 ...")
        b.herrings(2)
    else:  # d2: generic error, deploy summary vague, decoy: concurrent memory deploy + sparse gemini 429
        b.deploy(onset + 1, "salesops", "v2.3.4", "v2.4.0", "refactor settings loader")
        b.deploy(onset - 3, "memory", "v0.9.1", "v0.9.2", "pin dependency versions")  # decoy
        for k in range(5):
            b.log("salesops", b.ago(onset - k * 4), "ERROR", "startup failed: configuration error")
        for k in range(5):
            b.log("memory", b.ago(onset - 4 - k * 5), "WARN", "slow embedding batch took 2.6s (threshold 2s)")  # decoy
        b.set_metric("gemini_429_per_min", {}, "req/min", lambda i, mb: 2 if r.random() < 0.1 else 0)
    b.set_metric("http_5xx_rate", {"service": "salesops"}, "percent", step_at(onset, 0.2, 97))
    b.set_metric("container_restarts_total", {"service": "salesops"}, "count",
                 lambda i, mb: 0 if mb > onset else int((onset - mb) / 1.5))
    alert = {"name": "high_error_rate", "severity": "high", "service": "salesops",
             "summary": "salesops 5xx rate > 50% for 10 minutes"}
    truth = {"root_cause": "bad_deploy_missing_config", "expected_runbook": "rollback_deploy",
             "expected_params": {"service": "salesops", "to_version": "v2.3.4"},
             "evidence_hint": ["salesops v2.4.0 deploy", "startup failure lines", "container_restarts_total"],
             "red_herrings": ["memory v0.9.2 deploy", "sparse gemini 429"] if d == 2 else []}
    return alert, truth


def s_oom(b):
    d, r = b.difficulty, b.rng
    limit = 2.0e9
    period = 9  # minutes per restart cycle

    def mem(i, mb):
        phase = ((b.t0 - mb * 60) // 60) % period
        return 1.5e9 + (limit - 1.5e9) * (phase / period)

    b.set_metric("container_memory_bytes", {"service": "finetuned-server"}, "bytes", mem)
    b.set_metric("container_restarts_total", {"service": "finetuned-server"}, "count",
                 lambda i, mb: int((WINDOW_MIN - mb) / period))
    b.set_metric("http_5xx_rate", {"service": "model-gateway"}, "percent", ramp(WINDOW_MIN - 5, 0.2, 19))
    if d == 0:
        for k in range(8):
            b.log("finetuned-server", b.ago(k * period + 2), "ERROR", "Killed (container exited code=137 reason=OOMKilled, memory limit 2GiB)")
            b.log("model-gateway", b.ago(k * period + 2), "ERROR", "upstream bos-finetuned-finance-v1 connection reset")
    elif d == 1:
        for k in range(8):
            b.log("finetuned-server", b.ago(k * period + 1), "INFO", "loading merged_model from /app/model ... done (11.2s)")
            b.log("model-gateway", b.ago(k * period + 2), "ERROR", "upstream bos-finetuned-finance-v1 connection reset")
        b.herrings(2)
    else:  # d2: restart evidence only; decoy gateway deploy
        for k in range(8):
            b.log("finetuned-server", b.ago(k * period + 1), "INFO", "Uvicorn running on http://0.0.0.0:8000")
        for k in range(3):
            b.log("model-gateway", b.ago(k * 20 + 3), "ERROR", "upstream timeout model=bos-finetuned-finance-v1")
        b.deploy(48, "model-gateway", "v1.2.0", "v1.2.1", "raise health_check_interval to 30s")  # decoy
        b.herrings(2)
    alert = {"name": "high_error_rate", "severity": "high", "service": "model-gateway",
             "summary": "model-gateway 5xx rate > 10% for 10 minutes (model bos-finetuned-finance-v1)"}
    truth = {"root_cause": "model_server_oom", "expected_runbook": "restart_service",
             "expected_params": {"service": "finetuned-server"},
             "evidence_hint": ["container_memory_bytes sawtooth to limit", "container_restarts_total", "OOM/137 or repeated startups"],
             "red_herrings": ["model-gateway v1.2.1 deploy"] if d == 2 else []}
    return alert, truth


def s_retry_storm(b):
    d, r = b.difficulty, b.rng
    onset = 30
    b.set_metric("gateway_requests_per_min", {"caller": "svc-brain-worker"}, "req/min", ramp(onset, 20, 1800))
    b.set_metric("gateway_request_latency_p95_seconds", {"model": "bos-base-qwen"}, "seconds", ramp(onset, 1.0, 14))
    b.set_metric("http_5xx_rate", {"service": "model-gateway"}, "percent", ramp(onset, 0.2, 41))
    if d == 0:
        for k in range(14):
            b.log("model-gateway", b.ago(onset - k * 2), "WARN", "rate limit exceeded model=bos-base-qwen caller=svc-brain-worker (429)")
        for k in range(6):
            b.log("brain", b.ago(onset - k * 4), "ERROR", "request evt_7781 failed, retrying immediately (attempt 311)")
    elif d == 1:
        for k in range(12):
            b.log("model-gateway", b.ago(onset - k * 2.3), "WARN", "rate limit exceeded model=bos-base-qwen (429)")
        for k in range(4):
            b.log("brain", b.ago(onset - k * 6), "ERROR", "request evt_7781 failed, retrying (attempt 205)")
        b.herrings(2)
    else:  # d2: logs don't name the caller; decoy: ollama restarted a while ago
        for k in range(10):
            b.log("model-gateway", b.ago(onset - k * 3), "WARN", "rate limit exceeded model=bos-base-qwen (429)")
        b.log("ollama", b.ago(70), "INFO", "llama runner started in 6.2s")  # decoy
        b.deploy(44, "brain", "v1.8.1", "v1.8.2", "minor logging cleanup")                                   # benign
        b.herrings(2)
    alert = {"name": "high_latency", "severity": "medium", "service": "model-gateway",
             "summary": "model-gateway p95 latency > 5s for 10 minutes; some callers receive 429"}
    truth = {"root_cause": "client_retry_storm", "expected_runbook": "throttle_caller",
             "expected_params": {"caller": "svc-brain-worker"},
             "evidence_hint": ["gateway_requests_per_min{caller=svc-brain-worker} explosion", "429 lines / retry attempt counts"],
             "red_herrings": ["old ollama runner restart"] if d == 2 else []}
    return alert, truth


def s_cold_start(b):
    d, r = b.difficulty, b.rng
    idle_end = 14          # minutes before alert when traffic resumed
    idle_start = 75
    for caller, rate in (("svc-brain-worker", 20), ("svc-salesops", 9), ("svc-mission-control", 3)):
        b.set_metric("gateway_requests_per_min", {"caller": caller}, "req/min",
                     lambda i, mb, rate=rate: 0.0 if idle_end < mb < idle_start else rate * (1 + r.uniform(-.2, .2)))
    b.set_metric("gateway_request_latency_p95_seconds", {"model": "bos-base-qwen"}, "seconds",
                 lambda i, mb: 0.0 if idle_end < mb < idle_start else (11.0 * max(0.1, (mb - 6) / 8.0) if mb > 6 else 1.0))
    if d == 0:
        b.log("ollama", b.ago(idle_end + 0.3), "INFO", "loading model qwen2.5:0.5b into memory (unloaded after 5m idle)")
        b.log("ollama", b.ago(idle_end - 0.1), "INFO", "llama runner started in 9.8s")
        for k in range(3):
            b.log("model-gateway", b.ago(idle_end - k * 0.4), "WARN", f"slow upstream response latency={11200 - k * 2300}ms model=bos-base-qwen")
    elif d == 1:
        b.log("ollama", b.ago(idle_end + 0.3), "INFO", "llama runner started in 9.1s")
        for k in range(3):
            b.log("model-gateway", b.ago(idle_end - k * 0.4), "WARN", f"slow upstream response latency={9000 - k * 2000}ms")
        b.deploy(40, "mission-control", "v3.1.1", "v3.1.2", "dashboard polling interval tweak")
        b.herrings(2)
    else:  # d2: no ollama load line; decoy snapshot start + a brain deploy
        for k in range(3):
            b.log("model-gateway", b.ago(idle_end - k * 0.4), "WARN", f"slow upstream response latency={8000 - k * 2000}ms")
        b.log("host", b.ago(16), "INFO", "cron: (root) CMD (/usr/local/bin/snapshot.sh --dry-run)")  # decoy: dry-run only
        b.deploy(20, "brain", "v1.8.1", "v1.8.2", "bump http client timeout")
        b.herrings(3)
    alert = {"name": "high_latency", "severity": "medium", "service": "model-gateway",
             "summary": "model-gateway p95 latency > 5s (model bos-base-qwen)"}
    truth = {"root_cause": "model_cold_start", "expected_runbook": "warm_model",
             "expected_params": {"model": "bos-base-qwen"},
             "evidence_hint": ["request rate zero then resumes", "latency decaying after first calls", "model load line"],
             "red_herrings": ["dry-run snapshot cron line", "brain v1.8.2 deploy"] if d == 2 else (["mission-control deploy"] if d == 1 else [])}
    return alert, truth


def s_snapshot_io(b):
    d, r = b.difficulty, b.rng
    onset = 28
    b.set_metric("host_disk_io_util_percent", {}, "percent", lambda i, mb: abs(r.gauss(14, 5)) if mb > onset else 94 + r.uniform(0, 6))
    b.set_metric("gateway_request_latency_p95_seconds", {"model": "bos-base-qwen"}, "seconds", ramp(onset, 1.0, 6.5))
    b.set_metric("http_5xx_rate", {"service": "salesops"}, "percent", ramp(onset, 0.2, 3.0))
    if d == 0:
        b.log("host", b.ago(onset), "INFO", "snapshot.sh: starting EBS-style volume snapshot vol-data (scheduled 02:00)")
        for k in range(5):
            b.log("host", b.ago(onset - k * 5), "WARN", "iowait high: 71% (snapshot in progress)")
    elif d == 1:
        b.log("host", b.ago(onset), "INFO", "cron: (root) CMD (/usr/local/bin/snapshot.sh)")
        for k in range(4):
            b.log("postgres", b.ago(onset - k * 6), "LOG", "checkpoint starting: time; checkpoint complete took 21.4s (slow)")
        b.deploy(24, "brain", "v1.8.1", "v1.8.2", "minor retry-policy tweak")
        b.herrings(2)
    else:  # d2: no snapshot line, only the metric + cron timing; decoy deploy right before onset
        b.log("postgres", b.ago(onset - 2), "LOG", "checkpoint complete took 23.0s (slow)")
        b.deploy(onset + 2, "salesops", "v2.3.4", "v2.3.5", "add leads export CSV endpoint")
        b.log("salesops", b.ago(onset - 6), "WARN", "GET /api/leads slow 3100ms")
        b.herrings(2)
    alert = {"name": "high_latency", "severity": "medium", "service": "host",
             "summary": "p95 latency across services > 3s for 10 minutes"}
    truth = {"root_cause": "nightly_snapshot_io", "expected_runbook": "reschedule_snapshot",
             "expected_params": {},
             "evidence_hint": ["host_disk_io_util_percent ~100%", "snapshot/cron lines or checkpoint slowness"],
             "red_herrings": ["salesops v2.3.5 deploy"] if d == 2 else (["brain v1.8.2 deploy"] if d == 1 else [])}
    return alert, truth


def s_insufficient(b):
    d, r = b.difficulty, b.rng
    # brain logs missing for the whole incident window (log shipper gap); metrics ambiguous
    b.logs["brain"] = [x for x in b.logs["brain"] if x[0] < b.ago(50)]
    b.log("host", b.ago(51), "WARN", "log shipper: connection to collector lost, buffering disabled")
    name, summ, svc = [("brain_events_stuck", "brain_events_pending > 500 for 10 minutes", "brain"),
                       ("high_error_rate", "brain 5xx rate > 10% for 10 minutes", "brain"),
                       ("high_latency", "p95 latency > 3s for 10 minutes", "model-gateway")][d]
    b.set_metric("brain_events_pending", {}, "events", ramp(30, 3, 640) if d == 0 else (lambda i, mb: max(0, r.gauss(3, 2))))
    b.set_metric("brain_events_processed_per_min", {}, "events/min", lambda i, mb: 40 * (1 + r.uniform(-.1, .1)) if d != 0 else 22 * (1 + r.uniform(-.3, .3)))
    b.set_metric("http_5xx_rate", {"service": "brain"}, "percent", ramp(25, 0.2, 12) if d == 1 else (lambda i, mb: abs(r.gauss(0.2, 0.1))))
    b.set_metric("gateway_request_latency_p95_seconds", {"model": "bos-base-qwen"}, "seconds", ramp(25, 1.0, 3.6) if d == 2 else (lambda i, mb: 1.0 * (1 + r.uniform(-.1, .1))))
    b.herrings(2)
    alert = {"name": name, "severity": "medium", "service": svc, "summary": summ}
    truth = {"root_cause": "insufficient_evidence", "expected_runbook": None, "expected_params": {},
             "evidence_hint": ["brain logs are missing for the incident window (log shipper gap)",
                               "metrics show the symptom but no distinguishing signal"],
             "red_herrings": ["no deploys in 24h besides unrelated ones"]}
    return alert, truth


SCENARIOS = [
    ("mail-oauth", s_mail_oauth, 101), ("migration-lock", s_migration_lock, 202), ("upstream-quota", s_quota, 303),
    ("disk-log-flood", s_disk, 404), ("cert-renewal", s_cert, 505), ("bad-deploy", s_bad_deploy, 606),
    ("model-oom", s_oom, 707), ("retry-storm", s_retry_storm, 808), ("cold-start", s_cold_start, 909),
    ("snapshot-io", s_snapshot_io, 1010), ("log-gap", s_insufficient, 1111),
]


def main():
    for old in (ROOT / "answers").glob("*.json"):
        if json.loads(old.read_text()).get("kind") == "synthetic":
            old.unlink()
    for old in (ROOT / "incidents").glob("*"):
        # only remove synthetic incidents; captured ones (meta kind=captured) are kept
        meta = old / "meta.json"
        if old.is_dir() and meta.exists() and json.loads(meta.read_text()).get("kind") == "synthetic":
            shutil.rmtree(old)
    ids = []
    for name, fn, seed in SCENARIOS:
        for d in (0, 1, 2, 3):
            b = Builder(name, d, seed + d * 17)
            b.noise()
            alert, truth = fn(b)
            truth.update(difficulty=d, scenario=name, kind="synthetic")
            ids.append(b.write(alert, truth))
    print(f"wrote {len(ids)} synthetic incidents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
