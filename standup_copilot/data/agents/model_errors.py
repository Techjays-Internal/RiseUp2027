"""Classifies a model-call exception as a transient outage or a genuine error.

Only transport-level failures are outages (``MODEL_UNAVAILABLE_PREFIX``): the
gateway could not be reached, timed out, rate-limited (429) or failed (5xx).
Everything else -- 400/401/404, malformed replies, unexpected exceptions -- is
a ``MODEL_ERROR_PREFIX`` failure that the ingest use case counts as an attempt.
"""
import openai

from standup_copilot.domain.repositories.agent_engine import (
    MODEL_ERROR_PREFIX,
    MODEL_UNAVAILABLE_PREFIX,
)

_TRANSPORT: list[type[BaseException]] = [
    openai.APIConnectionError,  # includes APITimeoutError
    ConnectionError,
    TimeoutError,
]
for _module in ("httpx", "httpx2"):  # the openai SDK ships on httpx2; LangChain may use httpx
    try:
        _TRANSPORT.append(__import__(_module).TransportError)
    except (ImportError, AttributeError):
        pass
_TRANSPORT_TYPES = tuple(_TRANSPORT)


def is_outage(exc: BaseException) -> bool:
    if isinstance(exc, _TRANSPORT_TYPES):
        return True
    if isinstance(exc, openai.APIStatusError):
        return exc.status_code == 429 or exc.status_code >= 500
    return False


def model_failure(exc: BaseException, detail: str | None = None) -> str:
    """``"<prefix>: <detail>"`` for an ``AgentOutcome.error``."""
    prefix = MODEL_UNAVAILABLE_PREFIX if is_outage(exc) else MODEL_ERROR_PREFIX
    return f"{prefix}: {detail or f'{type(exc).__name__}: {exc}'}"
