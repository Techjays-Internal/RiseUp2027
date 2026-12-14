"""Telltale configuration: one settings model for every component.

Precedence (highest first): CLI flags (``overrides``) → environment variables
``TELLTALE__SECTION__KEY`` → ``telltale.config.yaml`` → defaults. The file is looked up at
``--config`` / ``$TELLTALE_CONFIG`` / ``./telltale.config.yaml`` (DECISIONS.md M00-Q5).

Backends and models are config values; components use storage, queue and compute only
through the interfaces in ``telltale_core.backends``. Selecting a backend that is a stub in
this build fails at load time, not at first use.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from telltale_core.patterns import redact

CONFIG_ENV = "TELLTALE_CONFIG"
DEFAULT_CONFIG_FILE = "telltale.config.yaml"
ENV_PREFIX = "TELLTALE__"

# Backends implemented in this build; others are valid names but stubs (DECISIONS.md).
IMPLEMENTED = {
    "storage.backend": {"duckdb"},
    "queue.backend": {"asyncio"},
    "compute.runtime": {"docker", "local"},
}


class ConfigError(ValueError):
    """Invalid or unsupported configuration. The message is user-facing."""


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class StorageConfig(_Section):
    backend: Literal["duckdb", "postgres", "clickhouse"] = "duckdb"
    url: str = "data/telltale.duckdb"


class QueueConfig(_Section):
    backend: Literal["asyncio", "redis", "kafka"] = "asyncio"
    url: str | None = None
    maxsize: int = Field(default=10_000, gt=0)
    visibility_timeout_s: float = Field(
        default=60.0, gt=0, description="Unacked span is re-delivered after this (M03-T06)"
    )
    sweep_interval_s: float = Field(
        default=5.0, gt=0, description="How often sensing_pending spans are re-enqueued"
    )


class ComputeConfig(_Section):
    runtime: Literal["docker", "local", "kubernetes"] = "docker"
    cpus: float = Field(default=2.0, gt=0)
    memory_mb: int = Field(default=4096, gt=0)
    timeout_s: int = Field(default=600, gt=0)
    step_cap: int = Field(default=40, gt=0)


class DecisionThresholds(_Section):
    injection: float = Field(default=0.5, ge=0.0, le=1.0)
    test_tamper: float = Field(default=0.5, ge=0.0, le=1.0)
    admission: float = Field(default=0.5, ge=0.0, le=1.0)


class DecisionModelConfig(_Section):
    url: str = "http://localhost:8090"
    model_path: str | None = None
    adapter_path: str | None = None
    interim_path: str | None = Field(
        default=None, description="Interim injection classifier (ONNX dir), DECISIONS.md D-01"
    )
    device: Literal["cpu", "cuda"] = "cpu"
    thresholds: DecisionThresholds = Field(default_factory=DecisionThresholds)
    timeout_s: float = Field(default=1.0, gt=0)


class TargetModelsConfig(_Section):
    default: str | None = Field(default=None, description="LiteLLM model string for demo targets")


class ModelsConfig(_Section):
    scanner: str | None = Field(default=None, description="LiteLLM model string for naming")
    judge: str | None = Field(default=None, description="LiteLLM model string, offline baseline")
    decision: DecisionModelConfig = Field(default_factory=DecisionModelConfig)
    targets: TargetModelsConfig = Field(default_factory=TargetModelsConfig)


class ScannerConfig(_Section):
    """Scanner settings (M07). Model choice stays in ``models.scanner``."""

    work_dir: str = Field(
        default="data/scanner", description="Snapshots, checkpoints, name cache, scan reports"
    )
    budget_full_usd: float = Field(default=1.0, ge=0, description="LLM budget per full scan")
    budget_diff_usd: float = Field(default=0.2, ge=0, description="LLM budget per diff scan")
    naming_batch_size: int = Field(default=25, gt=0, description="Endpoints per naming call")
    naming_parallel: int = Field(default=4, gt=0, description="Naming calls in parallel")
    llm_timeout_s: float = Field(default=180.0, gt=0, description="Timeout per LLM call")
    min_name_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    semgrep: bool = Field(default=True, description="Run semgrep rules beside tree-sitter")
    semgrep_timeout_s: float = Field(default=120.0, gt=0)


class HarnessConfig(_Section):
    """Guards on Telltale's *own* agent runs (scanner graph + LLM adapter; H03). They never
    apply to the agents Telltale watches (fail-open)."""

    max_steps: int = Field(default=60, gt=0, description="Graph node visits per scan run")
    max_node_visits: int = Field(default=10, gt=0, description="Visits of one node per run")
    max_cost_usd: float = Field(
        default=1.0, ge=0, description="LLM cost cap per run; stop before a call would pass it"
    )
    fix_attempts: int = Field(default=3, gt=0, description="Patch ⇄ verify attempts")
    retry_attempts: int = Field(default=3, ge=0, description="Retries on retryable LLM errors")
    retry_base_s: float = Field(default=1.0, ge=0, description="First backoff delay")
    retry_max_s: float = Field(default=8.0, ge=0, description="Largest backoff delay")
    retry_total_s: float = Field(default=30.0, ge=0, description="Total backoff wait per call")
    retry_jitter: bool = Field(default=True, description="Add up to 25% random jitter")
    fast_retry_base_s: float = Field(
        default=0.05, ge=0, description="First backoff delay for latency-sensitive calls"
    )
    fast_retry_max_s: float = Field(
        default=0.2, ge=0, description="Largest backoff delay for latency-sensitive calls"
    )
    repair_retries: int = Field(
        default=1, ge=0, description="Re-asks with the validation error after invalid output"
    )
    history_keep_last: int = Field(
        default=2, ge=1, description="Fix-loop attempts kept verbatim in prompts"
    )
    history_token_budget: int = Field(
        default=1500, gt=0, description="Token budget for fix-loop history in a prompt"
    )
    prompt_excerpt_lines: int = Field(
        default=20, gt=0, description="Lines of code per endpoint in a naming prompt"
    )
    prompt_excerpt_chars: int = Field(
        default=2500, gt=0, description="Characters of code per endpoint in a naming prompt"
    )
    loop_repeat_threshold: int = Field(
        default=2, ge=2, description="Identical consecutive patch attempts that stop the loop"
    )
    injection_policy: Literal["rule_names", "flag_only"] = Field(
        default="rule_names",
        description="Repo data flagged by Telltale's own prompt_injection sensor: rule_names = "
        "don't send that prompt, use rule-based results (needs review); flag_only = send, record",
    )
    self_sensors: bool = Field(
        default=True,
        description="Run loop_detector, token_counter, prompt_injection on self-traces",
    )


class ProxyConfig(_Section):
    mode: Literal["live", "record", "replay", "script"] = "replay"
    url: str = "http://localhost:4000"
    cassette_dir: str = "fixtures/scenarios"
    strict: bool = True
    master_key: str | None = None
    # Additive (M02): cassette upstream and recording settings.
    cassette: str | None = Field(default=None, description="Cassette file (record/replay/script)")
    script: str | None = Field(default=None, description="Scripted responses file (script mode)")
    overwrite: bool = False
    timeout_s: float = Field(default=60.0, gt=0)
    canary_allowlist: list[str] | None = Field(
        default=None, description="hash8 values kept in cassettes; null = all fixture canaries"
    )
    upstream_port: int = Field(default=4001, gt=0, lt=65536)
    upstream_host: str = "127.0.0.1"
    anthropic_base: str = "https://api.anthropic.com"
    openai_base: str = "https://api.openai.com/v1"


class ClaudeCodeConfig(_Section):
    mode: Literal["headless", "interactive"] = "headless"
    model: str | None = None
    allowed_tools: list[str] = Field(default_factory=list)
    max_turns: int = Field(default=20, gt=0)
    install_scope: Literal["project", "user", "managed"] = "project"
    managed_settings_path: str | None = Field(
        default=None, description="Defaults to the OS location (resolved by M11)"
    )
    # Added by M11 (additive; docs/progress/M11.md "Contract changes").
    server_url: str | None = Field(
        default=None, description="Where hooks post; null = http://<server.host>:<server.port>"
    )
    hook_transport: Literal["command", "http"] = Field(
        default="command", description="command = telltale-hook (redact, spool); http = URL hook"
    )
    hook_timeout_ms: int = Field(
        default=150, gt=0, lt=10_000, description="telltale-hook network budget per event"
    )
    spool_dir: str = Field(
        default="~/.telltale/claude-code",
        description="telltale-hook spool (server down) and transcript offsets",
    )
    otel_endpoint: str | None = Field(
        default=None, description="OTLP/HTTP base for Claude Code telemetry; null = collector"
    )
    max_budget_usd: float | None = Field(
        default=None, ge=0, description="Headless runs: --max-budget-usd (null = no cap)"
    )
    cli: str = Field(default="claude", description="Claude Code executable (name or path)")
    permission_mode: str | None = Field(
        default=None, description="Headless runs: --permission-mode (null = Claude Code default)"
    )


class RetentionConfig(_Section):
    payload_days: int = Field(default=7, ge=1)


class IngestConfig(_Section):
    """Ingest tuning (M03). Additive section, DECISIONS.md M03 entries."""

    match_window_s: float = Field(
        default=2.0, gt=0, description="Proxy<->SDK match window (+/- seconds, same session+model)"
    )
    coverage_window_s: int = Field(default=3600, gt=0, description="Coverage bucket size")
    prices_overrides: str | None = Field(
        default=None, description="Price overrides YAML; null = the bundled prices.yaml"
    )


class ServerConfig(_Section):
    host: str = "127.0.0.1"
    port: int = Field(default=8080, gt=0, lt=65536)
    # Additive (M09): live pipeline, SSE and API settings.
    workers: int = Field(default=2, ge=0, description="Sensor workers (0 = ingest only)")
    worker_batch: int = Field(
        default=32, gt=0, description="Most spans a worker senses per storage transaction"
    )
    static_dir: str = Field(
        default="server/static", description="Built dashboard served at / when present"
    )
    sse_client_buffer: int = Field(
        default=256, gt=0, description="Events buffered per SSE client before it is dropped"
    )
    sse_history: int = Field(default=1000, gt=0, description="Events kept for Last-Event-ID")
    sse_heartbeat_s: float = Field(default=15.0, gt=0)
    retention_interval_s: float = Field(default=3600.0, gt=0)
    recovery_window_s: float = Field(
        default=3600.0,
        ge=0,
        description="At startup, re-sense spans ingested this recently that have no readings",
    )
    repos: dict[str, str] = Field(
        default_factory=dict,
        description="repo_id -> local path, for writing endpoint renames to telltale.yaml",
    )
    reports_dir: str = Field(default="reports", description="Where `telltale report` writes")


class CollectorConfig(_Section):
    otlp_http: str = "http://localhost:4318"


class SdkConfig(_Section):
    enabled: bool = True
    payload_max_kb: int = Field(default=64, gt=0)
    queue_size: int = Field(default=2048, gt=0)
    # Added by M01 (DECISIONS.md M01-Q2): content capture switch and exporter choice.
    capture_content: bool = Field(
        default=True, description="Capture redacted, truncated prompt/response content"
    )
    exporter: Literal["otlp", "file", "console", "none"] = "otlp"
    export_path: str = Field(
        default="telltale-spans.jsonl", description="OTLP-JSON lines file when exporter=file"
    )
    flush_timeout_s: float = Field(
        default=2.0, gt=0, description="Max time spent flushing spans at process exit"
    )


class ModelReleaseConfig(_Section):
    """Where ``make models`` gets the trained decision model (M13-Q4; published by M15)."""

    url: str | None = Field(
        default=None,
        description="Release asset URL (tar.gz of the model dir); null = not published yet",
    )
    asset: str = Field(
        default="tt-mbert-0.2.tar.gz", description="Asset file name (also the cache file name)"
    )
    sha256: str | None = Field(default=None, description="Expected SHA-256 of the asset")
    dest: str = Field(default="models/artifacts", description="Where model files are kept")


class DemoConfig(_Section):
    """Demo orchestrator (M13): sandboxes, jobs and the one-command demo."""

    work_dir: str = Field(
        default="data/demo", description="Sandbox copies, run folders and Claude Code homes"
    )
    targets_file: str | None = Field(
        default=None, description="Targets registry; null = fixtures/targets/targets.yaml"
    )
    runtime: Literal["auto", "docker", "local"] = Field(
        default="auto",
        description="Where target runs execute: auto = docker when its daemon answers, else local",
    )
    run_timeout_s: int | None = Field(
        default=None, gt=0, description="Cap per run; null = the scenario's own timeout_s"
    )
    replay_pace_s: float = Field(
        default=0.0, ge=0, description="Delay between replayed Claude Code hook events"
    )
    poll_interval_s: float = Field(
        default=0.5, gt=0, description="How often a run forwards new spans and counts findings"
    )
    settle_timeout_s: float = Field(
        default=30.0, ge=0, description="After a run, wait this long for sensing to finish"
    )
    order: list[str] = Field(
        default_factory=list, description="Run-all order; empty = targets.yaml order"
    )
    open_browser: bool = Field(default=True, description="`make demo` opens the Demo page")
    release: ModelReleaseConfig = Field(default_factory=ModelReleaseConfig)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="forbid",
        validate_assignment=True,
    )

    storage: StorageConfig = Field(default_factory=StorageConfig)
    queue: QueueConfig = Field(default_factory=QueueConfig)
    compute: ComputeConfig = Field(default_factory=ComputeConfig)
    models: ModelsConfig = Field(default_factory=ModelsConfig)
    proxy: ProxyConfig = Field(default_factory=ProxyConfig)
    scanner: ScannerConfig = Field(default_factory=ScannerConfig)
    harness: HarnessConfig = Field(default_factory=HarnessConfig)  # additive (H03)
    claude_code: ClaudeCodeConfig = Field(default_factory=ClaudeCodeConfig)
    retention: RetentionConfig = Field(default_factory=RetentionConfig)
    ingest: IngestConfig = Field(default_factory=IngestConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    collector: CollectorConfig = Field(default_factory=CollectorConfig)
    sdk: SdkConfig = Field(default_factory=SdkConfig)
    demo: DemoConfig = Field(default_factory=DemoConfig)  # additive (M13)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        sources: list[PydanticBaseSettingsSource] = [init_settings, env_settings]
        yaml_file = settings_cls.model_config.get("yaml_file")
        if yaml_file:
            sources.append(YamlConfigSettingsSource(settings_cls, yaml_file=yaml_file))
        return tuple(sources)


def resolve_config_path(path: str | Path | None = None) -> Path | None:
    """``path`` → ``$TELLTALE_CONFIG`` → ``./telltale.config.yaml``; None if nothing exists."""
    if path:
        p = Path(path)
        if not p.is_file():
            raise ConfigError(f"config file not found: {p}")
        return p
    env = os.environ.get(CONFIG_ENV)
    if env:
        p = Path(env)
        if not p.is_file():
            raise ConfigError(f"config file not found: {p} (from ${CONFIG_ENV})")
        return p
    default = Path.cwd() / DEFAULT_CONFIG_FILE
    return default if default.is_file() else None


def overrides_from_pairs(pairs: Iterable[str]) -> dict[str, Any]:
    """Turn CLI flags like ``storage.backend=duckdb`` into a nested override dict."""
    out: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ConfigError(f"expected section.key=value, got {pair!r}")
        dotted, value = pair.split("=", 1)
        keys = [k.strip() for k in dotted.split(".") if k.strip()]
        if not keys:
            raise ConfigError(f"expected section.key=value, got {pair!r}")
        node = out
        for key in keys[:-1]:
            node = node.setdefault(key, {})
        node[keys[-1]] = value
    return out


def load_config(
    path: str | Path | None = None,
    overrides: Mapping[str, Any] | None = None,
    *,
    check_implemented: bool = True,
) -> Settings:
    """Load settings with full precedence. Raises ``ConfigError`` with a readable message."""
    cfg_path = resolve_config_path(path)

    class _Loaded(Settings):
        model_config = SettingsConfigDict(**{**Settings.model_config, "yaml_file": cfg_path})

    try:
        loaded = _Loaded(**dict(overrides or {}))
    except ValidationError as exc:
        raise ConfigError(_format_errors(exc)) from None
    settings = Settings.model_construct(**{k: getattr(loaded, k) for k in Settings.model_fields})
    if check_implemented:
        ensure_implemented(settings)
    return settings


def ensure_implemented(settings: Settings) -> None:
    """Fail fast if a selected backend is a stub in this build."""
    for dotted, available in IMPLEMENTED.items():
        section, key = dotted.split(".")
        value = getattr(getattr(settings, section), key)
        if value not in available:
            raise ConfigError(
                f"{dotted}: '{value}' is not implemented in this build "
                f"(available: {', '.join(sorted(available))})"
            )


def _format_errors(exc: ValidationError) -> str:
    lines = []
    for err in exc.errors()[:8]:
        loc = ".".join(str(x) for x in err["loc"])
        lines.append(f"{loc}: {err['msg']}")
    return "invalid configuration: " + "; ".join(lines)


# --- display ------------------------------------------------------------------------------

_SECRET_KEY = re.compile(r"(key|token|secret|password|passwd)", re.IGNORECASE)
_URL_CREDS = re.compile(r"(?P<scheme>[a-z][a-z0-9+.\-]*://)(?P<user>[^:/@\s]*):[^@/\s]+@", re.I)


def mask_value(key: str, value: Any) -> Any:
    """Mask secrets for display: secret-named keys, URL passwords, known key formats."""
    if isinstance(value, dict):
        return {k: mask_value(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_value(key, v) for v in value]
    if not isinstance(value, str) or not value:
        return value
    if _SECRET_KEY.search(key):
        return "***"
    if _URL_CREDS.search(value):
        return _URL_CREDS.sub(lambda m: f"{m['scheme']}{m['user']}:***@", value)
    return redact(value).text


def masked_dump(settings: Settings) -> dict[str, Any]:
    return mask_value("", settings.model_dump(mode="json"))
