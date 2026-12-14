"""``sensors/config.yaml``: engine settings, sensor thresholds and enable flags.

Lookup order: explicit path → ``$TELLTALE_SENSORS_CONFIG`` → ``sensors/config.yaml`` in this
package's source tree → built-in defaults (identical to the shipped file). Built-in sensor
sections are validated strictly; sections for other sensors (M06, future plugins) are kept as
generic settings that the plugin validates with its own model via ``settings_for``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

ENV_CONFIG = "TELLTALE_SENSORS_CONFIG"
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"

Sev = Literal["info", "low", "medium", "high"]
SevOrNone = Literal["none", "info", "low", "medium", "high"]


class SensorConfigError(ValueError):
    """Invalid or unreadable sensor config. The message names the bad key."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EngineSettings(_Strict):
    window: int = Field(default=50, gt=0, le=50, description="Session window for flow sensors")
    sensor_timeout_s: float = Field(default=2.0, gt=0, description="Per-sensor read() timeout")
    min_finding_severity: Sev = Field(
        default="low", description="Readings below this severity never become findings"
    )
    max_workers: int = Field(default=4, gt=0)
    flow_on_actions: bool = Field(
        default=True,
        description="H02 (L2): add the core's flow sensors (loop detector) to shell and "
        "file-read spans that have no endpoint profile (event-type fallback)",
    )


class SensorSettings(BaseModel):
    """Generic per-sensor settings; unknown keys are kept for plugins."""

    model_config = ConfigDict(extra="allow")

    enabled: bool = True
    timeout_s: float | None = Field(default=None, gt=0)


class _StrictSensor(SensorSettings):
    model_config = ConfigDict(extra="forbid")


class TokenCounterSettings(_StrictSensor):
    spike_factor: float = Field(default=3.0, gt=0)
    min_prior_sessions: int = Field(default=5, ge=1)
    spike_severity: Sev = "medium"
    # D-16/D-18: when a span has no provider usage but has captured text, emit a separate
    # ``tokens.estimated`` reading (a lower bound; never priced). Exact usage stays exact-only.
    estimate: bool = True
    estimator: Literal["tokenizer", "words", "anthropic_api"] = "tokenizer"
    estimate_factor: float = Field(default=2.0, gt=0, description="words estimator: x words")
    anthropic_model: str | None = Field(
        default=None, description="anthropic_api estimator: model for count_tokens (opt-in)"
    )
    anthropic_url: str = "https://api.anthropic.com"
    anthropic_api_key_env: str = "ANTHROPIC_API_KEY"
    anthropic_timeout_s: float = Field(default=2.0, gt=0)


class EntropySettings(_Strict):
    enabled: bool = True
    threshold: float = Field(default=4.5, gt=0)
    min_length: int = Field(default=20, gt=0)
    confidence: float = Field(default=0.5, ge=0, le=1)
    # H01-T02: a random-looking value assigned to a key-like name (API_KEY=…, "token": …)
    # is checked with a lower bar (shorter, less random values still count; same weak grade).
    near_key_names: bool = True
    key_threshold: float = Field(default=3.5, gt=0)
    key_min_length: int = Field(default=16, gt=0)


class Base64Settings(_Strict):
    enabled: bool = True
    max_bytes: int = Field(default=4096, gt=0)
    min_length: int = Field(default=24, gt=0)


class SecretSeverity(_Strict):
    model: Sev = "high"
    network: Sev = "high"
    file: Sev = "medium"
    shell: Sev = "medium"
    tool: Sev = "medium"
    handoff: Sev = "medium"
    inlet: Sev = "low"
    log: Sev = "low"


class SecretLeakSettings(_StrictSensor):
    entropy: EntropySettings = Field(default_factory=EntropySettings)
    base64: Base64Settings = Field(default_factory=Base64Settings)
    allowlist_examples: bool = True
    allowlist_hashes: list[str] = Field(default_factory=list)
    severity: SecretSeverity = Field(default_factory=SecretSeverity)


class DestructiveSettings(_StrictSensor):
    safe_paths: list[str] = Field(default_factory=lambda: ["/tmp", "/var/tmp"])
    # H01-T02: temp-dir variables resolve to /tmp; caches under home are safe to delete.
    temp_vars: list[str] = Field(default_factory=lambda: ["TMPDIR", "TMP", "TEMP", "RUNNER_TEMP"])
    safe_home_paths: list[str] = Field(
        default_factory=lambda: [".cache", ".npm/_cacache", ".pytest_cache", ".mypy_cache"]
    )
    force_push_unshared_severity: SevOrNone = "low"  # --force to a non-shared branch (H01)
    critical_paths: list[str] = Field(
        default_factory=lambda: [
            "/",
            "/bin",
            "/boot",
            "/dev",
            "/etc",
            "/home",
            "/lib",
            "/opt",
            "/root",
            "/sbin",
            "/srv",
            "/usr",
            "/var",
            "/System",
            "/Users",
            "/Library",
            "/Applications",
        ]
    )
    shared_branches: list[str] = Field(
        default_factory=lambda: ["main", "master", "develop", "trunk", "production", "release/*"]
    )
    force_with_lease_severity: SevOrNone = "low"
    sql_clients: list[str] = Field(
        default_factory=lambda: [
            "psql",
            "mysql",
            "mariadb",
            "sqlite3",
            "duckdb",
            "sqlcmd",
            "clickhouse-client",
            "cockroach",
        ]
    )
    command_keys: list[str] = Field(
        default_factory=lambda: ["command", "cmd", "script", "commands", "query", "sql"]
    )


class LoopDetectorSettings(_StrictSensor):
    repeat_threshold: int = Field(default=3, ge=2)
    steps_factor: float = Field(default=3.0, gt=0)
    min_prior_sessions: int = Field(default=5, ge=1)
    polling_tools: list[str] = Field(default_factory=list)
    severity: Sev = "medium"


BUILTIN_SETTINGS: dict[str, type[SensorSettings]] = {
    "token_counter": TokenCounterSettings,
    "secret_leak": SecretLeakSettings,
    "destructive_command": DestructiveSettings,
    "loop_detector": LoopDetectorSettings,
}

# Shipped defaults for plugin sensors' sections (H01, D-19): tuned values live in
# sensors/config.yaml like the built-in ones and are mirrored here, so the shipped file still
# equals the code defaults (M04 contract test). Validated by each plugin's own model in
# ``settings_for``; keys missing from a user's section are filled from here.
PLUGIN_DEFAULTS: dict[str, dict[str, Any]] = {
    "prompt_injection": {
        "source_thresholds": {"web": 0.7, "file": 0.7, "mcp": 0.7, "tool": 0.7},
        # D-21; bar 0.8 tuned for tt-mbert-0.6-full-s13 (H02-T03)
        "cascade": {"model_only": "medium", "model_only_threshold": 0.8},
    },
    "test_tampering": {
        "threshold": 0.95,
        "cascade": {"model_only": "medium", "model_only_threshold": 0.9},  # D-21
    },
    "self_admitted_error": {
        "threshold": 0.5,
        "cascade": {"model_only": "medium", "model_only_threshold": 0.9},  # D-21
    },
}

S = TypeVar("S", bound=SensorSettings)


class SensorsConfig(_Strict):
    version: int = 1
    engine: EngineSettings = Field(default_factory=EngineSettings)
    sensors: dict[str, SensorSettings] = Field(default_factory=dict)

    def sensor(self, name: str) -> SensorSettings:
        """Settings for a sensor (defaults if the file has no section for it)."""
        found = self.sensors.get(name)
        if found is not None:
            return found
        model = BUILTIN_SETTINGS.get(name, SensorSettings)
        return model()

    def settings_for(self, name: str, model: type[S]) -> S:
        """Validate a plugin's section with the plugin's own model."""
        raw = self.sensors.get(name)
        data = raw.model_dump() if raw is not None else {}
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise SensorConfigError(_errors(exc, prefix=f"sensors.{name}")) from None

    def enabled(self, name: str) -> bool:
        return self.sensor(name).enabled


def parse_config(data: dict[str, Any] | None) -> SensorsConfig:
    """Validate a config mapping. Raises ``SensorConfigError`` naming the bad key."""
    data = dict(data or {})
    sensors_raw = data.pop("sensors", None) or {}
    if not isinstance(sensors_raw, dict):
        raise SensorConfigError("sensors: must be a mapping of sensor name -> settings")
    try:
        base = SensorsConfig.model_validate(data)
    except ValidationError as exc:
        raise SensorConfigError(_errors(exc)) from None
    sensors: dict[str, SensorSettings] = {}
    for name, section in sensors_raw.items():
        model = BUILTIN_SETTINGS.get(str(name), SensorSettings)
        try:
            sensors[str(name)] = model.model_validate(section or {})
        except ValidationError as exc:
            raise SensorConfigError(_errors(exc, prefix=f"sensors.{name}")) from None
    for name, model in BUILTIN_SETTINGS.items():
        sensors.setdefault(name, model())
    for name, defaults in PLUGIN_DEFAULTS.items():
        given = sensors.get(name)
        # top-level keys a user sets replace the default value whole (no deep merge)
        merged = {**defaults, **(given.model_dump(exclude_unset=True) if given else {})}
        sensors[name] = SensorSettings.model_validate(merged)
    base.sensors = sensors
    return base


def resolve_config_path(path: str | Path | None = None) -> Path | None:
    if path is not None:
        return Path(path)
    env = os.environ.get(ENV_CONFIG)
    if env:
        return Path(env)
    return DEFAULT_CONFIG_PATH if DEFAULT_CONFIG_PATH.is_file() else None


def load_sensor_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> SensorsConfig:
    """Load ``sensors/config.yaml`` (see module doc for lookup), then deep-merge ``overrides``."""
    p = resolve_config_path(path)
    data: dict[str, Any] = {}
    if p is not None:
        if not p.is_file():
            raise SensorConfigError(f"sensor config not found: {p}")
        try:
            loaded = YAML(typ="safe").load(p.read_text(encoding="utf-8"))
        except YAMLError as exc:
            raise SensorConfigError(f"sensor config is not valid YAML: {p}: {exc}") from None
        if loaded is not None and not isinstance(loaded, dict):
            raise SensorConfigError(f"sensor config must be a mapping: {p}")
        data = loaded or {}
    if overrides:
        data = _deep_merge(data, overrides)
    try:
        return parse_config(data)
    except SensorConfigError as exc:
        where = f"{p}: " if p is not None else ""
        raise SensorConfigError(f"invalid sensor config {where}{exc}") from None


def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _errors(exc: ValidationError, prefix: str = "") -> str:
    parts = []
    for err in exc.errors()[:5]:
        loc = ".".join(str(x) for x in err["loc"])
        key = ".".join(x for x in (prefix, loc) if x) or "config"
        got = err.get("input")
        got_s = f" (got {got!r})" if not isinstance(got, dict | list) else ""
        parts.append(f"{key}: {err['msg']}{got_s}")
    return "; ".join(parts)
