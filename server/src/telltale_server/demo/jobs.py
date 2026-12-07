"""Demo jobs (M13-T01): the job model, its steps and the context an action reports through.

A job is one click on the Demo page: ``instrument`` a target, ``run`` its scenario, or ``all``
(instrument then run; with target ``all``, every target in order, one child job each). Every
step change is stored in ``demo_jobs`` and published as a ``demo.step`` stream event. The
pseudo-step ``job`` carries the job's own status (running → done | failed) so a client
following the stream knows when a job ends without polling.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import structlog

log = structlog.get_logger(__name__)

Action = Literal["instrument", "run", "all"]
Mode = Literal["replay", "live"]
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]
StepStatus = Literal["pending", "running", "done", "failed", "skipped"]

ALL_TARGETS = "all"
JOB_STEP = "job"  # pseudo-step announcing the job's own status on the stream
ACTIVE: frozenset[str] = frozenset({"queued", "running"})

Publish = Callable[..., None]


def now() -> datetime:
    return datetime.now(UTC)


def iso(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None


def new_job_id() -> str:
    return f"dj_{uuid.uuid4().hex[:10]}"


class DemoJobError(RuntimeError):
    """A job step failed; the message is shown on the card (user-facing)."""

    def __init__(self, message: str, *, step: str | None = None) -> None:
        super().__init__(message)
        self.step = step


@dataclass
class Step:
    step: str
    status: StepStatus = "pending"
    detail: str | None = None
    at: datetime | None = None

    def view(self) -> dict[str, Any]:
        return {"step": self.step, "status": self.status, "detail": self.detail, "at": iso(self.at)}


@dataclass
class Job:
    job_id: str
    target: str
    action: Action
    mode: Mode
    status: JobStatus = "queued"
    steps: list[Step] = field(default_factory=list)
    session_id: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    parent_id: str | None = None
    children: list[str] = field(default_factory=list)

    @property
    def active(self) -> bool:
        return self.status in ACTIVE

    def view(self) -> dict[str, Any]:
        """The contract's ``DemoJob`` (plus ``parent_id`` and ``children``)."""
        return {
            "job_id": self.job_id,
            "target": self.target,
            "action": self.action,
            "mode": self.mode,
            "status": self.status,
            "steps": [s.view() for s in self.steps],
            "session_id": self.session_id,
            "result": self.result,
            "error": self.error,
            "created_at": iso(self.created_at),
            "started_at": iso(self.started_at),
            "finished_at": iso(self.finished_at),
            "parent_id": self.parent_id,
            "children": list(self.children),
        }

    def row(self) -> dict[str, Any]:
        """The ``demo_jobs`` row (children are found again through ``parent_id``)."""
        return {
            "job_id": self.job_id,
            "target": self.target,
            "action": self.action,
            "mode": self.mode,
            "status": self.status,
            "steps": [s.view() for s in self.steps],
            "session_id": self.session_id,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "result": self.result,
            "parent_id": self.parent_id,
        }


def job_from_row(row: dict[str, Any], children: list[str] | None = None) -> Job:
    steps = [
        Step(
            step=s.get("step", "?"),
            status=s.get("status", "pending"),
            detail=s.get("detail"),
            at=datetime.fromisoformat(s["at"].replace("Z", "+00:00")) if s.get("at") else None,
        )
        for s in row.get("steps") or []
    ]
    return Job(
        job_id=row["job_id"],
        target=row["target"],
        action=row["action"],
        mode=row["mode"],
        status=row["status"],
        steps=steps,
        session_id=row.get("session_id"),
        result=row.get("result"),
        error=row.get("error"),
        created_at=row["created_at"],
        started_at=row.get("started_at"),
        finished_at=row.get("finished_at"),
        parent_id=row.get("parent_id"),
        children=children or [],
    )


class JobContext:
    """What an action uses to report progress. Thread-safe; never raises into the action
    because of storage or stream problems (both are logged and skipped)."""

    def __init__(
        self,
        job: Job,
        *,
        publish: Publish,
        persist: Callable[[Job], None],
        lock: threading.RLock,
    ) -> None:
        self.job = job
        self._publish = publish
        self._persist = persist
        self._lock = lock
        self.current: str | None = None

    def step(self, name: str, status: StepStatus, detail: str | None = None) -> None:
        with self._lock:
            found = next((s for s in self.job.steps if s.step == name), None)
            if found is None:
                found = Step(step=name)
                self.job.steps.append(found)
            found.status = status
            if detail is not None:
                found.detail = detail
            found.at = now()
            if status == "running":
                self.current = name
            elif self.current == name:
                self.current = None
            self._save()
        self.emit(name, status, found.detail)

    def plan(self, names: list[str]) -> None:
        """Show upcoming steps as ``pending`` (the stepper draws them before they run)."""
        with self._lock:
            known = {s.step for s in self.job.steps}
            for n in names:
                if n not in known:
                    self.job.steps.append(Step(step=n))
            self._save()

    def set_session(self, session_id: str) -> None:
        with self._lock:
            self.job.session_id = session_id
            self._save()

    def set_result(self, **values: Any) -> None:
        with self._lock:
            self.job.result = {**(self.job.result or {}), **values}
            self._save()

    def emit(self, name: str, status: str, detail: str | None) -> None:
        try:
            self._publish(
                "demo.step",
                job_id=self.job.job_id,
                target=self.job.target,
                step=name,
                status=status,
                detail=detail,
            )
        except Exception as exc:  # the stream is best effort
            log.warning("demo.publish_failed", job=self.job.job_id, error=str(exc)[:200])

    def _save(self) -> None:
        try:
            self._persist(self.job)
        except Exception as exc:
            log.warning("demo.persist_failed", job=self.job.job_id, error=str(exc)[:200])
