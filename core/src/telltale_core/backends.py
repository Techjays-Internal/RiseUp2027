"""Backend interfaces. Components use storage, queue and compute only through these.

Demo implementations live in their owning modules: DuckDB storage (M03), asyncio queue
(M03/M09), Docker compute runtime (M12/M13). Production backends (Postgres, ClickHouse,
Redis/Kafka, Kubernetes) plug in behind the same protocols later; in this build they are
stubs rejected at config load (``telltale_core.config.ensure_implemented``).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from pydantic import Field

from telltale_core.models import (
    EndpointRecord,
    Finding,
    PayloadRecord,
    Reading,
    ScanReport,
    SessionRecord,
    SpanRecord,
    _Model,
)


@runtime_checkable
class StorageBackend(Protocol):
    """Single-writer store for scans, endpoints, sessions, spans, payloads, readings, findings."""

    def open(self) -> None: ...
    def close(self) -> None: ...
    def upsert_session(self, session: SessionRecord) -> None: ...
    def insert_span(self, span: SpanRecord) -> bool:
        """Insert a span; return False if the span ID already exists (idempotent ingest)."""
        ...

    def upsert_payload(self, payload: PayloadRecord) -> None: ...
    def insert_reading(self, reading: Reading) -> None: ...
    def upsert_finding(self, finding: Finding) -> Finding: ...
    def upsert_endpoint(self, endpoint: EndpointRecord) -> None: ...
    def record_rename(
        self,
        endpoint_id: str,
        old_name: str | None,
        new_name: str,
        source: str,
        commit_sha: str | None,
    ) -> None: ...
    def insert_scan(self, report: ScanReport) -> None: ...
    def get_span(self, span_id: str) -> SpanRecord | None: ...
    def get_payload(self, payload_hash: str) -> PayloadRecord | None: ...
    def recent_session_spans(self, session_id: str, limit: int = 50) -> Sequence[SpanRecord]: ...
    def get_endpoint(self, endpoint_id: str) -> EndpointRecord | None: ...


@runtime_checkable
class QueueBackend(Protocol):
    """At-least-once queue of span IDs for the sensor worker."""

    async def put(self, span_id: str) -> bool:
        """Enqueue; return False if the queue is full (caller marks the span sensing_pending)."""
        ...

    async def get(self) -> str: ...
    async def ack(self, span_id: str) -> None: ...
    def size(self) -> int: ...


class SandboxSpec(_Model):
    """What to run in a sandbox (demo targets, scanner verify runs)."""

    name: str
    image: str
    command: list[str]
    env: dict[str, str] = Field(default_factory=dict)
    workdir: str | None = None
    mounts: dict[str, str] = Field(default_factory=dict, description="host path -> container path")
    network: str | None = None
    cpus: float | None = None
    memory_mb: int | None = None
    timeout_s: int | None = None
    # Additive (M12): service sandboxes (proxy, mocks) need aliases, a second network and a
    # published port; a container path ending in ``:ro`` in ``mounts`` is mounted read-only.
    network_aliases: list[str] = Field(default_factory=list)
    extra_networks: list[str] = Field(
        default_factory=list, description="More networks to attach after start"
    )
    ports: dict[int, int] = Field(
        default_factory=dict, description="container port -> host port on 127.0.0.1 (0 = any)"
    )
    user: str | None = None
    labels: dict[str, str] = Field(default_factory=dict)


class SandboxResult(_Model):
    exit_code: int | None
    timed_out: bool = False
    oom_killed: bool = False
    logs_tail: str = ""


@runtime_checkable
class ComputeRuntime(Protocol):
    """Where sandboxes and jobs run (Docker in the demo, local for dev, Kubernetes later)."""

    def start(self, spec: SandboxSpec) -> str:
        """Start a sandbox and return its handle."""
        ...

    def exec(
        self, handle: str, command: Sequence[str], env: Mapping[str, str] | None = None
    ) -> SandboxResult: ...
    def logs(self, handle: str) -> AsyncIterator[str]: ...
    def wait(self, handle: str, timeout_s: int | None = None) -> SandboxResult: ...
    def stop(self, handle: str) -> None: ...
    def cleanup(self, handles: Iterable[str] | None = None) -> None: ...


def describe(obj: Any) -> str:
    """Which interfaces an object satisfies (for diagnostics)."""
    names = [
        p.__name__ for p in (StorageBackend, QueueBackend, ComputeRuntime) if isinstance(obj, p)
    ]
    return ", ".join(names) or "none"
