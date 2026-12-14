"""Detect installed provider SDKs / frameworks and enable one instrumentor per library.

OpenInference first; OpenLLMetry only where OpenInference has none (DECISIONS.md M01-Q1).
Each instrumentor ships as an optional extra of ``telltale-sdk`` (``pip install
'telltale-sdk[openai]'``). Missing instrumentor or unsupported library version → one warning,
the library is skipped, every other instrumentor stays active.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.util
from dataclasses import dataclass, field
from typing import Any

from telltale._log import log_once
from telltale_core.schema import CaptureLayer


@dataclass(frozen=True, slots=True)
class Spec:
    library: str  # import name to detect
    instrumentor: str  # "module:Class"
    layer: CaptureLayer
    extra: str  # telltale-sdk extra that installs the instrumentor
    family: str = "openinference"
    scopes: tuple[str, ...] = field(default=())

    @property
    def module(self) -> str:
        return self.instrumentor.split(":")[0]


_OI = "openinference.instrumentation."
_OLL = "opentelemetry.instrumentation."  # OpenLLMetry

REGISTRY: tuple[Spec, ...] = (
    Spec("openai", _OI + "openai:OpenAIInstrumentor", CaptureLayer.L1, "openai"),
    Spec("anthropic", _OI + "anthropic:AnthropicInstrumentor", CaptureLayer.L1, "anthropic"),
    Spec("litellm", _OI + "litellm:LiteLLMInstrumentor", CaptureLayer.L1, "litellm"),
    Spec("langchain_core", _OI + "langchain:LangChainInstrumentor", CaptureLayer.L2, "langchain"),
    Spec(
        "google.genai",
        _OI + "google_genai:GoogleGenAIInstrumentor",
        CaptureLayer.L1,
        "google-genai",
    ),
    Spec("boto3", _OI + "bedrock:BedrockInstrumentor", CaptureLayer.L1, "bedrock"),
    Spec("mistralai", _OI + "mistralai:MistralAIInstrumentor", CaptureLayer.L1, "mistralai"),
    Spec("cohere", _OLL + "cohere:CohereInstrumentor", CaptureLayer.L1, "cohere", "openllmetry"),
    Spec("ollama", _OLL + "ollama:OllamaInstrumentor", CaptureLayer.L1, "ollama", "openllmetry"),
)

_SCOPE_LAYERS: dict[str, str] = {s.module: s.layer.value for s in REGISTRY}
_SCOPE_LAYERS["telltale"] = CaptureLayer.L3.value


def layer_for_scope(scope: str) -> str | None:
    """Capture layer for an instrumentation scope name (None for non-GenAI spans)."""
    if scope in _SCOPE_LAYERS:
        return _SCOPE_LAYERS[scope]
    for prefix, layer in _SCOPE_LAYERS.items():
        if scope.startswith(prefix + "."):
            return layer
    return None


def installed(library: str) -> bool:
    try:
        return importlib.util.find_spec(library) is not None
    except (ImportError, ValueError):
        return False


def detect() -> list[Spec]:
    """Specs whose library is importable (without importing it)."""
    return [s for s in REGISTRY if installed(s.library)]


_active: dict[str, Any] = {}  # library -> instrumentor instance


def _conflict(inst: Any) -> str | None:
    try:
        from opentelemetry.instrumentation.dependencies import get_dependency_conflicts

        conflict = get_dependency_conflicts(inst.instrumentation_dependencies())
    except Exception as exc:  # metadata lookup failed: treat as unsupported
        return repr(exc)
    return str(conflict) if conflict else None


def enable(tracer_provider: Any, specs: list[Spec] | None = None) -> dict[str, str]:
    """Enable instrumentors; returns ``{library: status}`` (``enabled`` or a skip reason)."""
    report: dict[str, str] = {}
    for spec in detect() if specs is None else specs:
        if spec.library in _active:
            report[spec.library] = "enabled"
            continue
        mod_name, cls_name = spec.instrumentor.split(":")
        try:
            cls = getattr(importlib.import_module(mod_name), cls_name)
        except Exception:
            report[spec.library] = "instrumentor missing"
            log_once(
                "warning",
                f"missing:{spec.library}",
                "telltale: library installed but its instrumentor is missing; skipped",
                library=spec.library,
                install=f"pip install 'telltale-sdk[{spec.extra}]'",
            )
            continue
        try:
            inst = cls()
            conflict = _conflict(inst)
            if conflict:
                report[spec.library] = f"unsupported version: {conflict}"
                log_once(
                    "warning",
                    f"version:{spec.library}",
                    "telltale: unsupported library version; instrumentor skipped",
                    library=spec.library,
                    conflict=conflict,
                )
                continue
            inst.instrument(tracer_provider=tracer_provider, skip_dep_check=True)
            _active[spec.library] = inst
            report[spec.library] = "enabled"
        except Exception as exc:
            report[spec.library] = f"failed: {exc!r}"
            log_once(
                "warning",
                f"failed:{spec.library}",
                "telltale: instrumentor failed to start; skipped",
                library=spec.library,
                error=repr(exc),
            )
    return report


def disable_all() -> None:
    while _active:
        _, inst = _active.popitem()
        with contextlib.suppress(Exception):
            inst.uninstrument()
