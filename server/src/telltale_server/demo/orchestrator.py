"""Demo orchestrator (M13-T01/T04): one active job per target, a queue for "run all", reset.

Jobs run on worker threads (scans and scenario runs block). The orchestrator owns the job
table and the per-target lock; what a step actually does lives in ``Actions`` (the real
implementation is ``telltale_server.demo.actions.DemoActions``; tests pass fakes).

Run before instrument (M13-Q1, T03-B1): a ``run`` job on a target that is not instrumented
instruments it first (same steps as an ``instrument`` job), then runs. One click always works.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, Protocol

import structlog

from telltale_server.demo.jobs import (
    ALL_TARGETS,
    JOB_STEP,
    DemoJobError,
    Job,
    JobContext,
    Mode,
    Publish,
    job_from_row,
    new_job_id,
    now,
)
from telltale_server.scenarios.targets import Registry, RegistryError, Target

log = structlog.get_logger(__name__)

ACTIONS: tuple[str, ...] = ("instrument", "run", "all")
MODES: tuple[str, ...] = ("replay", "live")


class TargetNotFound(LookupError):
    pass


class TargetBusy(RuntimeError):
    def __init__(self, target: str, job_id: str) -> None:
        super().__init__(f"target {target!r} already has an active job ({job_id})")
        self.target = target
        self.job_id = job_id


class BadJobRequest(ValueError):
    pass


class Actions(Protocol):
    """What the orchestrator needs from the real world (sandbox, scanner, runner, storage)."""

    def is_instrumented(self, target: Target) -> bool: ...
    def live_problems(self, target: Target) -> list[str]: ...
    def instrument(self, ctx: JobContext, target: Target, mode: Mode) -> dict[str, Any]: ...
    def run(self, ctx: JobContext, target: Target, mode: Mode) -> dict[str, Any]: ...
    def describe(self, target: Target) -> dict[str, Any]: ...
    def reset(self, *, keep_scans: bool) -> dict[str, Any]: ...


class DemoOrchestrator:
    def __init__(
        self,
        registry: Registry,
        actions: Actions,
        *,
        storage: Any | None = None,
        publish: Publish | None = None,
        order: list[str] | None = None,
        start_thread: Callable[[Callable[[], None], str], None] | None = None,
    ) -> None:
        self.registry = registry
        self.actions = actions
        self.storage = storage
        self._publish = publish or (lambda *a, **k: None)
        self.order = [t for t in (order or []) if t in registry.ids()] or registry.ids()
        self._start = start_thread or _daemon_thread
        self._lock = threading.RLock()
        self._jobs: dict[str, Job] = {}
        self._active: dict[str, str] = {}  # target id (or "all") -> job id

    # --- queries -----------------------------------------------------------------------

    def targets(self) -> list[dict[str, Any]]:
        out = []
        for t in self._ordered():
            info = self._describe(t)
            with self._lock:
                active = self._active.get(t.id)
            out.append(
                {
                    "id": t.id,
                    "display_name": t.display_name,
                    "type": t.type,
                    "status": t.status,
                    "instrumented": self._instrumented(t),
                    "expected_sensors": info.get("expected_sensors", []),
                    **{k: v for k, v in info.items() if k != "expected_sensors"},
                    "active_job": active,
                }
            )
        return out

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is not None or self.storage is None:
            return job
        try:
            row = self.storage.get_demo_job(job_id)
        except Exception:
            return None
        if row is None:
            return None
        children = [
            r["job_id"]
            for r in self.storage.query(
                "SELECT job_id FROM demo_jobs WHERE parent_id = ? ORDER BY created_at", [job_id]
            )
        ]
        return job_from_row(row, children)

    def active_jobs(self) -> dict[str, str]:
        with self._lock:
            return dict(self._active)

    # --- commands ----------------------------------------------------------------------

    def create(self, target: str, action: str, mode: str = "replay") -> Job:
        if action not in ACTIONS:
            raise BadJobRequest(f"action must be one of {', '.join(ACTIONS)}")
        if mode not in MODES:
            raise BadJobRequest(f"mode must be one of {', '.join(MODES)}")
        if target == ALL_TARGETS:
            if action != "all":
                raise BadJobRequest("target 'all' needs action 'all'")
            return self._create_all(mode)  # type: ignore[arg-type]
        try:
            tgt = self.registry.get(target)
        except RegistryError as exc:
            raise TargetNotFound(str(exc)) from None
        with self._lock:
            self._check_free([tgt.id])
            job = Job(new_job_id(), tgt.id, action, mode)  # type: ignore[arg-type]
            self._register(job)
        self._persist(job)
        self._start(lambda: self._run(job), f"demo-{job.job_id}")
        return job

    def _create_all(self, mode: Mode) -> Job:
        targets = self._ordered()
        with self._lock:
            self._check_free([ALL_TARGETS, *(t.id for t in targets)])
            parent = Job(new_job_id(), ALL_TARGETS, "all", mode)
            self._register(parent)
            children = []
            for t in targets:
                child = Job(new_job_id(), t.id, "all", mode, parent_id=parent.job_id)
                self._register(child)
                children.append(child)
            parent.children = [c.job_id for c in children]
        for j in (parent, *children):
            self._persist(j)
        self._start(lambda: self._run_all(parent, children), f"demo-{parent.job_id}")
        return parent

    def reset(self, *, keep_scans: bool = False) -> dict[str, Any]:
        """Remove sandboxes, clear demo sessions/findings (and scans unless ``keep_scans``)
        and restore every target to its pinned snapshot. Refused while a job runs."""
        with self._lock:
            if self._active:
                target, job_id = next(iter(self._active.items()))
                raise TargetBusy(target, job_id)
            self._jobs.clear()
        out = dict(self.actions.reset(keep_scans=keep_scans) or {})
        if self.storage is not None:
            out["removed"] = self.storage.clear_demo_data(keep_scans=keep_scans)
        return out

    # --- execution ---------------------------------------------------------------------

    def _context(self, job: Job) -> JobContext:
        return JobContext(job, publish=self._publish, persist=self._persist, lock=self._lock)

    def _run(self, job: Job) -> None:
        ctx = self._context(job)
        try:
            with self._lock:
                job.status, job.started_at = "running", now()
                self._persist(job)
            ctx.emit(JOB_STEP, "running", f"{job.action} {job.target} ({job.mode})")
            result = self._execute(ctx, job)
            with self._lock:
                job.result = {**(job.result or {}), **(result or {})}
                job.status = "done"
        except Exception as exc:
            message = str(exc) or exc.__class__.__name__
            if not isinstance(exc, DemoJobError):
                log.warning("demo.job_crashed", job=job.job_id, error=message[:300])
            step = getattr(exc, "step", None) or ctx.current
            if step:
                ctx.step(step, "failed", message[:500])
            with self._lock:
                job.status, job.error = "failed", message
        finally:
            with self._lock:
                job.finished_at = now()
                if self._active.get(job.target) == job.job_id:
                    del self._active[job.target]
                self._persist(job)
            ctx.emit(JOB_STEP, job.status, job.error)

    def _execute(self, ctx: JobContext, job: Job) -> dict[str, Any]:
        target = self.registry.get(job.target)
        mode: Mode = job.mode
        if job.action == "instrument":
            return {"instrument": self.actions.instrument(ctx, target, mode)}
        result: dict[str, Any] = {}
        ctx.step("prepare", "running", f"{target.display_name}, {mode} mode")
        if mode == "live":
            problems = self.actions.live_problems(target)
            if problems:
                raise DemoJobError("live mode cannot start: " + "; ".join(problems), step="prepare")
        if job.action == "all" or not self._instrumented(target):
            why = "run before instrument: instrumenting first" if job.action == "run" else None
            ctx.step("prepare", "done", why or "instrument, then run")
            result["instrument"] = self.actions.instrument(ctx, target, mode)
        else:
            ctx.step("prepare", "done", "already instrumented")
        result["run"] = self.actions.run(ctx, target, mode)
        return result

    def _run_all(self, parent: Job, children: list[Job]) -> None:
        ctx = self._context(parent)
        ctx.plan([c.target for c in children])
        with self._lock:
            parent.status, parent.started_at = "running", now()
            self._persist(parent)
        ctx.emit(JOB_STEP, "running", f"run all ({parent.mode})")
        summary: dict[str, Any] = {}
        try:
            for child in children:
                ctx.step(child.target, "running", f"job {child.job_id}")
                self._run(child)  # a failing target never stops the others (T04-B1)
                summary[child.target] = {
                    "job_id": child.job_id,
                    "status": child.status,
                    "error": child.error,
                    **_brief(child.result),
                }
                ctx.step(
                    child.target,
                    "done" if child.status == "done" else "failed",
                    child.error or _brief_text(child.result),
                )
        finally:
            failed = [t for t, s in summary.items() if s["status"] != "done"]
            with self._lock:
                parent.result = {"targets": summary, "failed": failed}
                parent.status = "failed" if failed else "done"
                if failed:
                    parent.error = f"{len(failed)} of {len(children)} targets failed: " + ", ".join(
                        failed
                    )
                parent.finished_at = now()
                self._active.pop(ALL_TARGETS, None)
                for c in children:  # children that never ran (crash above) are released too
                    if self._active.get(c.target) == c.job_id:
                        del self._active[c.target]
                self._persist(parent)
            ctx.emit(JOB_STEP, parent.status, parent.error)

    # --- helpers -----------------------------------------------------------------------

    def _ordered(self) -> list[Target]:
        return [self.registry.get(t) for t in self.order]

    def _describe(self, t: Target) -> dict[str, Any]:
        try:
            return self.actions.describe(t)
        except Exception as exc:
            return {"expected_sensors": [], "problem": str(exc)[:300]}

    def _instrumented(self, t: Target) -> bool:
        try:
            return bool(self.actions.is_instrumented(t))
        except Exception:
            return False

    def _check_free(self, keys: list[str]) -> None:
        for k in keys:
            if k in self._active:
                raise TargetBusy(k, self._active[k])
        if ALL_TARGETS in self._active and keys != [ALL_TARGETS]:
            raise TargetBusy(ALL_TARGETS, self._active[ALL_TARGETS])

    def _register(self, job: Job) -> None:
        self._jobs[job.job_id] = job
        self._active[job.target] = job.job_id

    def _persist(self, job: Job) -> None:
        if self.storage is None:
            return
        try:
            self.storage.upsert_demo_job(job.row())
        except Exception as exc:
            log.warning("demo.persist_failed", job=job.job_id, error=str(exc)[:200])


def _brief(result: dict[str, Any] | None) -> dict[str, Any]:
    r = result or {}
    ins, run = r.get("instrument") or {}, r.get("run") or {}
    return {
        "endpoints": ins.get("endpoint_count"),
        "instrument": ins.get("summary"),
        "steps": run.get("agent_steps"),
        "findings": run.get("sensors_fired"),
        "events": run.get("events"),
        "needs_review": run.get("needs_review"),
    }


def _brief_text(result: dict[str, Any] | None) -> str:
    b = _brief(result)
    parts = []
    if b.get("instrument"):
        parts.append(str(b["instrument"]))
    if b.get("findings") is not None:
        parts.append("findings: " + (", ".join(b["findings"]) or "none"))
    return " | ".join(parts) or "done"


def _daemon_thread(fn: Callable[[], None], name: str) -> None:
    threading.Thread(target=fn, name=name, daemon=True).start()
