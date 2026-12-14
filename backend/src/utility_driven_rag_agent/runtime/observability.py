"""Tracing setup, shared by the API and the worker."""

import fastapi
import logfire


def configure(service_name: str) -> None:
    """Turns on tracing for this process. Call before connecting to Temporal.

    Spans are printed to the console. They also go to Logfire when
    `LOGFIRE_TOKEN` is set, and to any OTLP endpoint named by the standard
    `OTEL_EXPORTER_OTLP_*` variables (Jaeger, for example).

    Args:
        service_name: How this process shows up in traces.
    """
    logfire.configure(
        send_to_logfire="if-token-present", service_name=service_name
    )
    logfire.instrument_pydantic_ai()
    logfire.instrument_httpx()


def instrument_api(app: fastapi.FastAPI) -> None:
    """Traces every HTTP request the app handles."""
    logfire.instrument_fastapi(app)
