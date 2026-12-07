"""Optional: send ADK's OpenTelemetry spans to Langfuse. Off by default.

Forkcast's own per-step trace (forkcast.trace, JSON lines) is always written and stays the record
the evals and docs use. This adds a second, optional view for when a dashboard helps (Week 3's
judge and scoring work): ADK already emits a span for every agent run, model call and tool call,
and Langfuse accepts OpenTelemetry. To turn it on, set in the environment or the key file:

    FORKCAST_TRACE_EXPORT=langfuse
    LANGFUSE_PUBLIC_KEY=pk-lf-...
    LANGFUSE_SECRET_KEY=sk-lf-...
    LANGFUSE_HOST=http://localhost:3000     # a self-hosted Langfuse keeps the data on your machine

and install the exporter once: `uv sync --extra langfuse`. Without all of that it stays off, with
a warning when it was asked for but cannot start; it never stops the app.

Privacy: prompt and reply text stays out of the spans (ADK replaces it with "<elided>") unless
FORKCAST_LOG_TRANSCRIPTS=1, the same switch as the logs. Tool arguments and token counts still go,
so point it only at a Langfuse you control.
"""

import base64
import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

EXPORT_VAR = "FORKCAST_TRACE_EXPORT"
# ADK's two switches for putting prompt and reply text into spans; the first defaults on.
CONTENT_VARS = ("ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS", "OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT")
_LANGFUSE_VARS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST")


@dataclass(frozen=True)
class LangfuseTarget:
    host: str
    endpoint: str
    headers: dict = field(repr=False)  # holds the secret key: never logged


def langfuse_target(env: Mapping[str, str]) -> LangfuseTarget | str:
    """Langfuse's OTLP traces endpoint and its Basic auth header, or what is missing."""
    missing = [k for k in _LANGFUSE_VARS if not (env.get(k) or "").strip()]
    if missing:
        return f"it needs {', '.join(missing)}"
    host = env["LANGFUSE_HOST"].strip().rstrip("/")
    token = base64.b64encode(f"{env['LANGFUSE_PUBLIC_KEY']}:{env['LANGFUSE_SECRET_KEY']}".encode()).decode()
    return LangfuseTarget(host, f"{host}/api/public/otel/v1/traces", {"Authorization": f"Basic {token}"})


def _otlp_exporter(target: LangfuseTarget):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    return OTLPSpanExporter(endpoint=target.endpoint, headers=target.headers)


def configure_export(
    env: Mapping[str, str] | None = None,
    *,
    make_exporter: Callable[[LangfuseTarget], object] | None = None,
    set_provider: Callable[[object], None] | None = None,
) -> str | None:
    """Turn on the Langfuse exporter if FORKCAST_TRACE_EXPORT asks for it. Returns what was turned
    on ("Langfuse at <host>"), or None when it stays off."""
    env = os.environ if env is None else env
    choice = (env.get(EXPORT_VAR) or "").strip().lower()
    if choice in ("", "off", "none", "0", "false"):
        return None
    if choice != "langfuse":
        log.warning(
            "%s=%s is not an exporter Forkcast knows (only langfuse); trace export stays off",
            EXPORT_VAR,
            choice,
        )
        return None
    target = langfuse_target(env)
    if isinstance(target, str):
        log.warning("Trace export to Langfuse stays off: %s", target)
        return None
    if make_exporter is None:
        try:
            import opentelemetry.exporter.otlp.proto.http.trace_exporter  # noqa: F401
        except ImportError:
            log.warning(
                "Trace export to Langfuse stays off: install the exporter with `uv sync --extra langfuse`"
            )
            return None
        make_exporter = _otlp_exporter

    words = "true" if (env.get("FORKCAST_LOG_TRANSCRIPTS") or "").lower() in ("1", "true", "yes") else "false"
    for var in CONTENT_VARS:
        os.environ[var] = words  # ADK reads these from the process environment

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": "forkcast"}))
    provider.add_span_processor(BatchSpanProcessor(make_exporter(target)))  # type: ignore[arg-type]
    (set_provider or trace.set_tracer_provider)(provider)
    log.info(
        "Trace export on: ADK spans go to Langfuse at %s (words %s)",
        target.host,
        "on" if words == "true" else "off",
    )
    return f"Langfuse at {target.host}"
