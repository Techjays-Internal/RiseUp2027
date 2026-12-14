"""``@telltale.capture`` and ``telltale.span()`` (L3, M01-T03).

The decorator opens a span around sync, async, generator and async-generator functions and
records arguments (by name), the result, the exception and latency. Content is recorded as
``telltale.input`` / ``telltale.output`` and redacted before export. ``parse=`` names a
mapping (``parsers:`` in ``telltale.yaml`` or ``register_parser``) that extracts model, tokens
and messages from response objects Telltale doesn't know.

Fail-open: Telltale's own errors are swallowed; the wrapped function's exceptions propagate
unchanged (same object, same traceback).
"""

from __future__ import annotations

import contextlib
import functools
import inspect
import json
from collections.abc import Callable, Iterator, Mapping
from typing import Any, TypeVar

from opentelemetry import context as otel_context
from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from telltale import _state
from telltale._log import log_once
from telltale._settings import kill_switch_off
from telltale_core.manifest import ParserMapping
from telltale_core.normalize import derive_event_type
from telltale_core.schema import (
    GEN_AI_OPERATION_NAME,
    GEN_AI_PROVIDER_NAME,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_RESPONSE_MODEL,
    GEN_AI_TOOL_NAME,
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    TELLTALE_CAPTURE_LAYER,
    TELLTALE_ENDPOINT_ID,
    TELLTALE_EVENT_TYPE,
    TELLTALE_INPUT,
    TELLTALE_OUTPUT,
    TELLTALE_USAGE_CACHE_READ,
    TELLTALE_USAGE_CACHE_WRITE,
    CaptureLayer,
    EndpointKind,
)

F = TypeVar("F", bound=Callable[..., Any])
_MAX_REPR = 2048
_MAX_ITEMS = 100

_OPERATIONS = {
    EndpointKind.LLM: "chat",
    EndpointKind.TOOL: "execute_tool",
    EndpointKind.HANDOFF: "invoke_agent",
}

ParserFn = Callable[[Any, Mapping[str, Any]], Mapping[str, Any]]
_parsers: dict[str, ParserFn] = {}


def register_parser(name: str, fn: ParserFn) -> None:
    """Register ``parse=name``: ``fn(result, args) -> {model, input_tokens, ...}``."""
    _parsers[name] = fn


# --- serialisation ------------------------------------------------------------------------


def safe_repr(obj: Any) -> str:
    try:
        text = repr(obj)
    except Exception:
        text = f"<unrepresentable {type(obj).__name__}>"
    return text if len(text) <= _MAX_REPR else text[:_MAX_REPR] + "…"


def to_text(value: Any) -> str:
    """JSON where possible, ``repr`` for anything else; never raises."""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, default=safe_repr, ensure_ascii=False)
    except Exception:
        return safe_repr(value)


def bind_args(sig: inspect.Signature | None, args: tuple, kwargs: dict) -> dict[str, Any]:
    if sig is None:
        return {"args": list(args), **kwargs}
    try:
        bound = sig.bind_partial(*args, **kwargs)
    except TypeError:
        return {"args": list(args), **kwargs}
    out = dict(bound.arguments)
    for name in ("self", "cls"):
        out.pop(name, None)
    return out


# --- parse= -------------------------------------------------------------------------------

_MISSING = object()


def resolve_path(path: str, result: Any, args: Mapping[str, Any]) -> Any:
    parts = path.split(".")
    if parts[0] == "result":
        node, parts = result, parts[1:]
    elif parts[0] == "args":
        node, parts = args, parts[1:]
    else:
        node = result
    for part in parts:
        if isinstance(node, Mapping):
            node = node.get(part, _MISSING)
        elif isinstance(node, (list, tuple)) and part.lstrip("-").isdigit():
            idx = int(part)
            node = node[idx] if -len(node) <= idx < len(node) else _MISSING
        else:
            node = getattr(node, part, _MISSING)
        if node is _MISSING:
            raise KeyError(path)
    return node


_PARSE_ATTRS = {
    "model": GEN_AI_REQUEST_MODEL,
    "provider": GEN_AI_PROVIDER_NAME,
    "input_tokens": GEN_AI_USAGE_INPUT_TOKENS,
    "output_tokens": GEN_AI_USAGE_OUTPUT_TOKENS,
    "cache_read": TELLTALE_USAGE_CACHE_READ,
    "cache_write": TELLTALE_USAGE_CACHE_WRITE,
    "input": TELLTALE_INPUT,
    "output": TELLTALE_OUTPUT,
}
_INT_FIELDS = {"input_tokens", "output_tokens", "cache_read", "cache_write"}


def apply_parse(name: str, result: Any, args: Mapping[str, Any]) -> dict[str, Any]:
    """Run parser ``name``; returns span attributes. Raises on parser bugs (caller swallows)."""
    fn = _parsers.get(name)
    if fn is not None:
        values = dict(fn(result, args))
    else:
        rt = _state.runtime
        mapping: ParserMapping | None = None
        if rt is not None and rt.manifest is not None:
            mapping = rt.manifest.parsers.get(name)
        if mapping is None:
            raise LookupError(f"unknown parser {name!r}")
        values = {}
        for field, path in mapping.model_dump(exclude_none=True).items():
            values[field] = resolve_path(path, result, args)
    attrs: dict[str, Any] = {}
    for field, value in values.items():
        key = _PARSE_ATTRS.get(field)
        if key is None or value is None:
            continue
        if field in _INT_FIELDS:
            attrs[key] = int(value)
        elif field in ("input", "output"):
            attrs[key] = to_text(value)
        else:
            attrs[key] = str(value)
    if GEN_AI_REQUEST_MODEL in attrs:
        attrs.setdefault(GEN_AI_RESPONSE_MODEL, attrs[GEN_AI_REQUEST_MODEL])
    return attrs


# --- span recording -----------------------------------------------------------------------


def _start_attrs(endpoint: str | None, kind: str | None, name: str) -> dict[str, Any]:
    rt = _state.runtime
    position = None
    if kind is None and rt is not None and endpoint:
        kind, position = rt.tagger.kind_of(endpoint)
    elif rt is not None and endpoint:
        position = rt.tagger.kind_of(endpoint)[1]
    # no endpoint given: the endpoint tagger resolves it from the call site
    attrs: dict[str, Any] = {TELLTALE_CAPTURE_LAYER: CaptureLayer.L3.value}
    if endpoint:
        attrs[TELLTALE_ENDPOINT_ID] = endpoint
    if kind:
        k = EndpointKind(kind)
        attrs[TELLTALE_EVENT_TYPE] = derive_event_type({}, k, position).value
        if op := _OPERATIONS.get(k):
            attrs[GEN_AI_OPERATION_NAME] = op
        if k is EndpointKind.TOOL:
            attrs[GEN_AI_TOOL_NAME] = name
    return attrs


class _Recording:
    """One in-flight decorated call. Every method swallows Telltale's own errors."""

    __slots__ = ("span", "token", "parse", "args", "content")

    def __init__(self, span: Span, parse: str | None, args: dict[str, Any]) -> None:
        self.span = span
        self.token: object | None = None
        self.parse = parse
        self.args = args
        self.content = _state.runtime.settings.capture_content if _state.runtime else True

    @classmethod
    def begin(
        cls,
        name: str,
        endpoint: str | None,
        kind: str | None,
        parse: str | None,
        args: dict[str, Any],
        record_input: bool = True,
    ) -> _Recording | None:
        try:
            tracer = _state.tracer()
            if tracer is None:
                return None
            span = tracer.start_span(name, attributes=_start_attrs(endpoint, kind, name))
            rec = cls(span, parse, args)
            if rec.content and record_input:
                span.set_attribute(TELLTALE_INPUT, to_text(args))
            return rec
        except Exception as exc:
            log_once(
                "warning", "capture-begin", "telltale.capture: span start failed", error=repr(exc)
            )
            return None

    def attach(self) -> None:
        try:
            self.token = otel_context.attach(trace.set_span_in_context(self.span))
        except Exception:
            self.token = None

    def detach(self) -> None:
        if self.token is not None:
            with contextlib.suppress(Exception):
                otel_context.detach(self.token)
            self.token = None

    def finish(self, result: Any) -> None:
        try:
            if self.content:
                self.span.set_attribute(TELLTALE_OUTPUT, to_text(result))
            if self.parse:
                try:
                    for key, value in apply_parse(self.parse, result, self.args).items():
                        if key in (TELLTALE_INPUT, TELLTALE_OUTPUT) and not self.content:
                            continue
                        self.span.set_attribute(key, value)
                except Exception as exc:
                    log_once(
                        "warning",
                        f"parse:{self.parse}",
                        "telltale.capture: parse mapping failed; span kept without tokens",
                        parser=self.parse,
                        error=repr(exc),
                    )
            self.span.end()
        except Exception as exc:
            log_once(
                "warning", "capture-finish", "telltale.capture: finish failed", error=repr(exc)
            )

    def fail(self, exc: BaseException) -> None:
        try:
            if isinstance(exc, Exception):
                self.span.record_exception(exc)
                self.span.set_status(Status(StatusCode.ERROR, f"{type(exc).__name__}: {exc}"))
            self.span.end()
        except Exception as err:
            log_once(
                "warning", "capture-fail", "telltale.capture: error record failed", error=repr(err)
            )


# --- decorator ----------------------------------------------------------------------------


def capture[F: Callable[..., Any]](
    func: F | None = None,
    *,
    endpoint: str | None = None,
    kind: str | None = None,
    parse: str | None = None,
    name: str | None = None,
) -> Any:
    """Capture calls of a function as spans. Use bare or with arguments::

    @telltale.capture(endpoint="ep_7f3a91", kind="tool")
    def search_orders(customer_id: str): ...
    """

    def decorate(fn: F) -> F:
        if kill_switch_off():
            return fn  # zero-overhead path: TELLTALE_ENABLED=false at import time
        k = kind
        if k is not None:
            try:
                EndpointKind(k)
            except ValueError:
                log_once("warning", f"kind:{k}", "telltale.capture: unknown kind ignored", kind=k)
                k = None
        try:
            sig: inspect.Signature | None = inspect.signature(fn)
        except (TypeError, ValueError):
            sig = None
        span_name = name or getattr(fn, "__qualname__", None) or getattr(fn, "__name__", "call")

        if inspect.isasyncgenfunction(fn):
            wrapper = _wrap_asyncgen(fn, sig, span_name, endpoint, k, parse)
        elif inspect.iscoroutinefunction(fn):
            wrapper = _wrap_async(fn, sig, span_name, endpoint, k, parse)
        elif inspect.isgeneratorfunction(fn):
            wrapper = _wrap_gen(fn, sig, span_name, endpoint, k, parse)
        else:
            wrapper = _wrap_sync(fn, sig, span_name, endpoint, k, parse)
        return functools.wraps(fn)(wrapper)  # type: ignore[return-value]

    return decorate(func) if func is not None else decorate


def _wrap_sync(fn, sig, span_name, endpoint, kind, parse):  # noqa: ANN001, ANN202
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not _state.active:
            return fn(*args, **kwargs)
        rec = _Recording.begin(span_name, endpoint, kind, parse, bind_args(sig, args, kwargs))
        if rec is None:
            return fn(*args, **kwargs)
        rec.attach()
        try:
            result = fn(*args, **kwargs)
        except BaseException as exc:
            rec.detach()
            rec.fail(exc)
            raise
        rec.detach()
        rec.finish(result)
        return result

    return wrapper


def _wrap_async(fn, sig, span_name, endpoint, kind, parse):  # noqa: ANN001, ANN202
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not _state.active:
            return await fn(*args, **kwargs)
        rec = _Recording.begin(span_name, endpoint, kind, parse, bind_args(sig, args, kwargs))
        if rec is None:
            return await fn(*args, **kwargs)
        rec.attach()
        try:
            result = await fn(*args, **kwargs)
        except BaseException as exc:
            rec.detach()
            rec.fail(exc)
            raise
        rec.detach()
        rec.finish(result)
        return result

    return wrapper


def _wrap_gen(fn, sig, span_name, endpoint, kind, parse):  # noqa: ANN001, ANN202
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not _state.active:
            return (yield from fn(*args, **kwargs))
        rec = _Recording.begin(span_name, endpoint, kind, parse, bind_args(sig, args, kwargs))
        if rec is None:
            return (yield from fn(*args, **kwargs))
        items: list[Any] = []
        gen = fn(*args, **kwargs)
        to_send: Any = None
        throw: BaseException | None = None
        while True:
            rec.attach()
            try:
                item = gen.throw(throw) if throw is not None else gen.send(to_send)
            except StopIteration as stop:
                rec.detach()
                rec.finish(items if stop.value is None else stop.value)
                return stop.value
            except BaseException as exc:
                rec.detach()
                rec.fail(exc)
                raise
            rec.detach()
            throw = None
            if len(items) < _MAX_ITEMS:
                items.append(item)
            try:
                to_send = yield item
            except GeneratorExit:
                gen.close()
                rec.finish(items)
                raise
            except BaseException as exc:  # thrown in by the caller: forward to the inner gen
                throw = exc

    return wrapper


def _wrap_asyncgen(fn, sig, span_name, endpoint, kind, parse):  # noqa: ANN001, ANN202
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not _state.active:
            async for item in fn(*args, **kwargs):
                yield item
            return
        rec = _Recording.begin(span_name, endpoint, kind, parse, bind_args(sig, args, kwargs))
        if rec is None:
            async for item in fn(*args, **kwargs):
                yield item
            return
        items: list[Any] = []
        agen = fn(*args, **kwargs)
        to_send: Any = None
        throw: BaseException | None = None
        while True:
            rec.attach()
            try:
                item = await (agen.athrow(throw) if throw is not None else agen.asend(to_send))
            except StopAsyncIteration:
                rec.detach()
                rec.finish(items)
                return
            except BaseException as exc:
                rec.detach()
                rec.fail(exc)
                raise
            rec.detach()
            throw = None
            if len(items) < _MAX_ITEMS:
                items.append(item)
            try:
                to_send = yield item
            except GeneratorExit:
                await agen.aclose()
                rec.finish(items)
                raise
            except BaseException as exc:
                throw = exc

    return wrapper


# --- manual spans -------------------------------------------------------------------------


class SpanHandle:
    """Handle yielded by ``telltale.span()``; every method is a safe no-op when disabled."""

    def __init__(self, span: Span | None, content: bool = True) -> None:
        self._span = span
        self._content = content

    @property
    def recording(self) -> bool:
        return self._span is not None

    def set(self, key: str, value: Any) -> None:
        if self._span is None:
            return
        with contextlib.suppress(Exception):
            if not isinstance(value, (str, bool, int, float)):
                value = to_text(value)
            self._span.set_attribute(key, value)

    def record_input(self, value: Any) -> None:
        if self._content:
            self.set(TELLTALE_INPUT, to_text(value))

    def record_output(self, value: Any) -> None:
        if self._content:
            self.set(TELLTALE_OUTPUT, to_text(value))

    def usage(
        self,
        *,
        model: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cache_read: int | None = None,
        cache_write: int | None = None,
    ) -> None:
        for key, value in (
            (GEN_AI_REQUEST_MODEL, model),
            (GEN_AI_RESPONSE_MODEL, model),
            (GEN_AI_USAGE_INPUT_TOKENS, input_tokens),
            (GEN_AI_USAGE_OUTPUT_TOKENS, output_tokens),
            (TELLTALE_USAGE_CACHE_READ, cache_read),
            (TELLTALE_USAGE_CACHE_WRITE, cache_write),
        ):
            if value is not None:
                self.set(key, value)


@contextlib.contextmanager
def span(name: str, endpoint: str | None = None, kind: str | None = None) -> Iterator[SpanHandle]:
    """Manual span: ``with telltale.span("plan", endpoint="ep_…", kind="llm") as s: ...``."""
    if not _state.active:
        yield SpanHandle(None)
        return
    rec = _Recording.begin(name, endpoint, kind, None, {}, record_input=False)
    if rec is None:
        yield SpanHandle(None)
        return
    rec.attach()
    try:
        yield SpanHandle(rec.span, rec.content)
    except BaseException as exc:
        rec.detach()
        rec.fail(exc)
        raise
    rec.detach()
    with contextlib.suppress(Exception):
        rec.span.end()
