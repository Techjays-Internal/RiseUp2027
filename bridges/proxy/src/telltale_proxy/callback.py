"""LiteLLM callback: one L0 OTLP span per model request through the proxy.

Registered in ``bridges/proxy/config.yaml`` as ``telltale_proxy.callback.proxy_handler_instance``.

Design (fail-open, off the request path):
- LiteLLM's hook only takes a small snapshot of the call and puts it on a bounded queue
  (``put_nowait``; dropped and counted when full). It never raises and never blocks.
- A daemon worker thread redacts content (``telltale_core.patterns``) and builds the span.
- The OTel ``BatchSpanProcessor`` exports from its own thread, so a slow or dead collector
  never delays the caller.

Span content: provider, request/response model, tokens incl. cache, latency (span duration),
status, ``telltale.capture.layer=L0``, ``telltale.event.type=llm_call``, the endpoint hint
from ``X-Telltale-Endpoint``, session from ``X-Session-Id``, parent from ``traceparent``,
redacted input/output, and ``telltale.replay=true`` when answers come from a cassette.
"""

from __future__ import annotations

import contextlib
import json
import queue
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import structlog
from litellm.integrations.custom_logger import CustomLogger
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter, SpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from telltale_core import schema
from telltale_proxy.redaction import redact_obj

log = structlog.get_logger(__name__)

SERVICE = "telltale-proxy"
REPLAY_MODES = frozenset({"replay", "script"})
_PROPAGATOR = TraceContextTextMapPropagator()


def _lower_headers(headers: Any) -> dict[str, str]:
    if not isinstance(headers, Mapping):
        return {}
    return {str(k).lower(): str(v) for k, v in headers.items()}


def request_headers(kwargs: Mapping[str, Any]) -> dict[str, str]:
    """Incoming client headers as LiteLLM's proxy passes them to callbacks."""
    params = kwargs.get("litellm_params") or {}
    psr = params.get("proxy_server_request") or {}
    headers = _lower_headers(psr.get("headers"))
    if not headers:
        headers = _lower_headers((params.get("metadata") or {}).get("headers"))
    return headers


def _epoch_ns(value: Any, fallback: Any = None) -> int | None:
    if isinstance(value, int | float) and value > 0:
        return int(value * 1e9)
    if isinstance(value, datetime):
        return int(value.timestamp() * 1e9)
    if fallback is not None:
        return _epoch_ns(fallback)
    return None


def _usage_cache(usage: Mapping[str, Any] | None) -> tuple[int, int]:
    if not isinstance(usage, Mapping):
        return 0, 0
    details = usage.get("prompt_tokens_details") or {}
    read = usage.get("cache_read_input_tokens") or details.get("cached_tokens") or 0
    write = usage.get("cache_creation_input_tokens") or details.get("cache_write_tokens") or 0
    return int(read or 0), int(write or 0)


def _without_timestamp(response: Any) -> Any:
    """Drop the per-request ``created`` stamp LiteLLM puts on responses, so replayed spans
    are identical across runs (timestamps live on the span itself)."""
    if isinstance(response, dict) and "created" in response:
        return {k: v for k, v in response.items() if k != "created"}
    return response


def snapshot(
    kwargs: Mapping[str, Any], response_obj: Any, start_time: Any, end_time: Any, ok: bool
) -> dict[str, Any]:
    """Cheap copy of what the span needs (runs on the request path: no redaction here)."""
    slo = kwargs.get("standard_logging_object") or {}
    meta = slo.get("metadata") or {}
    usage = meta.get("usage_object") or (slo.get("response") or {}).get("usage")
    error = kwargs.get("exception")
    return {
        "call_id": slo.get("litellm_call_id") or kwargs.get("litellm_call_id") or slo.get("id"),
        "ok": ok and slo.get("status", "success") == "success",
        "headers": request_headers(kwargs),
        "provider": slo.get("custom_llm_provider") or kwargs.get("custom_llm_provider"),
        "request_model": slo.get("model_group") or kwargs.get("model") or slo.get("model"),
        "response_model": (slo.get("response") or {}).get("model")
        if isinstance(slo.get("response"), dict)
        else None,
        "input_tokens": slo.get("prompt_tokens"),
        "output_tokens": slo.get("completion_tokens"),
        "cache": _usage_cache(usage),
        "start_ns": _epoch_ns(slo.get("startTime"), start_time),
        "end_ns": _epoch_ns(slo.get("endTime"), end_time),
        "messages": slo.get("messages") if slo else kwargs.get("messages"),
        "response": _without_timestamp(slo.get("response")),
        "error_str": slo.get("error_str") or (str(error) if error else None),
        "error_type": type(error).__name__ if error else None,
        "http_status": getattr(error, "status_code", None),
        "replayed": _replay_header(kwargs.get("response_headers")),
    }


def _replay_header(headers: Any) -> bool | None:
    """True/False from the upstream's ``x-telltale-replay`` header (LiteLLM may prefix it,
    e.g. ``llm_provider-x-telltale-replay``); None when LiteLLM gave no headers."""
    if not isinstance(headers, Mapping) or not headers:
        return None
    return any(
        str(k).lower().endswith("x-telltale-replay") and str(v).lower() == "true"
        for k, v in headers.items()
    )


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text, False
    return raw[:limit].decode("utf-8", "ignore"), True


class TelltaleCallback(CustomLogger):
    """Emits one L0 span per proxied model request; never raises into or delays LiteLLM."""

    def __init__(
        self,
        *,
        exporter: SpanExporter | None = None,
        processor: SpanProcessor | None = None,
        mode: str = "live",
        otlp_endpoint: str = "http://localhost:4318",
        payload_max_kb: int = 64,
        queue_size: int = 2048,
    ) -> None:
        super().__init__()
        self.mode = mode
        self.payload_limit = payload_max_kb * 1024
        self.dropped = 0
        self.emitted = 0
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._seen_lock = threading.Lock()
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=queue_size)
        self.provider = TracerProvider(resource=Resource.create({schema.SERVICE_NAME: SERVICE}))
        if processor is None:
            if exporter is None:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                    OTLPSpanExporter,
                )

                exporter = OTLPSpanExporter(
                    endpoint=otlp_endpoint.rstrip("/") + "/v1/traces", timeout=2
                )
            processor = BatchSpanProcessor(exporter)
        self.provider.add_span_processor(processor)
        self.tracer = self.provider.get_tracer("telltale.proxy")
        self._worker = threading.Thread(target=self._run, name="telltale-proxy-spans", daemon=True)
        self._worker.start()

    @classmethod
    def from_config(cls) -> TelltaleCallback:
        """Build from ``telltale_core.config``; falls back to defaults if config is broken."""
        try:
            from telltale_proxy.settings import proxy_settings

            s = proxy_settings()
            return cls(
                mode=s.mode,
                otlp_endpoint=s.otlp_endpoint,
                payload_max_kb=s.payload_max_kb,
                queue_size=s.queue_size,
            )
        except Exception as exc:  # fail open: the proxy must still serve traffic
            log.error("proxy.callback_config_failed", error=f"{type(exc).__name__}: {exc}")
            return cls()

    # --- LiteLLM hooks (request path: snapshot + enqueue only) ---------------------------
    def _enqueue(self, kwargs: Any, response_obj: Any, start: Any, end: Any, ok: bool) -> None:
        try:
            snap = snapshot(kwargs or {}, response_obj, start, end, ok)
            call_id = snap.get("call_id")
            if call_id:
                with self._seen_lock:
                    if call_id in self._seen:
                        return  # LiteLLM may report one call through two hooks
                    self._seen[call_id] = None
                    if len(self._seen) > 10_000:
                        self._seen.popitem(last=False)
            self._queue.put_nowait(snap)
        except queue.Full:
            self.dropped += 1
        except Exception as exc:
            log.warning("proxy.callback_snapshot_failed", error=type(exc).__name__)

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):  # noqa: ANN001
        self._enqueue(kwargs, response_obj, start_time, end_time, True)

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):  # noqa: ANN001
        self._enqueue(kwargs, response_obj, start_time, end_time, False)

    def log_success_event(self, kwargs, response_obj, start_time, end_time):  # noqa: ANN001
        self._enqueue(kwargs, response_obj, start_time, end_time, True)

    def log_failure_event(self, kwargs, response_obj, start_time, end_time):  # noqa: ANN001
        self._enqueue(kwargs, response_obj, start_time, end_time, False)

    # --- worker thread ---------------------------------------------------------------
    def _run(self) -> None:
        while True:
            snap = self._queue.get()
            try:
                if snap is None:
                    return
                self._emit(snap)
            except Exception as exc:
                log.warning("proxy.span_build_failed", error=type(exc).__name__)
            finally:
                self._queue.task_done()

    def _payload(self, value: Any, field: str) -> tuple[str | None, list[dict[str, str]], bool]:
        if value is None:
            return None, [], False
        redacted, found = redact_obj(value, path=f"$.{field}")
        text = redacted if isinstance(redacted, str) else json.dumps(redacted, default=str)
        text, truncated = _truncate(text, self.payload_limit)
        return text, found, truncated

    def _emit(self, snap: dict[str, Any]) -> None:
        headers = snap["headers"]
        ctx = _PROPAGATOR.extract(carrier=headers) if "traceparent" in headers else None
        model = snap.get("request_model") or "unknown"
        attrs: dict[str, Any] = {
            schema.GEN_AI_OPERATION_NAME: "chat",
            schema.TELLTALE_CAPTURE_LAYER: schema.CaptureLayer.L0.value,
            schema.TELLTALE_EVENT_TYPE: schema.EventType.LLM_CALL.value,
            schema.GEN_AI_REQUEST_MODEL: str(model),
        }
        if snap.get("provider"):
            attrs[schema.GEN_AI_PROVIDER_NAME] = str(snap["provider"])
        if snap.get("response_model"):
            attrs[schema.GEN_AI_RESPONSE_MODEL] = str(snap["response_model"])
        if snap.get("input_tokens") is not None:
            attrs[schema.GEN_AI_USAGE_INPUT_TOKENS] = int(snap["input_tokens"])
        if snap.get("output_tokens") is not None:
            attrs[schema.GEN_AI_USAGE_OUTPUT_TOKENS] = int(snap["output_tokens"])
        cache_read, cache_write = snap.get("cache") or (0, 0)
        attrs[schema.TELLTALE_USAGE_CACHE_READ] = cache_read
        attrs[schema.TELLTALE_USAGE_CACHE_WRITE] = cache_write
        endpoint = headers.get(schema.HEADER_ENDPOINT.lower())
        if endpoint:
            attrs[schema.TELLTALE_ENDPOINT_ID] = endpoint
        session = headers.get(schema.HEADER_SESSION.lower())
        if session:
            attrs[schema.GEN_AI_CONVERSATION_ID] = session
            attrs[schema.TELLTALE_SESSION_SOURCE] = "header.x-session-id"
        replayed = snap.get("replayed")
        if replayed is None:  # no upstream headers (e.g. failures): fall back to start-up mode
            replayed = self.mode in REPLAY_MODES
        if replayed:
            attrs[schema.TELLTALE_REPLAY] = True
        redactions: list[dict[str, str]] = []
        truncated = False
        for field, attr, value in (
            ("input", schema.TELLTALE_INPUT, snap.get("messages")),
            ("output", schema.TELLTALE_OUTPUT, snap.get("response")),
        ):
            text, found, cut = self._payload(value, field)
            if text is not None:
                attrs[attr] = text
            redactions += found
            truncated = truncated or cut
        if redactions:
            attrs[schema.TELLTALE_REDACTIONS] = json.dumps(redactions)
        if truncated:
            attrs[schema.TELLTALE_TRUNCATED] = True
        if not snap["ok"]:
            if snap.get("error_type"):
                attrs["error.type"] = snap["error_type"]
            if snap.get("http_status"):
                attrs["http.response.status_code"] = int(snap["http_status"])
        start = snap.get("start_ns") or time.time_ns()
        end = snap.get("end_ns") or start
        span = self.tracer.start_span(
            f"chat {model}", context=ctx, kind=SpanKind.CLIENT, attributes=attrs, start_time=start
        )
        if snap["ok"]:
            span.set_status(Status(StatusCode.OK))
        else:
            error_text, _, _ = self._payload(snap.get("error_str") or "error", "error")
            span.set_status(Status(StatusCode.ERROR, (error_text or "")[:500]))
        span.end(end_time=max(end, start))
        self.emitted += 1

    # --- lifecycle -------------------------------------------------------------------
    def flush(self, timeout_s: float = 5.0) -> bool:
        """Wait until queued calls are turned into spans and exported (tests, shutdown)."""
        deadline = time.monotonic() + timeout_s
        while self._queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.005)
        remaining = max(0.0, deadline - time.monotonic())
        return self.provider.force_flush(int(remaining * 1000)) and not self._queue.unfinished_tasks

    def shutdown(self) -> None:
        with contextlib.suppress(queue.Full):
            self._queue.put_nowait(None)
        self.provider.shutdown()


class _LazyHandler:
    """Built on first use so importing this module never fails or starts threads early."""

    _instance: TelltaleCallback | None = None


def _build() -> TelltaleCallback:
    if _LazyHandler._instance is None:
        _LazyHandler._instance = TelltaleCallback.from_config()
    return _LazyHandler._instance


def __getattr__(name: str) -> Any:
    if name == "proxy_handler_instance":
        return _build()
    raise AttributeError(name)
