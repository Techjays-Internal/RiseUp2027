"""Targeted scans for unfitted pipes (M08-T06).

M03 ingest publishes ``UnfittedDetected`` (``IngestService.subscribe``) when a model call has
no endpoint: once per (repo, file, function) frame, or per span key when no frame was
recorded (M03-D11). ``TargetedScanner`` consumes those events off the ingest path (a worker
thread; a listener never blocks or breaks ingest):

- frame inside the repo → targeted scan of that file and its importers. If discovery
  doesn't map the frame's function to an endpoint, the runtime evidence does: an ``llm``
  endpoint is created for it. Plan → patch → verify → commit on a branch, like a diff scan.
- frame outside the repo (a library, a runtime-chosen model) or no frame → nothing to
  patch: after ``PROVISIONAL_AFTER`` calls with the same key (model) a provisional runtime
  endpoint is recorded (``.telltale/provisional.json``, storage when attached, a report).
"""

from __future__ import annotations

import contextlib
import json
import queue
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from telltale_core.config import Settings, load_config
from telltale_core.ids import endpoint_id
from telltale_core.models import AgentAction, AgentReport, EndpointRecord, ScanReport
from telltale_core.schema import EndpointStatus
from telltale_scanner.diff.imports import importers
from telltale_scanner.diff.reconcile import DiffContext
from telltale_scanner.discovery import snapshot
from telltale_scanner.discovery.common import log
from telltale_scanner.patch import locate, publish

PROVISIONAL_AFTER = 3
PROVISIONAL_FILE = "provisional.json"


@dataclass
class TargetedOutcome:
    action: str  # patched | provisional | counting | skipped | failed
    reason: str
    report: ScanReport | None = None
    scan: Any | None = None
    endpoint_id: str | None = None


def map_frame(repo_files: list[str], frame: dict[str, Any] | None) -> tuple[str, str] | None:
    """Repo file + function for a runtime frame (absolute or relative path), else ``None``."""
    if not frame or not frame.get("file"):
        return None
    path = PurePosixPath(str(frame["file"]).replace("\\", "/"))
    func = str(frame.get("function") or "")
    best = None
    for f in repo_files:
        parts = PurePosixPath(f).parts
        if path.parts[-len(parts) :] == parts and (best is None or len(f) > len(best)):
            best = f
    if best is None:
        return None
    return best, func


def qualname_for(source: str, func: str, line: int | None) -> str | None:
    """The qualified name of ``func`` in ``source`` (the one around ``line`` if several)."""
    tree = locate.parse(source)
    if tree is None:
        return None
    cands = [q for q in locate.functions(tree) if q.split(".")[-1] == func or q == func]
    if not cands:
        return None
    if len(cands) == 1 or not line:
        return cands[0]
    fns = locate.functions(tree)
    before = [q for q in cands if fns[q].line <= line]
    return max(before, key=lambda q: fns[q].line) if before else cands[0]


class TargetedScanner:
    def __init__(
        self,
        repo_path: str | Path,
        *,
        settings: Settings | None = None,
        storage: Any | None = None,
        repo_id: str | None = None,
        background: bool = True,
        confirm: Any = None,
    ) -> None:
        self.repo = snapshot.resolve(repo_path, "HEAD").path
        self.confirm = confirm  # H03: confirmation gate for the targeted commit (required)
        self.settings = settings or load_config()
        self.storage = storage
        self.repo_id = repo_id
        self.counts: dict[str, int] = {}
        self.outcomes: list[TargetedOutcome] = []
        self.done: set[tuple[str, str]] = set()
        self._q: queue.Queue[Any] = queue.Queue()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._background = background

    # --- wiring -------------------------------------------------------------------------

    def attach(self, ingest: Any) -> TargetedScanner:
        """Subscribe to an M03 ``IngestService``; use its storage for provisional endpoints."""
        if self.storage is None:
            self.storage = getattr(ingest, "storage", None)
        ingest.subscribe(self.on_unfitted)
        return self

    def on_unfitted(self, event: Any) -> None:
        """Listener: never raises, never blocks ingest (work happens on a worker thread)."""
        try:
            self._q.put_nowait(event)
            if self._background and (self._thread is None or not self._thread.is_alive()):
                self._thread = threading.Thread(target=self._run, daemon=True, name="targeted")
                self._thread.start()
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("targeted: event dropped", error=str(exc))

    def _run(self) -> None:
        while True:
            try:
                ev = self._q.get(timeout=1.0)
            except queue.Empty:
                return
            try:
                self.handle(ev)
            except Exception as exc:  # a failing scan must not kill the worker
                log.warning("targeted scan failed", error=str(exc))
                self.outcomes.append(TargetedOutcome("failed", str(exc)))
            finally:
                self._q.task_done()

    def drain(self, timeout_s: float = 300.0) -> list[TargetedOutcome]:
        """Process queued events (tests, CLI). Returns all outcomes so far."""
        if not self._background:
            while not self._q.empty():
                ev = self._q.get_nowait()
                self.handle(ev)
                self._q.task_done()
            return self.outcomes
        deadline = threading.Event()
        timer = threading.Timer(timeout_s, deadline.set)
        timer.start()
        try:
            while not deadline.is_set() and self._q.unfinished_tasks:
                deadline.wait(0.1)
        finally:
            timer.cancel()
        return self.outcomes

    # --- handling -------------------------------------------------------------------------

    def handle(self, ev: Any) -> TargetedOutcome:
        with self._lock:
            out = self._handle(ev)
            self.outcomes.append(out)
            return out

    def _repo_files(self) -> list[str]:
        out = []
        for p in self.repo.rglob("*.py"):
            rel = p.relative_to(self.repo)
            if not any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
                out.append(rel.as_posix())
        return sorted(out)

    def _handle(self, ev: Any) -> TargetedOutcome:
        frame = getattr(ev, "frame", None)
        mapped = map_frame(self._repo_files(), frame)
        if mapped is not None:
            return self._patch(ev, *mapped)
        key = str(getattr(ev, "model", None) or (frame or {}).get("function") or "unknown")
        self.counts[key] = self.counts.get(key, 0) + 1
        n = self.counts[key]
        where = (frame or {}).get("file") or "no frame"
        if n < PROVISIONAL_AFTER:
            return TargetedOutcome(
                "counting", f"{key}: call {n}/{PROVISIONAL_AFTER} outside the repo ({where})"
            )
        return self._provisional(ev, key, where)

    def _patch(self, ev: Any, file: str, func: str) -> TargetedOutcome:
        from telltale_scanner.graph import ScanError, run_scan  # noqa: PLC0415 - cycle

        ref = snapshot.resolve(self.repo, "HEAD")
        src = publish.git_ops.show_file(self.repo, ref.commit_sha, file)
        line = (getattr(ev, "frame", None) or {}).get("line")
        qual = qualname_for(src or "", func, line) if src else None
        if qual is None:
            return TargetedOutcome("skipped", f"{file}: no function {func!r} at HEAD")
        if (file, qual) in self.done:
            return TargetedOutcome("skipped", f"{file}:{qual} already handled")
        self.done.add((file, qual))
        from telltale_scanner.graph import _work_dir  # noqa: PLC0415

        scan_id = f"sc_{uuid.uuid4().hex[:8]}"
        work = _work_dir(self.settings, ref.path, False)
        snap = work / "snapshots" / scan_id
        all_files = snapshot.export(ref, snap)
        ctx = DiffContext(
            base_sha=ref.commit_sha,
            head_sha=ref.commit_sha,
            changed=[file],
            importers=importers(snap, all_files, [file]),
            deleted=[],
        )
        try:
            scan = run_scan(
                self.repo,
                mode="targeted",
                files=ctx.scan_files,
                settings=self.settings,
                scan_id=scan_id,
                dry_run=False,
                instrument=True,
                diff=ctx.to_dict(),
                targeted={
                    "file": file,
                    "symbol": qual,
                    "model": getattr(ev, "model", None),
                    "event_id": getattr(ev, "event_id", None),
                },
                confirm=self.confirm,
            )
        except ScanError as exc:
            return TargetedOutcome("failed", str(exc))
        ep = next(
            (e for e in scan.state.get("named", []) if (e["file"], e["symbol"]) == (file, qual)),
            None,
        )
        status = scan.report.status
        action = "patched" if status == "succeeded" and scan.report.branch else status
        return TargetedOutcome(
            action,
            f"{file}:{qual} → {scan.report.branch or status}",
            report=scan.report,
            scan=scan,
            endpoint_id=ep["id"] if ep else None,
        )

    def _provisional(self, ev: Any, key: str, where: str) -> TargetedOutcome:
        state = publish.read_state(self.repo) or {}
        repo_id = self.repo_id or getattr(ev, "repo_id", None) or state.get("repo_id")
        repo_id = repo_id or self.repo.name
        eid = endpoint_id(repo_id, "<runtime>", key, "llm")
        now = datetime.now(UTC)
        record = EndpointRecord(
            endpoint_id=eid,
            repo_id=repo_id,
            name=f"runtime › {key}"[:120],
            description=f"Model call made outside the repo's code ({where}); no code to patch.",
            position="outlet",
            kind="llm",
            file=None,
            symbol=key,
            status=EndpointStatus.PROVISIONAL,
            name_source="rule",
            named_at=now,
        )
        path = publish.telltale_dir(self.repo) / PROVISIONAL_FILE
        known: dict[str, Any] = {}
        if path.is_file():
            with contextlib.suppress(ValueError):
                known = json.loads(path.read_text(encoding="utf-8"))
        known[eid] = record.model_dump(mode="json") | {"calls": self.counts.get(key, 0)}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(known, indent=1), encoding="utf-8")
        if self.storage is not None:
            with contextlib.suppress(Exception):
                self.storage.upsert_endpoint(record)
        report = ScanReport(
            scan_id=f"sc_{uuid.uuid4().hex[:8]}",
            repo_id=repo_id,
            commit_sha=snapshot.resolve(self.repo, "HEAD").commit_sha,
            type="targeted",
            status="succeeded",
            started_at=now,
            finished_at=datetime.now(UTC),
            endpoints=[record],
            gaps=[f"{record.name}: runtime-chosen model outside the repo; captured by the proxy"],
            agent_reports=[
                AgentReport(
                    agent="targeted",
                    started_at=now,
                    finished_at=datetime.now(UTC),
                    inputs={"key": key, "frame": where},
                    actions=[
                        AgentAction(
                            action="provisional_endpoint",
                            reason=f"{self.counts.get(key, 0)} unfitted calls, code not in repo",
                            file=None,
                        )
                    ],
                )
            ],
        )
        publish.write_report_file(self.repo, report)
        return TargetedOutcome(
            "provisional", f"{record.name} ({eid}), no patch", report=report, endpoint_id=eid
        )
