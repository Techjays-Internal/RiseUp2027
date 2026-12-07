"""The sensor plugin contract (LLD "Sensor engine").

A sensor reads one ``SensorContext`` and returns zero or more ``Reading`` objects. Sensors fill
only label/value/severity/confidence/evidence/linked_span_id; the engine fills identifiers and
timestamps. Plugins register a *factory* under the ``telltale.sensors`` entry-point group:
``factory(services) -> Sensor``. A ``BaseSensor`` subclass is such a factory.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Protocol, runtime_checkable

from telltale_core.models import Reading, SensorContext
from telltale_core.schema import EventType

if TYPE_CHECKING:
    from telltale_sensors.config import SensorsConfig, SensorSettings
    from telltale_sensors.history import HistoryProvider
    from telltale_sensors.session import SessionStats

SensorEngine = Literal["rule", "flow", "decision", "rule+decision"]
SensorKind = Literal["point", "flow", "correlation"]

# Run order per span: point sensors, then flow sensors, then correlation sensors; within a
# kind, decision-model sensors run last (LLD run order).
KIND_ORDER: dict[str, int] = {"point": 0, "flow": 1, "correlation": 2}
ENGINE_ORDER: dict[str, int] = {"rule": 0, "flow": 0, "rule+decision": 1, "decision": 1}


@runtime_checkable
class Sensor(Protocol):
    name: str
    version: str
    engine: SensorEngine
    kind: SensorKind
    attaches_to: frozenset[EventType]

    def read(self, ctx: SensorContext) -> list[Reading]: ...


@dataclass
class SensorServices:
    """What the engine hands every sensor factory: config, history and live session state.

    ``history`` gives per-agent baselines from prior sessions (empty in fixture mode; M09 feeds
    storage-backed history). ``session_stats`` is the engine's running per-session state.
    ``polling_tools`` and ``repo_root`` come from the manifest when one is loaded.
    """

    config: SensorsConfig
    history: HistoryProvider
    session_stats: SessionStats
    polling_tools: frozenset[str] = frozenset()
    repo_root: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseSensor:
    """Convenience base class. Subclasses set the class attributes and implement ``read``."""

    name: ClassVar[str]
    version: ClassVar[str] = "1.0.0"
    engine: ClassVar[SensorEngine] = "rule"
    kind: ClassVar[SensorKind] = "point"
    attaches_to: ClassVar[frozenset[EventType]] = frozenset()

    def __init__(self, services: SensorServices) -> None:
        self.services = services

    @property
    def settings(self) -> SensorSettings:
        return self.services.config.sensor(self.name)

    def read(self, ctx: SensorContext) -> list[Reading]:  # pragma: no cover - abstract
        raise NotImplementedError


def attaches(sensor: Sensor, event_type: EventType) -> bool:
    """True if the sensor accepts this event type (an empty set means every event)."""
    targets: Iterable[EventType] = getattr(sensor, "attaches_to", frozenset()) or ()
    targets = frozenset(targets)
    return not targets or event_type in targets
