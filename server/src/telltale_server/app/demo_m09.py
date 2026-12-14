"""``make demo-M09``: start the real server, replay the fixtures, show live SSE findings,
the overview numbers and a session report (docs/plan/M09-server-api.md "Module demo").

The server runs as its own process (``python -m telltale_server.app``) on :8080 (or a free
port when 8080 is taken) with a throwaway DuckDB file; the decision service is used when it
answers on ``models.decision.url``, else model-backed sensors fall back to rules.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from telltale_server.app.testing import OTLP_FIXTURES, REPO_ROOT, fixture_route, read_sse

SEV = {"high": "HIGH", "medium": "MED", "low": "LOW", "info": "INFO"}
REPORT_SESSION = "t-demo"


def _port(preferred: int = 8080) -> int:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])


def _sensor_mix(names: list[str]) -> str:
    """'N deterministic + M model-backed' from the sensors' ``engine`` attribute."""
    from telltale_sensors.registry import Registry

    registry = Registry.discover()
    model = 0
    for name in names:
        factory = registry._factories.get(name)  # no public accessor for factories
        engine = getattr(factory, "engine", "rule")
        model += "decision" in str(engine)
    return f"{len(names) - model} deterministic + {model} model-backed"


def _wait_health(url: str, proc: subprocess.Popen[bytes], timeout: float = 60) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited with code {proc.returncode}")
        try:
            resp = httpx.get(url + "/api/health", timeout=1)
            if resp.status_code == 200:
                return resp.json()
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    raise RuntimeError("server did not become healthy")


def _listen(url: str, out: list[dict[str, Any]], stop: threading.Event) -> None:
    try:
        with (
            httpx.Client(timeout=httpx.Timeout(5, read=None)) as client,
            client.stream("GET", url + "/api/stream") as resp,
        ):
            for frame in read_sse(resp.iter_lines()):
                if frame["data"]["type"] == "finding.new":
                    out.append(frame["data"])
                if stop.is_set():
                    return
    except httpx.HTTPError:
        return


def _settle(url: str, timeout: float = 15) -> dict[str, Any]:
    """Wait until the finding count stops changing (workers drained)."""
    last, stable_since = None, time.monotonic()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ov = httpx.get(url + "/api/overview", timeout=5).json()
        key = (ov["events_captured"], sum(ov["findings_by_sensor"].values()), ov["needs_review"])
        if key != last:
            last, stable_since = key, time.monotonic()
        elif time.monotonic() - stable_since > 1.0:
            return ov
        time.sleep(0.2)
    return httpx.get(url + "/api/overview", timeout=5).json()


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="telltale-demo-m09-"))
    port = _port()
    url = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "TELLTALE__STORAGE__URL": str(work / "telltale.duckdb"),
        "TELLTALE__SERVER__PORT": str(port),
        "TELLTALE__SERVER__HOST": "127.0.0.1",
        "TELLTALE__SERVER__REPORTS_DIR": str(work / "reports"),
        "TELLTALE__SERVER__SSE_HEARTBEAT_S": "1",
    }
    log = (work / "server.log").open("wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "telltale_server.app"], env=env, stdout=log, stderr=log
    )
    try:
        health = _wait_health(url, proc)
        mix = _sensor_mix(health.get("sensors", []))
        print(f"telltale-server ..... up :{port} (sensors: {mix})")
        events: list[dict[str, Any]] = []
        stop = threading.Event()
        listener = threading.Thread(target=_listen, args=(url, events, stop), daemon=True)
        listener.start()
        time.sleep(0.3)
        print(
            f"replaying {OTLP_FIXTURES.relative_to(REPO_ROOT)}/*.json into /ingest/otlp "
            "(Claude Code hook lists into /ingest/hook)"
        )
        with httpx.Client(base_url=url, timeout=10) as http:
            for fixture in sorted(OTLP_FIXTURES.glob("*.json")):
                route, body = fixture_route(fixture)
                resp = http.post(route, json=body)
                if resp.status_code not in (200, 202):
                    print(f"  {fixture.name}: HTTP {resp.status_code} {resp.text[:120]}")
        ov = _settle(url)
        stop.set()
        time.sleep(0.2)
        for e in sorted(events, key=lambda x: x["seq"]):
            f = e["finding"]
            print(
                f"SSE finding.new  {SEV.get(f['severity'], f['severity']):<4} "
                f"{f['label']:<34} {f.get('endpoint_name') or '-'}"
            )
        tokens = ov["input_tokens"] + ov["output_tokens"] + ov["cache_tokens"]
        cost = f"${ov['cost_usd']:.2f}" if ov["cost_usd"] is not None else "n/a"
        print(
            f"GET /api/overview → events {ov['events_captured']}, needs review "
            f"{ov['needs_review']}, tokens {tokens:,}, cost {cost}"
        )
        res = subprocess.run(
            [
                sys.executable,
                "-m",
                "telltale_cli.main",
                "report",
                "--session",
                REPORT_SESSION,
                "--set",
                f"server.port={port}",
                "--set",
                f"server.reports_dir={work / 'reports'}",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            print(f"report ............. failed: {res.stderr.strip()}")
            return 1
        print(f"report ............. {res.stdout.strip()}")
        summary = {"findings_sse": len(events), "overview": ov}
        (work / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
