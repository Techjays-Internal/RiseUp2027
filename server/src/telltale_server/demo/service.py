"""Wire the demo orchestrator into a running server (M13).

``build_orchestrator(rt)`` makes the orchestrator for one server runtime: the targets registry
from ``demo.targets_file``, real ``DemoActions`` (or a test factory), the runtime's storage
and ingest, and ``demo.step`` events published on the SSE bus from job threads.

It also attaches M08's ``TargetedScanner`` to the server's ingest for every instrumented demo
target (DECISIONS.md "M08 merge" follow-up): an unfitted call seen at runtime in that
target's repo starts a targeted scan of the sandbox copy (or records a provisional runtime
endpoint for calls made outside the repo's code).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog

from telltale_server.demo.orchestrator import Actions, DemoOrchestrator
from telltale_server.scenarios.targets import Registry, Target, load_registry

log = structlog.get_logger(__name__)


class TargetedDispatch:
    """One ingest subscription; unfitted events go to the targeted scanner of their repo."""

    def __init__(self, rt: Any) -> None:
        self.rt = rt
        self.scanners: dict[str, Any] = {}
        self._subscribed = False
        self._lock = threading.Lock()

    def attach(self, repo: Path, repo_id: str) -> Any:
        from telltale_scanner.diff.targeted import TargetedScanner

        settings = self.rt.settings.model_copy(deep=True)
        settings.models = settings.models.model_copy(update={"scanner": None})
        settings.compute = settings.compute.model_copy(update={"runtime": "local"})
        settings.scanner = settings.scanner.model_copy(
            update={"work_dir": str(repo.parent / "scanner")}
        )
        from telltale_scanner.harness.confirm import AutoConfirm

        scanner = TargetedScanner(
            repo,
            settings=settings,
            storage=self.rt.storage,
            repo_id=repo_id,
            # H03: the demo's sandbox copy; the targeted commit is auto-confirmed and says so
            confirm=AutoConfirm("demo: targeted patch auto-confirmed (sandbox copy)"),
        )
        with self._lock:
            self.scanners[repo_id] = scanner
            if not self._subscribed:
                self.rt.ingest.subscribe(self.on_unfitted)
                self._subscribed = True
        return scanner

    def on_unfitted(self, event: Any) -> None:
        scanner = self.scanners.get(getattr(event, "repo_id", None) or "")
        if scanner is not None:
            scanner.on_unfitted(event)

    def clear(self) -> None:
        with self._lock:
            self.scanners.clear()


def registry_for(settings: Any) -> Registry:
    path = settings.demo.targets_file
    return load_registry(path) if path else load_registry()


def build_orchestrator(
    rt: Any, *, actions_factory: Callable[[Any], Actions] | None = None
) -> DemoOrchestrator:
    settings = rt.settings
    registry = registry_for(settings)
    dispatch = TargetedDispatch(rt)
    rt.demo_targeted = dispatch
    if actions_factory is not None:
        actions = actions_factory(rt)
    else:
        from telltale_server.demo.actions import DemoActions

        def instrumented(target: Target, repo: Path, repo_id: str) -> None:
            dispatch.attach(repo, repo_id)

        actions = DemoActions(
            settings,
            storage=rt.storage,
            registry=registry,
            ingest=rt.ingest,
            queue=rt.queue,
            loop=rt.loop,
            on_instrumented=instrumented,
            on_reset=dispatch.clear,
        )
    return DemoOrchestrator(
        registry,
        actions,
        storage=rt.storage,
        publish=rt.publish_threadsafe,
        order=list(settings.demo.order),
    )
