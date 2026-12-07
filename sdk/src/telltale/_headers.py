"""Add ``X-Telltale-Endpoint`` / ``X-Session-Id`` to outgoing model HTTP requests.

The OpenAI and Anthropic SDKs send through ``httpx2`` (older releases: ``httpx``). We wrap
``Client.send`` / ``AsyncClient.send`` of whichever is installed: when the current span
carries an endpoint ID, the header is added (never overwriting one the caller set). The
proxy (M02) uses it to tag L0 spans. Fail-open: any error sends the request unchanged.
"""

from __future__ import annotations

import functools
import importlib
from typing import Any

from opentelemetry import trace

from telltale_core.schema import (
    GEN_AI_CONVERSATION_ID,
    HEADER_ENDPOINT,
    HEADER_SESSION,
    TELLTALE_ENDPOINT_ID,
)

_patched: list[tuple[Any, str, Any]] = []


def _add_headers(request: Any) -> None:
    try:
        span = trace.get_current_span()
        attrs = getattr(span, "attributes", None)
        if not attrs:
            return
        headers = request.headers
        endpoint = attrs.get(TELLTALE_ENDPOINT_ID)
        if endpoint and HEADER_ENDPOINT not in headers:
            headers[HEADER_ENDPOINT] = str(endpoint)
        session = attrs.get(GEN_AI_CONVERSATION_ID)
        if session and HEADER_SESSION not in headers:
            headers[HEADER_SESSION] = str(session)
    except Exception:
        pass


def _wrap_sync(orig: Any) -> Any:
    @functools.wraps(orig)
    def send(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
        _add_headers(request)
        return orig(self, request, *args, **kwargs)

    return send


def _wrap_async(orig: Any) -> Any:
    @functools.wraps(orig)
    async def send(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
        _add_headers(request)
        return await orig(self, request, *args, **kwargs)

    return send


def install() -> list[str]:
    """Patch every installed httpx flavour. Idempotent; returns the patched module names."""
    if _patched:
        return sorted({owner.__module__.split(".")[0] for owner, _, _ in _patched})
    done = []
    for mod_name in ("httpx2", "httpx"):
        try:
            mod = importlib.import_module(mod_name)
        except Exception:
            continue
        for cls_name, wrap in (("Client", _wrap_sync), ("AsyncClient", _wrap_async)):
            cls = getattr(mod, cls_name, None)
            orig = cls.__dict__.get("send") if cls is not None else None
            if orig is None:
                continue
            cls.send = wrap(orig)
            _patched.append((cls, "send", orig))
        done.append(mod_name)
    return done


def uninstall() -> None:
    while _patched:
        owner, name, orig = _patched.pop()
        setattr(owner, name, orig)
