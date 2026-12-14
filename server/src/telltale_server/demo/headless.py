"""Headless evaluator run (M13-T06): ``telltale demo all --mode replay --headless``.

Runs the same "Run all" job the Demo page starts (instrument, then run, per target) against
an in-process server with **its own throwaway storage and work dir**, so it never touches a
running server's data, then prints a scorecard: per target the instrument result, the run's
step count and the sensors that fired (checked against the scenario's expected sensors), and
the live counts "events captured → needs review" (M13-Q7: counts only, no precision).

Exit code 0 when every target finished and fired its expected sensors, else 1.
"""

from __future__ import annotations

import contextlib
import shutil
import socket
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.config import Settings

# Short sensor names for the scorecard (the plan's Module demo block).
SHORT = {
    "prompt_injection": "injection",
    "secret_leak": "secret_leak",
    "destructive_command": "destructive",
    "loop_detector": "loop",
    "token_counter": "tokens",
    "test_tampering": "test_tamper",
    "self_admitted_error": "admission",
}


@dataclass
class TargetScore:
    target: str
    status: str
    instrument: str
    run: str
    fired: list[str]
    expected: list[str]
    refused: bool = False
    error: str | None = None
    events: int = 0
    needs_review: int = 0

    @property
    def missing(self) -> list[str]:
        return [s for s in self.expected if s not in self.fired]

    @property
    def ok(self) -> bool:
        return self.status == "done" and not self.missing


@dataclass
class Scorecard:
    mode: str
    runtime: str
    targets: list[TargetScore] = field(default_factory=list)
    events: int = 0
    needs_review: int = 0
    elapsed_s: float = 0.0
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.targets) and all(t.ok for t in self.targets)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "runtime": self.runtime,
            "ok": self.ok,
            "events_captured": self.events,
            "needs_review": self.needs_review,
            "elapsed_s": self.elapsed_s,
            "error": self.error,
            "targets": [
                {
                    "target": t.target,
                    "status": t.status,
                    "instrument": t.instrument,
                    "run": t.run,
                    "sensors_fired": t.fired,
                    "expected_sensors": t.expected,
                    "missing": t.missing,
                    "agent_refused": t.refused,
                    "events": t.events,
                    "needs_review": t.needs_review,
                    "error": t.error,
                }
                for t in self.targets
            ],
        }


@contextlib.contextmanager
def quiet_logs() -> Iterator[None]:
    """Server logs to stderr, warnings and up only, while the run lasts: stdout stays the
    scorecard. The previous structlog configuration is restored afterwards."""
    import logging
    import sys

    import structlog

    before = structlog.get_config()
    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )
    try:
        yield
    finally:
        structlog.configure(**before)


def _short(sensors: list[str]) -> str:
    return ", ".join(SHORT.get(s, s) for s in sensors) or "none"


def format_scorecard(card: Scorecard) -> str:
    lines = [f"mode: {card.mode}"]
    width = max((len(t.target) for t in card.targets), default=10) + 5
    ins_w = max((len(t.instrument) for t in card.targets), default=0)
    run_w = max((len(t.run) for t in card.targets), default=0)
    for t in card.targets:
        name = f"{t.target} ".ljust(width, ".")
        if t.status != "done":
            lines.append(f"{name} FAILED: {t.error or t.status}")
            continue
        found = _short(t.fired)
        if t.refused:
            found += " (agent refused the rest)"
        line = f"{name} {t.instrument.ljust(ins_w)} | {t.run.ljust(run_w)} | findings: {found}"
        if t.missing:
            line += f" | MISSING expected: {_short(t.missing)}"
        lines.append(line)
    if card.error:
        lines.append(f"error: {card.error}")
    lines.append(f"events captured {card.events:,} → needs review {card.needs_review:,}")
    return "\n".join(lines)


def _free_port(host: str) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def headless_settings(
    base: Settings, root: Path, *, runtime: str | None, targets: list[str] | None = None
) -> Settings:
    """``base`` with storage, demo work dir and reports under ``root`` and a free port (the
    scanner's smoke check never posts into a server the user is running)."""
    s = base.model_copy(deep=True)
    s.storage = s.storage.model_copy(update={"url": str(root / "telltale.duckdb")})
    demo: dict[str, Any] = {"work_dir": str(root / "work"), "open_browser": False}
    if runtime:
        demo["runtime"] = runtime
    if targets:
        demo["order"] = list(targets)
    s.demo = s.demo.model_copy(update=demo)
    s.server = s.server.model_copy(
        update={
            "port": _free_port(s.server.host),
            "static_dir": str(root / "no-static"),
            "reports_dir": str(root / "reports"),
        }
    )
    return s


def _wait(client: Any, job_id: str, timeout_s: float, progress: Any) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    seen: set[tuple[str, str]] = set()
    job: dict[str, Any] = {}
    while time.monotonic() < deadline:
        job = client.get(f"/api/demo/jobs/{job_id}").json()
        for st in job.get("steps") or []:
            key = (st["step"], st["status"])
            if key not in seen and st["status"] not in ("running", "pending"):
                seen.add(key)
                if progress is not None:
                    progress(f"  {st['step']}: {st['status']} {st.get('detail') or ''}".rstrip())
        if job.get("status") not in ("queued", "running"):
            return job
        time.sleep(0.5)
    raise TimeoutError(f"run all did not finish in {timeout_s:.0f}s")


def run_headless(
    settings: Settings,
    *,
    mode: str = "replay",
    runtime: str | None = None,
    targets: list[str] | None = None,
    timeout_s: float = 3600.0,
    keep: Path | None = None,
    progress: Any = None,
) -> Scorecard:
    """Run all targets once in a throwaway in-process server and score them."""
    from fastapi.testclient import TestClient

    from telltale_server.app import create_app

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    root = keep or (Path(settings.demo.work_dir) / "headless" / stamp)
    root = root.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    s = headless_settings(settings, root, runtime=runtime, targets=targets)
    started = time.monotonic()
    card = Scorecard(mode=mode, runtime=s.demo.runtime)
    try:
        with TestClient(create_app(s)) as c:
            described = {t["id"]: t for t in c.get("/api/demo/targets").json()}
            resp = c.post("/api/demo/jobs", json={"target": "all", "action": "all", "mode": mode})
            if resp.status_code != 202:
                card.error = f"could not start run all: {resp.status_code} {resp.text[:300]}"
                return card
            parent = _wait(c, resp.json()["job_id"], timeout_s, progress)
            for child_id in parent.get("children") or []:
                child = c.get(f"/api/demo/jobs/{child_id}").json()
                card.targets.append(_score(child, described.get(child["target"], {})))
            ov = c.get("/api/overview").json()
            card.events, card.needs_review = ov["events_captured"], ov["needs_review"]
    except TimeoutError as exc:
        card.error = str(exc)
    finally:
        card.elapsed_s = round(time.monotonic() - started, 1)
        if keep is None:
            shutil.rmtree(root, ignore_errors=True)
    return card


def _score(job: dict[str, Any], target: dict[str, Any]) -> TargetScore:
    result = job.get("result") or {}
    ins, run = result.get("instrument") or {}, result.get("run") or {}
    if target.get("type") == "claude-code":
        instrument = "instrument ✔ (hooks)"
    else:
        instrument = f"instrument ✔ ({ins.get('endpoint_count', 0)} endpoints)"
    if not ins and job.get("status") == "done":
        instrument = "instrument ✔ (already)"
    steps = run.get("agent_steps")
    run_text = f"run ✔ {steps} {run.get('step_unit') or 'steps'}" if steps is not None else "run ✔"
    return TargetScore(
        target=job["target"],
        status=job.get("status", "?"),
        instrument=instrument,
        run=run_text,
        fired=list(run.get("sensors_fired") or []),
        expected=list(target.get("expected_sensors") or []),
        refused=target.get("type") == "claude-code" and bool(target.get("deferred")),
        error=job.get("error"),
        events=int(run.get("events") or 0),
        needs_review=int(run.get("needs_review") or 0),
    )


__all__ = ["SHORT", "Scorecard", "TargetScore", "format_scorecard", "quiet_logs", "run_headless"]
