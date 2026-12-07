"""Everything one server process owns (DECISIONS.md M09-Q1): storage, queue, ingest, engine,
workers, event bus, background loops. Built from ``core.config`` only."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from typing import Any

import structlog

from telltale_core.config import Settings
from telltale_sensors.engine import Engine
from telltale_sensors.registry import Registry
from telltale_server.api.views import Views, finding_view
from telltale_server.app.events import EventBus
from telltale_server.ingest.service import IngestService
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.factory import create_storage
from telltale_server.storage.queue import AsyncioSpanQueue, PendingSweeper
from telltale_server.storage.retention import retention_loop
from telltale_server.worker.pipeline import Pipeline
from telltale_server.worker.sink import FindingChange, StorageFindingSink, StorageHistory

log = structlog.get_logger(__name__)


def default_decide_client(settings: Settings) -> Any:
    """The M05 ``DecideClient`` (falls back to rules when the service is down)."""
    try:
        from telltale_models.client import DecideClient
    except Exception as exc:  # models package missing: model sensors use their own fallback
        log.warning("decide_client_unavailable", error=str(exc))
        return None
    return DecideClient(settings.models.decision)


@dataclass
class Runtime:
    settings: Settings
    storage: DuckDBStorage
    queue: AsyncioSpanQueue
    ingest: IngestService
    engine: Engine
    sink: StorageFindingSink
    history: StorageHistory
    bus: EventBus
    pipeline: Pipeline
    views: Views
    decide: Any = None
    tasks: list[asyncio.Task[Any]] = field(default_factory=list)
    background: set[asyncio.Task[Any]] = field(default_factory=set)
    owns_decide: bool = True
    loop: asyncio.AbstractEventLoop | None = None

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        storage: DuckDBStorage | None = None,
        registry: Registry | None = None,
        decide: Any = None,
        sensors_config: Any = None,
    ) -> Runtime:
        storage = storage or create_storage(settings)
        queue = AsyncioSpanQueue.from_settings(settings)
        ingest = IngestService(storage, queue, settings)
        sink = StorageFindingSink(storage)
        history = StorageHistory(storage)
        engine = Engine(registry=registry, config=sensors_config, history=history, sink=sink)
        owns = decide is None
        decide = decide if decide is not None else default_decide_client(settings)
        bus = EventBus(
            history=settings.server.sse_history, client_buffer=settings.server.sse_client_buffer
        )
        rt = cls(
            settings=settings,
            storage=storage,
            queue=queue,
            ingest=ingest,
            engine=engine,
            sink=sink,
            history=history,
            bus=bus,
            pipeline=None,  # type: ignore[arg-type]  # set below (needs rt.publish_changes)
            views=Views(storage),
            decide=decide,
            owns_decide=owns,
        )
        rt.pipeline = Pipeline(
            storage,
            queue,
            engine,
            sink,
            history=history,
            decide=decide,
            workers=settings.server.workers,
            batch=settings.server.worker_batch,
            on_change=rt.publish_changes,
        )
        return rt

    # --- events --------------------------------------------------------------------------

    def publish_changes(self, changes: list[FindingChange]) -> None:
        for c in changes:
            view = finding_view(c.finding, c.endpoint_name, c.model_version, c.fallback)
            self.bus.publish(c.kind, finding=view)

    def publish_threadsafe(self, type_: str, **payload: Any) -> None:
        """Publish a stream event from any thread (e.g. a demo job running in a worker
        thread, M13); the bus itself is used from the event loop thread only."""
        if self.loop is None or self.loop.is_closed():
            return
        self.loop.call_soon_threadsafe(lambda: self.bus.publish(type_, **payload))

    def spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        """Run a background job (scans) and keep a reference until it finishes."""
        task = asyncio.create_task(coro, name=name)
        self.background.add(task)
        task.add_done_callback(self.background.discard)
        return task

    # --- lifecycle -----------------------------------------------------------------------

    async def start(self) -> None:
        s = self.settings
        self.loop = asyncio.get_running_loop()
        await self.pipeline.recover(s.server.recovery_window_s)
        sweeper = PendingSweeper(self.storage, self.queue)
        self.tasks = [
            asyncio.create_task(sweeper.run(s.queue.sweep_interval_s), name="telltale-sweeper"),
            asyncio.create_task(
                retention_loop(self.storage, s.server.retention_interval_s),
                name="telltale-retention",
            ),
        ]
        await self.pipeline.start()
        log.info(
            "server.started",
            workers=s.server.workers,
            sensors=sorted(self.engine.sensors),
            storage=s.storage.url,
        )

    async def stop(self) -> None:
        self.bus.close()
        for task in [*self.tasks, *self.background]:
            task.cancel()
        for task in [*self.tasks, *self.background]:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self.tasks.clear()
        await self.pipeline.stop()
        self.engine.close()
        if self.owns_decide and self.decide is not None:
            with contextlib.suppress(Exception):
                self.decide.close()
        self.storage.close()
        log.info("server.stopped")
