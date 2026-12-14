"""Session resolver (M01-T04; order per DECISIONS.md C-01).

First match wins:

1. framework-native: LangGraph ``thread_id`` (set by a ``Pregel.stream``/``astream`` hook),
   OpenAI Agents trace ``group_id``, or any ID set with ``framework_session()`` (e.g. the
   Claude Agent SDK ``session_id``);
2. ``telltale.session(id)`` / ``X-Session-Id`` via the ASGI middleware;
3. ``TELLTALE_SESSION_ID`` env (empty or malformed values ignored);
4. one generated UUID per entry-point run (process).

Sessions live in context variables, so asyncio tasks keep their own and plain thread-pool
workers (which don't copy context) fall back instead of inheriting a stale value.
"""

from __future__ import annotations

import contextlib
import functools
import os
import uuid
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from typing import Any

from telltale._log import log_once
from telltale._settings import valid_session_id
from telltale_core.schema import HEADER_SESSION

SOURCE_LANGGRAPH = "langgraph.thread_id"
SOURCE_OPENAI_AGENTS = "openai_agents.trace_group"
SOURCE_CLAUDE_AGENT_SDK = "claude_agent_sdk.session_id"
SOURCE_CONTEXT = "telltale.session"
SOURCE_HEADER = "header.x-session-id"
SOURCE_ENV = "env.TELLTALE_SESSION_ID"
SOURCE_GENERATED = "generated"

Session = tuple[str, str]  # (id, source)

_framework: ContextVar[Session | None] = ContextVar("telltale_framework_session", default=None)
_explicit: ContextVar[Session | None] = ContextVar("telltale_session", default=None)


class _RunState:
    env_session: str | None = None
    generated: str = str(uuid.uuid4())


_run = _RunState()


def configure(env_session: str | None) -> None:
    """Called by ``init()``: remember the env session and start a new run UUID."""
    _run.env_session = env_session
    _run.generated = str(uuid.uuid4())


def _openai_agents_group() -> Session | None:
    import sys

    tracing = sys.modules.get("agents.tracing")
    if tracing is None:
        return None
    try:
        trace = tracing.get_current_trace()
        group = getattr(trace, "group_id", None) if trace is not None else None
    except Exception:
        return None
    return (str(group), SOURCE_OPENAI_AGENTS) if group else None


_FRAMEWORK_RESOLVERS: list[Callable[[], Session | None]] = [_openai_agents_group]


def current() -> Session:
    """The session for a span started now, as ``(id, source)``."""
    fw = _framework.get()
    if fw is not None:
        return fw
    for resolver in _FRAMEWORK_RESOLVERS:
        try:
            found = resolver()
        except Exception:
            found = None
        if found is not None:
            return found
    explicit = _explicit.get()
    if explicit is not None:
        return explicit
    if _run.env_session:
        return (_run.env_session, SOURCE_ENV)
    return (_run.generated, SOURCE_GENERATED)


def current_id() -> str:
    return current()[0]


@contextlib.contextmanager
def session(session_id: str, source: str = SOURCE_CONTEXT) -> Iterator[str]:
    """Run a block under ``session_id``. Invalid IDs are ignored (fallback stays in force)."""
    sid = valid_session_id(session_id if isinstance(session_id, str) else None)
    if sid is None:
        log_once("warning", "bad-session", "telltale.session: ignoring invalid session id")
        yield current_id()
        return
    token = _explicit.set((sid, source))
    try:
        yield sid
    finally:
        with contextlib.suppress(ValueError):
            _explicit.reset(token)


@contextlib.contextmanager
def framework_session(session_id: str, source: str) -> Iterator[None]:
    """Mark a framework-native session (e.g. ``claude_agent_sdk.session_id``) for a block."""
    sid = valid_session_id(session_id if isinstance(session_id, str) else None)
    if sid is None:
        yield
        return
    token = _framework.set((sid, source))
    try:
        yield
    finally:
        with contextlib.suppress(ValueError):
            _framework.reset(token)


# --- propagation --------------------------------------------------------------------------


def child_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for a subprocess: ``TELLTALE_SESSION_ID`` and W3C ``traceparent``."""
    env = dict(os.environ if base is None else base)
    try:
        env["TELLTALE_SESSION_ID"] = current_id()
        from opentelemetry.propagate import inject

        carrier: dict[str, str] = {}
        inject(carrier)
        env.update({k: v for k, v in carrier.items() if k in ("traceparent", "tracestate")})
    except Exception as exc:
        log_once("warning", "child-env", "telltale.child_env failed", error=repr(exc))
    return env


# --- ASGI middleware (FastAPI / Starlette) ------------------------------------------------


class SessionMiddleware:
    """ASGI middleware: runs each request under its ``X-Session-Id`` header, if present.

    ``app.add_middleware(telltale.SessionMiddleware)`` (Starlette/FastAPI) or wrap any ASGI app.
    """

    def __init__(self, app: Any, header: str = HEADER_SESSION) -> None:
        self.app = app
        self.header = header.lower().encode("latin-1")

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        sid = None
        if scope.get("type") in ("http", "websocket"):
            for key, value in scope.get("headers") or ():
                if key.lower() == self.header:
                    sid = valid_session_id(value.decode("latin-1", "replace"))
                    break
        if sid is None:
            await self.app(scope, receive, send)
            return
        token = _explicit.set((sid, SOURCE_HEADER))
        try:
            await self.app(scope, receive, send)
        finally:
            with contextlib.suppress(ValueError):
                _explicit.reset(token)


# --- LangGraph hook -----------------------------------------------------------------------

_patched: list[tuple[Any, str, Any]] = []


def _thread_id(config: Any) -> str | None:
    try:
        tid = (config or {}).get("configurable", {}).get("thread_id")
    except Exception:
        return None
    return valid_session_id(str(tid)) if tid is not None else None


def _wrap_stream(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    def stream(self: Any, input: Any, config: Any = None, *args: Any, **kwargs: Any) -> Any:
        tid = _thread_id(config)
        if tid is None:
            yield from orig(self, input, config, *args, **kwargs)
            return
        token = _framework.set((tid, SOURCE_LANGGRAPH))
        try:
            yield from orig(self, input, config, *args, **kwargs)
        finally:
            with contextlib.suppress(ValueError):
                _framework.reset(token)

    return stream


def _wrap_astream(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    async def astream(self: Any, input: Any, config: Any = None, *args: Any, **kwargs: Any) -> Any:
        tid = _thread_id(config)
        token = _framework.set((tid, SOURCE_LANGGRAPH)) if tid is not None else None
        try:
            async for item in orig(self, input, config, *args, **kwargs):
                yield item
        finally:
            if token is not None:
                with contextlib.suppress(ValueError):
                    _framework.reset(token)

    return astream


def install_langgraph_hook() -> bool:
    """Patch ``Pregel.stream``/``astream`` (``invoke``/``ainvoke`` call them). Idempotent."""
    if _patched:
        return True
    try:
        from langgraph.pregel import Pregel
    except Exception:
        return False
    for name, wrap in (("stream", _wrap_stream), ("astream", _wrap_astream)):
        orig = Pregel.__dict__.get(name)
        if orig is None:
            continue
        setattr(Pregel, name, wrap(orig))
        _patched.append((Pregel, name, orig))
    return bool(_patched)


def uninstall_hooks() -> None:
    while _patched:
        owner, name, orig = _patched.pop()
        setattr(owner, name, orig)
