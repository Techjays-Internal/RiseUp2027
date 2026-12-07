"""Telltale capture SDK: the module that runs inside the target agent.

    import telltale
    telltale.init(service="support-agent")          # auto-instrument known SDKs

    @telltale.capture(endpoint="ep_7f3a91", kind="tool")
    def search_orders(customer_id: str): ...

    with telltale.session("t-1"):
        run_agent()

Fail-open: ``init()`` never raises, export never blocks the host, and decorators re-raise only
the wrapped function's own exceptions. ``TELLTALE_ENABLED=false`` turns everything into no-ops.
"""

from __future__ import annotations

import atexit
import contextlib
import os
import sys
from pathlib import Path
from typing import Any

from telltale import _session, _state
from telltale._capture import SpanHandle, capture, register_parser, span
from telltale._log import log, log_once
from telltale._session import SessionMiddleware, child_env, framework_session, session
from telltale._settings import kill_switch_off

__version__ = "0.1.0"

__all__ = [
    "SessionMiddleware",
    "SpanHandle",
    "capture",
    "child_env",
    "current_session",
    "dropped_spans",
    "flush",
    "framework_session",
    "init",
    "register_parser",
    "session",
    "shutdown",
    "span",
    "status",
]


def init(
    service: str | None = None,
    session_from: str | None = None,
    manifest: str | os.PathLike[str] | None = "telltale.yaml",
    endpoint: str | None = None,
    *,
    exporter: Any = None,
    config: Any = None,
) -> bool:
    """Start capturing. Returns True when Telltale is active, False when disabled.

    ``service``: ``service.name`` (default: the manifest's ``repo``, else the script name).
    ``session_from``: expected session source (default: manifest ``session.source``).
    ``manifest``: path to ``telltale.yaml`` (missing file → every auto span ``unfitted``).
    ``endpoint``: OTLP/HTTP collector base URL (default ``OTEL_EXPORTER_OTLP_ENDPOINT``,
    then ``collector.otlp_http`` from config). ``exporter``: a span exporter to use instead
    (tests, embedding). ``config``: a ``telltale_core.config.Settings`` to use instead of
    loading one. Never raises; a second call is a no-op.
    """
    try:
        return _init(service, session_from, manifest, endpoint, exporter, config)
    except Exception as exc:
        log_once("error", "init", "telltale.init failed; Telltale disabled", error=repr(exc))
        _teardown()
        return False


def _init(
    service: str | None,
    session_from: str | None,
    manifest_path: str | os.PathLike[str] | None,
    endpoint: str | None,
    exporter: Any,
    config: Any,
) -> bool:
    if kill_switch_off():
        log.debug("telltale disabled by TELLTALE_ENABLED")
        return False
    if _state.runtime is not None:
        log.debug("telltale.init called again; ignored")
        return _state.active

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider

    from telltale import _dedup, _headers, _instrument
    from telltale._endpoint import EndpointTagger
    from telltale._export import BoundedExportProcessor
    from telltale._processors import DedupProcessor, EndpointProcessor, SessionProcessor
    from telltale._redact import build_transform
    from telltale._settings import resolve
    from telltale_core.manifest import ManifestError, load_manifest

    # manifest first: a corrupt manifest disables the SDK (M01-T01-B3)
    manifest = None
    repo_root = Path.cwd()
    if manifest_path is not None:
        mpath = Path(manifest_path)
        if mpath.is_file():
            try:
                manifest = load_manifest(mpath)
            except ManifestError as exc:
                log_once(
                    "error",
                    "manifest",
                    "telltale: invalid manifest; Telltale disabled",
                    error=str(exc),
                )
                return False
            repo_root = mpath.resolve().parent

    service_name = service or (manifest.repo if manifest else None) or _script_name()
    settings = resolve(service_name, endpoint, config)
    if not settings.enabled:
        log.debug("telltale disabled by config (sdk.enabled=false)")
        return False

    _session.configure(settings.env_session)
    session_source = session_from or (
        manifest.session.source if manifest and manifest.session else None
    )
    if _instrument.installed("langgraph"):
        _session.install_langgraph_hook()

    tagger = EndpointTagger(repo_root, manifest)
    transform = build_transform(
        max_bytes=settings.payload_max_bytes,
        capture_content=settings.capture_content,
        commit=settings.commit,
        layer_for_scope=_instrument.layer_for_scope,
        endpoint_kind=tagger.kind_of,
    )
    export_proc = BoundedExportProcessor(
        exporter if exporter is not None else _make_exporter(settings),
        transform,
        max_queue=settings.queue_size,
        flush_timeout_s=settings.flush_timeout_s,
    )

    existing = trace.get_tracer_provider()
    if isinstance(existing, TracerProvider):  # host already runs OTel: join its provider
        provider, owns = existing, False
    else:
        provider = TracerProvider(
            resource=Resource.create({"service.name": service_name}), shutdown_on_exit=False
        )
        owns = True
    provider.add_span_processor(SessionProcessor())
    provider.add_span_processor(DedupProcessor(_instrument.layer_for_scope))
    provider.add_span_processor(EndpointProcessor(tagger))
    provider.add_span_processor(export_proc)
    if owns:
        trace.set_tracer_provider(provider)

    rt = _state.Runtime(
        settings=settings,
        provider=provider,
        exporter_processor=export_proc,
        tagger=tagger,
        manifest=manifest,
        tracer=provider.get_tracer(_state.TRACER_NAME, __version__),
        session_source=session_source,
        owns_provider=owns,
    )
    rt.context_token = _attach_parent_from_env()
    _state.runtime = rt
    _state.active = True

    rt.instrumentors = _instrument.enable(provider)
    if any(lib in rt.instrumentors for lib in ("openai", "anthropic", "litellm", "mistralai")):
        _headers.install()
    if rt.instrumentors.get("langchain_core") == "enabled":
        _dedup.install_langchain()
    atexit.register(shutdown)
    log.debug("telltale initialised", service=service_name, instrumentors=rt.instrumentors)
    return True


def _script_name() -> str:
    try:
        name = Path(sys.argv[0]).stem if sys.argv and sys.argv[0] else ""
    except Exception:
        name = ""
    return name or "telltale-agent"


def _make_exporter(settings: Any) -> Any:
    kind = settings.exporter
    if kind == "file":
        from telltale._export import FileSpanExporter

        return FileSpanExporter(settings.export_path)
    if kind == "console":
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter

        return ConsoleSpanExporter(out=sys.stderr)
    if kind == "none":
        from telltale._export import NullExporter

        return NullExporter()
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    return OTLPSpanExporter(endpoint=settings.traces_endpoint)


def _attach_parent_from_env() -> Any:
    """Continue the parent's trace when started via ``child_env()`` (``traceparent``)."""
    tp = os.environ.get("traceparent")  # noqa: SIM112 (W3C name, lower case)
    if not tp:
        return None
    try:
        from opentelemetry import context
        from opentelemetry.propagate import extract

        carrier = {"traceparent": tp}
        state = os.environ.get("tracestate")  # noqa: SIM112
        if state:
            carrier["tracestate"] = state
        return context.attach(extract(carrier))
    except Exception:
        return None


def _teardown() -> None:
    try:
        from telltale import _dedup, _headers, _instrument

        _instrument.disable_all()
        _headers.uninstall()
        _dedup.uninstall()
        _session.uninstall_hooks()
    except Exception:
        pass
    rt = _state.runtime
    _state.active = False
    _state.runtime = None
    if rt is not None:
        with contextlib.suppress(Exception):
            rt.exporter_processor.shutdown()


def shutdown() -> None:
    """Flush (bounded by ``sdk.flush_timeout_s``) and stop capturing. Safe to call twice."""
    with contextlib.suppress(Exception):
        atexit.unregister(shutdown)
    _teardown()


def flush(timeout_s: float = 5.0) -> bool:
    """Export everything queued so far; True when the queue drained within the timeout."""
    rt = _state.runtime
    if rt is None:
        return True
    try:
        return rt.exporter_processor.force_flush(int(timeout_s * 1000))
    except Exception:
        return False


def dropped_spans() -> int:
    """Spans dropped so far (queue full or export failed)."""
    rt = _state.runtime
    return rt.exporter_processor.dropped if rt is not None else 0


def current_session() -> tuple[str, str]:
    """``(session_id, source)`` a span started now would carry."""
    return _session.current()


def status() -> dict[str, Any]:
    """Diagnostics: active flag, service, exporter, instrumentors, drop/export counters."""
    rt = _state.runtime
    if rt is None:
        return {"active": False}
    return {
        "active": _state.active,
        "service": rt.settings.service,
        "exporter": type(rt.exporter_processor.exporter).__name__,
        "endpoint": rt.settings.traces_endpoint,
        "instrumentors": dict(rt.instrumentors),
        "session_source": rt.session_source,
        "exported": rt.exporter_processor.exported,
        "dropped": rt.exporter_processor.dropped,
        "manifest_endpoints": len(rt.manifest.endpoints) if rt.manifest else 0,
    }
