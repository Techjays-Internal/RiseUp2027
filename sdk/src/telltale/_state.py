"""Process-wide SDK state. ``active`` is the one flag the hot paths read."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Tracer

from telltale._endpoint import EndpointTagger
from telltale._export import BoundedExportProcessor
from telltale._settings import SdkSettings
from telltale_core.manifest import Manifest

TRACER_NAME = "telltale"


@dataclass
class Runtime:
    settings: SdkSettings
    provider: TracerProvider
    exporter_processor: BoundedExportProcessor
    tagger: EndpointTagger
    manifest: Manifest | None
    tracer: Tracer
    session_source: str | None = None
    instrumentors: dict[str, str] = field(default_factory=dict)
    owns_provider: bool = True
    context_token: Any = None


active: bool = False
runtime: Runtime | None = None


def tracer() -> Tracer | None:
    rt = runtime
    return rt.tracer if rt is not None else None
