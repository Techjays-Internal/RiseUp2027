"""Synthetic model-call failures and the prefix each must map to (both engines)."""
import httpx2 as httpx
import openai

from standup_copilot.domain.repositories.agent_engine import (
    MODEL_ERROR_PREFIX,
    MODEL_UNAVAILABLE_PREFIX,
)

_REQ = httpx.Request("POST", "http://gateway.test")


def _status(code: int) -> openai.APIStatusError:
    cls = {400: openai.BadRequestError, 401: openai.AuthenticationError,
           404: openai.NotFoundError, 429: openai.RateLimitError,
           500: openai.InternalServerError}.get(code, openai.APIStatusError)
    return cls(f"HTTP {code}", response=httpx.Response(code, request=_REQ), body=None)


CASES = [
    ("connection", lambda: openai.APIConnectionError(request=_REQ), MODEL_UNAVAILABLE_PREFIX),
    ("timeout", lambda: openai.APITimeoutError(request=_REQ), MODEL_UNAVAILABLE_PREFIX),
    ("429", lambda: _status(429), MODEL_UNAVAILABLE_PREFIX),
    ("500", lambda: _status(500), MODEL_UNAVAILABLE_PREFIX),
    ("502", lambda: _status(502), MODEL_UNAVAILABLE_PREFIX),
    ("503", lambda: _status(503), MODEL_UNAVAILABLE_PREFIX),
    ("conn-refused", lambda: ConnectionRefusedError("refused"), MODEL_UNAVAILABLE_PREFIX),
    ("py-timeout", lambda: TimeoutError("read timed out"), MODEL_UNAVAILABLE_PREFIX),
    ("httpx-connect", lambda: httpx.ConnectError("refused", request=_REQ),
     MODEL_UNAVAILABLE_PREFIX),
    ("400", lambda: _status(400), MODEL_ERROR_PREFIX),
    ("401", lambda: _status(401), MODEL_ERROR_PREFIX),
    ("404", lambda: _status(404), MODEL_ERROR_PREFIX),
    ("other", lambda: RuntimeError("unexpected"), MODEL_ERROR_PREFIX),
]
IDS = [c[0] for c in CASES]
