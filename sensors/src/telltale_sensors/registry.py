"""Sensor registry backed by the ``telltale.sensors`` entry-point group.

Any installed distribution can add a sensor by declaring, in its ``pyproject.toml``::

    [project.entry-points."telltale.sensors"]
    prompt_injection = "telltale_sensors.model_sensors.injection:PromptInjection"

The entry point resolves to a factory ``factory(services) -> Sensor`` (a ``BaseSensor``
subclass works). No engine change is needed. A plugin that fails to load is logged and skipped.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from importlib.metadata import entry_points

import structlog

from telltale_sensors.base import Sensor, SensorServices

ENTRY_POINT_GROUP = "telltale.sensors"

SensorFactory = Callable[[SensorServices], Sensor]

log = structlog.get_logger("telltale.sensors.registry")


class Registry:
    """Name → sensor factory. ``discover`` reads entry points; ``register`` adds directly."""

    def __init__(self) -> None:
        self._factories: dict[str, SensorFactory] = {}
        self.load_errors: dict[str, str] = {}

    @classmethod
    def discover(cls, group: str = ENTRY_POINT_GROUP) -> Registry:
        reg = cls()
        for ep in entry_points(group=group):
            try:
                factory = ep.load()
            except Exception as exc:  # a broken plugin must not break the engine
                reg.load_errors[ep.name] = f"{type(exc).__name__}: {exc}"
                log.warning("sensor_plugin_load_failed", sensor=ep.name, error=str(exc))
                continue
            if not callable(factory):
                reg.load_errors[ep.name] = "entry point is not callable"
                log.warning("sensor_plugin_not_callable", sensor=ep.name)
                continue
            reg._factories[ep.name] = factory
        return reg

    def register(self, name: str, factory: SensorFactory) -> None:
        self._factories[name] = factory

    def unregister(self, name: str) -> None:
        self._factories.pop(name, None)

    def names(self) -> list[str]:
        return sorted(self._factories)

    def __contains__(self, name: object) -> bool:
        return name in self._factories

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def build(self, services: SensorServices) -> dict[str, Sensor]:
        """Instantiate every registered sensor. A factory that raises is logged and skipped."""
        sensors: dict[str, Sensor] = {}
        for name, factory in self._factories.items():
            try:
                sensor = factory(services)
            except Exception as exc:
                self.load_errors[name] = f"{type(exc).__name__}: {exc}"
                log.warning("sensor_init_failed", sensor=name, error=str(exc))
                continue
            sensors[name] = sensor
        return sensors
