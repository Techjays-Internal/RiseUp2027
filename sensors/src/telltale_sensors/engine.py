"""The sensor engine: profile lookup → point sensors → flow sensors → decision sensors →
readings → grouping → findings (LLD "Sensor engine", run order per span).

Works purely on ``SensorContext`` objects, so it runs on fixtures without storage. Fail-open:
``process`` never raises; a sensor that raises or times out yields a ``sensor_error`` reading
and the other sensors still run.
"""

from __future__ import annotations

import concurrent.futures as cf
import threading
from collections.abc import Iterable, Sequence

import structlog

from telltale_core.manifest import Manifest, default_profile_for_event, flow_sensors_for_event
from telltale_core.models import SEVERITY_RANK, Evidence, Reading, SensorContext, Severity
from telltale_core.patterns import redact
from telltale_sensors.base import ENGINE_ORDER, KIND_ORDER, Sensor, SensorServices, attaches
from telltale_sensors.config import SensorsConfig, load_sensor_config
from telltale_sensors.grouping import GroupedFinding, Grouper
from telltale_sensors.history import HistoryProvider, NoHistory
from telltale_sensors.registry import Registry
from telltale_sensors.session import SessionStats
from telltale_sensors.sinks import FindingSink, InMemoryFindingSink
from telltale_sensors.spans import endpoint_name, short_hash, tool_of
from telltale_sensors.text import inputs_from

SENSOR_ERROR = "sensor_error"

log = structlog.get_logger("telltale.sensors.engine")


class Engine:
    def __init__(
        self,
        *,
        registry: Registry | None = None,
        config: SensorsConfig | None = None,
        history: HistoryProvider | None = None,
        sink: FindingSink | None = None,
        manifest: Manifest | None = None,
        repo_root: str | None = None,
        session_stats: SessionStats | None = None,
    ) -> None:
        self.config = config or load_sensor_config()
        self.registry = registry if registry is not None else Registry.discover()
        self.sink: FindingSink = sink if sink is not None else InMemoryFindingSink()
        self.session_stats = session_stats or SessionStats()
        polling = set(manifest.polling_tools) if manifest else set()
        self.services = SensorServices(
            config=self.config,
            history=history or NoHistory(),
            session_stats=self.session_stats,
            polling_tools=frozenset(polling),
            repo_root=repo_root,
        )
        self.sensors: dict[str, Sensor] = self.registry.build(self.services)
        self.grouper = Grouper()
        self._executor_lock = threading.Lock()
        self._executor = self._new_executor()
        self._min_rank = SEVERITY_RANK[Severity(self.config.engine.min_finding_severity)]

    # --- lifecycle --------------------------------------------------------------------

    def _new_executor(self) -> cf.ThreadPoolExecutor:
        return cf.ThreadPoolExecutor(
            max_workers=self.config.engine.max_workers, thread_name_prefix="telltale-sensor"
        )

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # --- profile ----------------------------------------------------------------------

    def profile(self, ctx: SensorContext) -> list[str]:
        """Sensor names for this span: the endpoint's profile, else the event-type default."""
        if ctx.endpoint is not None and ctx.endpoint.sensor_profile:
            # an endpoint's profile is authoritative (M04-T02-G1); add loop_detector there
            # through the manifest's sensor_profile
            return list(ctx.endpoint.sensor_profile)
        names = default_profile_for_event(ctx.span.event_type)
        if self.config.engine.flow_on_actions:  # H02 (L2): loop detector on shell / file reads
            names += [n for n in flow_sensors_for_event(ctx.span.event_type) if n not in names]
        return names

    def sensors_for(self, ctx: SensorContext) -> list[Sensor]:
        """Sensors that will run, in run order (point → flow → correlation; decision last)."""
        chosen = []
        for name in self.profile(ctx):
            sensor = self.sensors.get(name)
            if sensor is None or not self.config.enabled(name):
                continue
            if attaches(sensor, ctx.span.event_type):
                chosen.append(sensor)

        return sorted(
            chosen,
            key=lambda s: (
                KIND_ORDER.get(getattr(s, "kind", "point"), 9),
                ENGINE_ORDER.get(getattr(s, "engine", "rule"), 9),
            ),
        )

    # --- run --------------------------------------------------------------------------

    def process(self, ctx: SensorContext) -> list[Reading]:
        """Run the span's sensor profile; write readings and update findings. Never raises."""
        try:
            return self._process(ctx)
        except Exception as exc:  # fail-open: the engine itself must never break the caller
            log.error("engine_process_failed", span_id=ctx.span.span_id, error=repr(exc))
            return []

    def process_many(self, contexts: Iterable[SensorContext]) -> list[Reading]:
        out: list[Reading] = []
        for ctx in contexts:
            out.extend(self.process(ctx))
        return out

    def _process(self, ctx: SensorContext) -> list[Reading]:
        window = self.config.engine.window
        if len(ctx.recent_spans) > window:
            ctx = ctx.model_copy(update={"recent_spans": ctx.recent_spans[-window:]})
        self.session_stats.observe(ctx.span, ctx.payload)
        readings: list[Reading] = []
        chosen = self.sensors_for(ctx)
        for sensor in chosen:
            for i, reading in enumerate(self._run_sensor(sensor, ctx)):
                readings.append(self._fill(reading, sensor, ctx, i))
        for sensor in self.linkers_for(ctx, chosen):
            for i, reading in enumerate(self._run_sensor(sensor, ctx, method="link")):
                readings.append(self._fill(reading, sensor, ctx, i))
        if readings:
            self.sink.write_readings(readings)
            self._group(readings, ctx)
        return readings

    def linkers_for(self, ctx: SensorContext, chosen: list[Sensor]) -> list[Sensor]:
        """Correlation sensors that must see this span to link earlier findings to it, even
        though the endpoint's profile doesn't run them: sensors with a ``link(ctx)`` method
        whose ``link_on`` event types include this span's (e.g. prompt injection → the outlet
        the agent used after reading injected content, D-02). Linking never judges content."""
        out = []
        for name, sensor in self.sensors.items():
            if sensor in chosen or not self.config.enabled(name):
                continue
            if callable(getattr(sensor, "link", None)) and ctx.span.event_type in getattr(
                sensor, "link_on", ()
            ):
                out.append(sensor)
        return out

    def _run_sensor(
        self, sensor: Sensor, ctx: SensorContext, method: str = "read"
    ) -> list[Reading]:
        name = getattr(sensor, "name", type(sensor).__name__)
        settings = self.config.sensor(name)
        timeout = settings.timeout_s or self.config.engine.sensor_timeout_s
        with self._executor_lock:
            executor = self._executor
        try:
            future = executor.submit(getattr(sensor, method), ctx)
        except RuntimeError:  # executor was shut down
            return [self._error_reading(f"engine executor unavailable for {name}")]
        try:
            result = future.result(timeout=timeout)
        except cf.TimeoutError:
            future.cancel()
            # The worker thread can't be killed; abandon this executor so a hung sensor
            # can't starve the others, and start a fresh one.
            with self._executor_lock:
                if self._executor is executor:
                    self._executor = self._new_executor()
            executor.shutdown(wait=False)
            log.warning("sensor_timeout", sensor=name, span_id=ctx.span.span_id, timeout=timeout)
            return [self._error_reading(f"timeout after {timeout:g}s")]
        except Exception as exc:
            log.warning(
                "sensor_failed", sensor=name, span_id=ctx.span.span_id, error=type(exc).__name__
            )
            return [self._error_reading(f"{type(exc).__name__}: {exc}")]
        if not isinstance(result, list | tuple) or not all(isinstance(r, Reading) for r in result):
            log.warning("sensor_bad_result", sensor=name, span_id=ctx.span.span_id)
            return [self._error_reading("read() must return a list of Reading")]
        return list(result)

    @staticmethod
    def _error_reading(message: str) -> Reading:
        text = redact(message[:300]).text
        return Reading(
            label=SENSOR_ERROR,
            severity=Severity.INFO,
            confidence=1.0,
            evidence=Evidence(field="sensor", start=0, end=0, excerpt=text),
        )

    def _fill(self, reading: Reading, sensor: Sensor, ctx: SensorContext, index: int) -> Reading:
        span = ctx.span
        name = getattr(sensor, "name", type(sensor).__name__)
        reading_id = f"rd_{short_hash(span.span_id, name, reading.label, index)}"
        return reading.model_copy(
            update={
                "reading_id": reading.reading_id or reading_id,
                "span_id": span.span_id,
                "session_id": span.session_id,
                "endpoint_id": reading.endpoint_id or span.endpoint_id,
                "sensor": name,
                "sensor_version": getattr(sensor, "version", None),
                "created_at": reading.created_at or span.started_at,
            }
        )

    def _group(self, readings: Sequence[Reading], ctx: SensorContext) -> None:
        name = endpoint_name(ctx)
        step = self.session_stats.step_of(ctx.span)
        tool = tool_of(ctx.span)
        for reading in readings:
            if reading.label == SENSOR_ERROR:
                continue
            if SEVERITY_RANK[Severity(reading.severity)] < self._min_rank:
                continue
            grouped = self.grouper.add(
                reading,
                endpoint_name=name,
                text_inputs=inputs_from(
                    reading,
                    sensor=reading.sensor or "?",
                    endpoint_name=name,
                    session_id=ctx.span.session_id,
                    step=step,
                    event_type=ctx.span.event_type,
                    tool=tool,
                ),
                tool=tool,
                at=ctx.span.started_at,
            )
            self.sink.upsert_finding(grouped)

    # --- results ----------------------------------------------------------------------

    def findings(self, session_id: str | None = None) -> list[GroupedFinding]:
        """Ranked findings so far (severity, confidence, recency)."""
        return self.grouper.findings(session_id)
