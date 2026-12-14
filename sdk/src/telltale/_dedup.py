"""One span per model call when a framework wraps a provider SDK.

LangChain's ``ChatOpenAI`` calls the ``openai`` SDK, so the LangChain (L2) and OpenAI (L1)
instrumentors would both emit an ``llm_call`` for the same request, and the L1 span is not
even nested (OpenInference's LangChain tracer never attaches its span to the OTel context).
Sensors would count tokens twice.

While a LangChain model runs (``generate``/``agenerate``/``stream``/``astream`` of
``BaseChatModel`` and ``BaseLLM``) a context variable is set; an L1 span started inside it is
marked and never exported. The L2 span keeps model, tokens, messages and graph nesting.
"""

from __future__ import annotations

import contextlib
import functools
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

SUPPRESS_ATTR = "telltale.internal.suppressed"

in_framework_llm: ContextVar[bool] = ContextVar("telltale_in_framework_llm", default=False)

_patched: list[tuple[Any, str, Any]] = []


def _wrap_call(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        token = in_framework_llm.set(True)
        try:
            return orig(*args, **kwargs)
        finally:
            with contextlib.suppress(ValueError):
                in_framework_llm.reset(token)

    return wrapper


def _wrap_acall(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        token = in_framework_llm.set(True)
        try:
            return await orig(*args, **kwargs)
        finally:
            with contextlib.suppress(ValueError):
                in_framework_llm.reset(token)

    return wrapper


def _wrap_gen(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        token = in_framework_llm.set(True)
        try:
            gen = orig(*args, **kwargs)
        finally:
            with contextlib.suppress(ValueError):
                in_framework_llm.reset(token)
        try:
            while True:
                token = in_framework_llm.set(True)
                try:
                    item = next(gen)
                except StopIteration:
                    return
                finally:
                    with contextlib.suppress(ValueError):
                        in_framework_llm.reset(token)
                yield item
        finally:
            gen.close()

    return wrapper


def _wrap_agen(orig: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(orig)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        agen = orig(*args, **kwargs)
        try:
            while True:
                token = in_framework_llm.set(True)
                try:
                    item = await agen.__anext__()
                except StopAsyncIteration:
                    return
                finally:
                    with contextlib.suppress(ValueError):
                        in_framework_llm.reset(token)
                yield item
        finally:
            await agen.aclose()

    return wrapper


_WRAPPERS = {
    "generate": _wrap_call,
    "agenerate": _wrap_acall,
    "stream": _wrap_gen,
    "astream": _wrap_agen,
}


def install_langchain() -> bool:
    """Patch LangChain's base model classes. Idempotent; False if LangChain is absent."""
    if _patched:
        return True
    try:
        from langchain_core.language_models import BaseChatModel, BaseLLM
    except Exception:
        return False
    for cls in (BaseChatModel, BaseLLM):
        for name, wrap in _WRAPPERS.items():
            orig = cls.__dict__.get(name)
            if orig is None:
                continue
            setattr(cls, name, wrap(orig))
            _patched.append((cls, name, orig))
    return bool(_patched)


def uninstall() -> None:
    while _patched:
        owner, name, orig = _patched.pop()
        setattr(owner, name, orig)
