"""Performance benchmarks (M14-T05, performance part). Call → alert latency first (D-14).

Measures (technical doc "Performance targets"): call → alert (server path and true end to end
from an SDK-instrumented agent process), SDK overhead, proxy overhead, decision model per
question, ingest throughput, storage per span. Full/diff scan time and Telltale's own scan
cost come from the scanner suites (``scanner.fullscan``, ``scanner.diff``, ``scanner.naming``).
Timing assertions follow D-09: robust percentiles (p95), GC-overlapping samples excluded where
measured in-process, worst case reported alongside. Everything runs on the real components:
the M09 server (ingest + workers + SSE), the M05 decision service with the trained model on,
the M01 SDK, the M02 LiteLLM proxy.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from telltale_evals.metrics import latency_summary, percentile
from telltale_evals.serverkit import live_server, seed_manifest
from telltale_evals.services import decision_service, free_port
from telltale_evals.suite import REPO_ROOT, EvalContext, SuiteResult, suite

OTLP = REPO_ROOT / "fixtures" / "otlp"
ALERT_FIXTURES = (
    "secret_leak.json",
    "destructive.json",
    "loop.json",
    "injection.json",
    "test_tamper.json",
    "admission.json",
    "claude_code_hooks.json",
)
SESSION_KEYS = ("gen_ai.conversation.id", "session.id", "session_id")


# --- SSE listener ------------------------------------------------------------------------


class SseListener:
    """Collects ``finding.new`` frames with their arrival time (epoch seconds)."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.events: list[tuple[float, dict[str, Any]]] = []
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="eval-sse")

    def _run(self) -> None:
        from telltale_server.app.testing import read_sse  # noqa: PLC0415

        with (
            contextlib.suppress(Exception),
            httpx.stream("GET", f"{self.url}/api/stream", timeout=None) as resp,
        ):
            self._ready.set()
            for frame in read_sse(resp.iter_lines()):
                if frame.get("event") == "finding.new":
                    with self._lock:
                        self.events.append((time.time(), frame["data"]))
                if self._stop.is_set():
                    break

    def __enter__(self) -> SseListener:
        self._thread.start()
        self._ready.wait(10)
        time.sleep(0.2)
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()

    def first_for(self, session: str) -> tuple[float, dict[str, Any]] | None:
        with self._lock:
            for t, data in self.events:
                d = data.get("finding", data)
                if d.get("session_id") == session:
                    return t, d
        return None


def _uniquify(doc: Any, rep: str) -> tuple[Any, set[str]]:
    """Fresh span/trace IDs and session IDs per repetition (so ingest doesn't dedupe)."""
    doc = copy.deepcopy(doc)
    sessions: set[str] = set()

    def h(v: str, n: int) -> str:
        return hashlib.sha256(f"{rep}|{v}".encode()).hexdigest()[:n] if v else v

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            for k in ("traceId", "spanId", "parentSpanId"):
                if isinstance(x.get(k), str) and x[k]:
                    x[k] = h(x[k], len(x[k]))
            if x.get("key") in SESSION_KEYS and isinstance(x.get("value"), dict):
                v = x["value"].get("stringValue")
                if v:
                    x["value"]["stringValue"] = f"{v}-{rep}"
                    sessions.add(f"{v}-{rep}")
            for k in ("session_id",):
                if isinstance(x.get(k), str):
                    x[k] = f"{x[k]}-{rep}"
                    sessions.add(x[k])
            for k in ("tool_use_id", "telltale_event_id", "prompt_id"):
                if isinstance(x.get(k), str):
                    x[k] = f"{x[k]}-{rep}"
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(doc)
    return doc, sessions


def call_to_alert_server(url: str, reps: int, storage: Any) -> dict[str, list[float]]:
    """POST a recorded fixture (raw canaries restored) → first SSE ``finding.new`` (ms)."""
    from telltale_server.app.testing import fixture_route, with_raw_canaries  # noqa: PLC0415

    seed_manifest(storage, OTLP / "manifest.yaml")
    out: dict[str, list[float]] = {}
    with SseListener(url) as sse:
        for name in ALERT_FIXTURES:
            route, body = fixture_route(OTLP / name)
            body = with_raw_canaries(body)
            for rep in range(reps):
                doc, sessions = _uniquify(body, f"r{rep}-{secrets.token_hex(3)}")
                t0 = time.time()
                httpx.post(f"{url}{route}", json=doc, timeout=30).raise_for_status()
                deadline = time.time() + 15
                hit = None
                while time.time() < deadline and hit is None:
                    hits = [sse.first_for(s) for s in sessions]
                    hits = [x for x in hits if x]
                    hit = min(hits, key=lambda x: x[0]) if hits else None
                    if hit is None:
                        time.sleep(0.002)
                if hit is not None:
                    out.setdefault(name, []).append((hit[0] - t0) * 1000)
                else:
                    out.setdefault(name + " (no alert)", []).append(15000.0)
    return out


def call_to_alert_e2e(url: str, n: int) -> tuple[list[float], dict[str, Any]]:
    """Agent process with the real SDK → OTLP/HTTP → server → SSE (ms from the call)."""
    with SseListener(url) as sse:
        proc = subprocess.run(
            [sys.executable, "-m", "telltale_evals.probes.call_probe", url, str(n), "0.3"],
            capture_output=True,
            text=True,
            timeout=300,
            cwd=REPO_ROOT,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"call probe failed: {proc.stderr[-800:]}")
        calls = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.startswith("{")]
        calls = [c for c in calls if "session" in c]
        deadline = time.time() + 10
        while time.time() < deadline and any(sse.first_for(c["session"]) is None for c in calls):
            time.sleep(0.05)
        lat, missing = [], []
        for c in calls:
            hit = sse.first_for(c["session"])
            if hit is None:
                missing.append(c["session"])
            else:
                lat.append((hit[0] - c["t_call"]) * 1000)
                label = hit[1].get("label")
    return lat, {"missing": missing, "label": label if lat else None}


# --- SDK / proxy overhead ----------------------------------------------------------------


def sdk_overhead(n: int) -> dict[str, Any]:
    runs = {}
    for flag in ("", "--init"):
        cmd = [sys.executable, "-m", "telltale_evals.probes.sdk_probe", f"--n={n}"]
        if flag:
            cmd.append(flag)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=REPO_ROOT)
        if proc.returncode != 0:
            raise RuntimeError(f"sdk probe failed: {proc.stderr[-800:]}")
        runs[flag or "off"] = json.loads(proc.stdout.strip().splitlines()[-1])
    off = [t for t, g in zip(runs["off"]["ms"], runs["off"]["gc"], strict=True) if not g]
    on = [t for t, g in zip(runs["--init"]["ms"], runs["--init"]["gc"], strict=True) if not g]
    return {
        "off": latency_summary(off),
        "on": latency_summary(on),
        "p95_overhead_ms": percentile(on, 95) - percentile(off, 95),
        "p50_overhead_ms": percentile(on, 50) - percentile(off, 50),
        "worst_on_ms": max(runs["--init"]["ms"]),
        "gc_excluded": sum(runs["--init"]["gc"]) + sum(runs["off"]["gc"]),
        "max_gc_ms": max(runs["--init"]["max_gc_ms"], runs["off"]["max_gc_ms"]),
    }


@contextlib.contextmanager
def _thread_server(app: Any) -> Iterator[str]:
    import uvicorn  # noqa: PLC0415

    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio")
    )
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    deadline = time.monotonic() + 15
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True


def proxy_overhead(n: int) -> dict[str, Any]:
    """Model calls direct to the mock provider vs through the real LiteLLM proxy (M02:
    LiteLLM + Telltale callback + Telltale upstream), same body, same machine."""
    from starlette.applications import Starlette  # noqa: PLC0415
    from starlette.responses import Response  # noqa: PLC0415
    from starlette.routing import Route  # noqa: PLC0415

    from telltale_proxy import mock_upstream  # noqa: PLC0415
    from telltale_proxy.testing import openai_body  # noqa: PLC0415

    async def traces(request):  # noqa: ANN001, ANN202
        await request.body()
        return Response(b"", media_type="application/x-protobuf")

    collector = Starlette(routes=[Route("/v1/traces", traces, methods=["POST"])])
    with (
        _thread_server(mock_upstream.create_app()) as mock_url,
        _thread_server(collector) as col_url,
        tempfile.TemporaryDirectory(prefix="tt-proxy-") as tmp,
    ):
        port, up = free_port(), free_port()
        key = "sk-tt-" + secrets.token_hex(16)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("TELLTALE") and k not in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY")
        }
        env.update(
            TELLTALE__PROXY__MASTER_KEY=key,
            TELLTALE__COLLECTOR__OTLP_HTTP=col_url,
            OPENAI_API_KEY="mock-openai-key",
            ANTHROPIC_API_KEY="mock-anthropic-key",
        )
        args = [
            "--set", "proxy.mode=live",
            "--set", f"proxy.upstream_port={up}",
            "--set", f"proxy.openai_base={mock_url}/v1",
            "--set", f"proxy.anthropic_base={mock_url}",
        ]  # fmt: skip
        log = Path(tmp) / "proxy.log"
        proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "telltale_proxy", "serve", "--port", str(port), *args],
            env=env,
            stdout=log.open("w"),
            stderr=subprocess.STDOUT,
            cwd=tmp,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 120
            while True:
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"proxy did not start: {log.read_text()[-1500:]}")
                with contextlib.suppress(httpx.HTTPError):
                    if httpx.get(f"{url}/health/liveliness", timeout=1).status_code == 200:
                        break
                time.sleep(0.25)
            body = openai_body("benchmark", model="gpt-4o-mini")
            with httpx.Client(timeout=30) as c:
                direct_h = {"authorization": "Bearer mock-openai-key"}
                proxy_h = {"authorization": f"Bearer {key}"}
                for _ in range(10):  # warm-up both paths
                    c.post(f"{mock_url}/v1/chat/completions", json=body, headers=direct_h)
                    c.post(f"{url}/v1/chat/completions", json=body, headers=proxy_h)
                direct, proxied = [], []
                for _ in range(n):
                    t0 = time.perf_counter()
                    r = c.post(f"{mock_url}/v1/chat/completions", json=body, headers=direct_h)
                    direct.append((time.perf_counter() - t0) * 1000)
                    r.raise_for_status()
                    t0 = time.perf_counter()
                    r = c.post(f"{url}/v1/chat/completions", json=body, headers=proxy_h)
                    proxied.append((time.perf_counter() - t0) * 1000)
                    r.raise_for_status()
        finally:
            proc.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(10)
    return {
        "direct": latency_summary(direct),
        "proxy": latency_summary(proxied),
        "p95_overhead_ms": percentile(proxied, 95) - percentile(direct, 95),
        "p50_overhead_ms": percentile(proxied, 50) - percentile(direct, 50),
    }


# --- decision model, ingest, storage -----------------------------------------------------


def decision_latency(per_question: int = 100) -> dict[str, Any]:
    """Batch of 100 eval items per question (M05 dev), one item per call, ONNX on CPU."""
    from telltale_evals.suites.decision import _load_model, m05_items, model_probs  # noqa: PLC0415

    clf = _load_model()
    if clf is None:
        raise RuntimeError("no trained decision model")
    items = m05_items("dev", per_question=per_question)
    out: dict[str, Any] = {"model_version": clf.version}
    for q, its in items.items():
        _, lat = model_probs(clf, its)
        out[q] = latency_summary(lat)
    return out


def _synthetic_doc(batch: int, offset: int, run: str) -> dict[str, Any]:
    from telltale_server.app.testing import llm_attrs, otlp_doc, otlp_span  # noqa: PLC0415

    spans = []
    for i in range(batch):
        k = offset + i
        sid = hashlib.sha256(f"{run}-{k}".encode()).hexdigest()[:16]
        tid = hashlib.sha256(f"{run}-t{k // 20}".encode()).hexdigest()[:32]
        text = f"Summarise ticket {k}: customer reports the export button does nothing on page 3."
        spans.append(
            otlp_span(
                sid,
                llm_attrs(f"load-{run}-{k // 20}", text=text, step=k % 20 + 1),
                trace_id=tid,
                start_s=k * 0.01,
            )
        )
    return otlp_doc(spans, service="load-agent")


def ingest_throughput(url: str, srv: Any, total: int, batch: int) -> dict[str, Any]:
    """Send ``total`` synthetic spans as fast as ingest accepts them; throughput = spans
    ingested **and sensed** (queue drained) per second, end to end."""
    run = secrets.token_hex(3)
    before = srv.counts()["spans"]
    t0 = time.monotonic()
    with httpx.Client(timeout=60) as c:
        for off in range(0, total, batch):
            c.post(f"{url}/ingest/otlp", json=_synthetic_doc(batch, off, run)).raise_for_status()
    t_ingest = time.monotonic() - t0
    srv.drain(timeout=300)
    t_all = time.monotonic() - t0
    n = srv.counts()["spans"] - before
    return {
        "spans": n,
        "ingest_s": round(t_ingest, 2),
        "total_s": round(t_all, 2),
        "accepted_per_s": n / t_ingest if t_ingest else None,
        "sensed_per_s": n / t_all if t_all else None,
    }


def storage_per_span(srv: Any) -> dict[str, Any]:
    """DuckDB file size after the runs, minus payload bytes, per stored span."""
    st = srv.storage
    with contextlib.suppress(Exception):
        st.con.execute("CHECKPOINT")
    size = srv.db.stat().st_size + sum(
        p.stat().st_size for p in srv.db.parent.glob(srv.db.name + ".wal")
    )
    spans = srv.counts()["spans"]
    payload = st.query("SELECT coalesce(sum(size_bytes), 0) AS b FROM payloads")[0]["b"]
    return {
        "db_bytes": size,
        "spans": spans,
        "payload_bytes": int(payload),
        "bytes_per_span_excl_payload": (size - int(payload)) / spans if spans else None,
        "bytes_per_span_incl_payload": size / spans if spans else None,
    }


@suite(
    "perf.bench",
    needs="M09 server, M05 decision service (trained model), M01 SDK, M02 proxy",
    description="Benchmarks: call→alert (D-14), SDK/proxy overhead, decision, ingest, storage",
)
def perf_bench(ctx: EvalContext) -> SuiteResult:
    out = SuiteResult()
    reps = 3 if ctx.fast else 10
    art: dict[str, Any] = {"loadavg_start": os.getloadavg(), "cpus": os.cpu_count()}
    with (
        tempfile.TemporaryDirectory(prefix="tt-perf-") as tmp,
        decision_service() as svc,
        live_server(svc.url, db=Path(tmp) / "perf.duckdb") as srv,
    ):
        if True:
            art["model_version"] = svc.model_version
            # 1. call → alert, headline (D-14)
            per = call_to_alert_server(srv.url, reps, srv.storage)
            allv = [v for k, vs in per.items() if "(no alert)" not in k for v in vs]
            missing = {k: len(v) for k, v in per.items() if "(no alert)" in k}
            s = latency_summary(allv)
            out.add(
                "call → alert latency p95 (server: POST → SSE finding.new)",
                s["p95"],
                unit="ms",
                target="perf.call_to_alert_ms",
                note=f"median {s['p50']:.0f} ms, worst {s['max']:.0f} ms over {len(allv)} calls "
                f"({reps}× {len(ALERT_FIXTURES)} fixtures incl. injection/test-tamper/admission "
                f"with the decision model {svc.model_version or 'OFF'})"
                + (f"; NO ALERT: {missing}" if missing else ""),
                detail={k: latency_summary(v) for k, v in per.items()},
            )
            for k, vs in per.items():
                ls = latency_summary(vs)
                out.add(
                    f"call → alert {k.removesuffix('.json')} (median / worst)",
                    ls["p50"],
                    unit="ms",
                    note=f"worst {ls['max']:.0f} ms, n={len(vs)}",
                )
            e2e, info = call_to_alert_e2e(srv.url, 10 if not ctx.fast else 4)
            if e2e:
                es = latency_summary(e2e)
                out.add(
                    "call → alert latency p95 (end to end: SDK agent process → SSE)",
                    es["p95"],
                    unit="ms",
                    target="perf.call_to_alert_ms",
                    note=f"median {es['p50']:.0f} ms, worst {es['max']:.0f} ms, n={len(e2e)}; "
                    f"includes the SDK's 0.5 s export interval; alert {info['label']}"
                    + (f"; missing {len(info['missing'])}" if info["missing"] else ""),
                )
            else:
                out.add(
                    "call → alert latency p95 (end to end: SDK agent process → SSE)",
                    None,
                    target="perf.call_to_alert_ms",
                    note=f"no alerts received: {info}",
                )
            # 5. ingest throughput
            total = 2000 if ctx.fast else 6000
            ing = ingest_throughput(srv.url, srv, total, 100)
            art["ingest"] = ing
            out.add(
                "ingest throughput (ingested + sensed, sustained)",
                ing["sensed_per_s"],
                unit="spans/s",
                target="perf.ingest_spans_per_s",
                note=f"{ing['spans']} synthetic LLM spans in {ing['total_s']} s end to end "
                f"(accepted {ing['accepted_per_s']:.0f}/s at the API); 2 workers",
            )
            # 8. storage
            stg = storage_per_span(srv)
            art["storage"] = stg
            out.add(
                "storage per span (excl. payload)",
                stg["bytes_per_span_excl_payload"],
                unit="B",
                target="perf.storage_bytes_per_span",
                note=f"DuckDB {stg['db_bytes'] / 1e6:.1f} MB for {stg['spans']} spans, payload "
                f"{stg['payload_bytes'] / 1e6:.2f} MB; incl. payload "
                f"{stg['bytes_per_span_incl_payload']:.0f} B/span (DuckDB block allocation "
                "included)",
            )
    # 2. SDK overhead
    sdk = sdk_overhead(150 if ctx.fast else 500)
    art["sdk"] = sdk
    out.add(
        "SDK overhead per call p95",
        sdk["p95_overhead_ms"],
        unit="ms",
        target="perf.sdk_overhead_p95_ms",
        note=f"p95 {sdk['on']['p95']:.2f} ms with init() vs {sdk['off']['p95']:.2f} ms without "
        f"(OpenAI SDK → mock model server + captured tool step); median overhead "
        f"{sdk['p50_overhead_ms']:.2f} ms; worst with init {sdk['worst_on_ms']:.1f} ms; "
        f"{sdk['gc_excluded']} GC-overlapping samples excluded (max GC pause "
        f"{sdk['max_gc_ms']:.1f} ms, D-09)",
    )
    # 3. proxy overhead
    px = proxy_overhead(60 if ctx.fast else 200)
    art["proxy"] = px
    out.add(
        "proxy overhead per model call p95",
        px["p95_overhead_ms"],
        unit="ms",
        target="perf.proxy_overhead_p95_ms",
        note=f"p95 {px['proxy']['p95']:.1f} ms through LiteLLM + Telltale upstream vs "
        f"{px['direct']['p95']:.1f} ms direct to the mock provider; median overhead "
        f"{px['p50_overhead_ms']:.1f} ms",
    )
    # 4. decision model per question
    dl = decision_latency(30 if ctx.fast else 100)
    art["decision"] = dl
    worst_q = max(("injection", "test_tamper", "admission"), key=lambda q: dl[q]["p95"])
    out.add(
        "decision model per question p95 (CPU)",
        dl[worst_q]["p95"],
        unit="ms",
        target="perf.decision_ms_per_question",
        note=", ".join(
            f"{q} p50 {dl[q]['p50']:.0f} / p95 {dl[q]['p95']:.0f} ms"
            for q in ("injection", "test_tamper", "admission")
        )
        + f" ({dl['model_version']}, one item per call, 100 M05 dev items per question)",
    )
    art["loadavg_end"] = os.getloadavg()
    out.notes.append(
        f"machine: {os.cpu_count()} CPUs, load average {art['loadavg_start'][0]:.1f} at start / "
        f"{art['loadavg_end'][0]:.1f} at end (other agents may share the machine; the "
        "technical doc's targets assume a quiet 8-core laptop)"
    )
    out.notes.append(
        "Full scan, diff scan and Telltale's own scan cost: see scanner.fullscan, "
        "scanner.diff and scanner.naming."
    )
    out.artifacts = art
    return out
