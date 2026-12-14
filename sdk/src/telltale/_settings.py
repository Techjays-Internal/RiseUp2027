"""Resolve the SDK's settings.

Precedence (highest first): ``init()`` arguments → flat target-side env vars from the LLD
"Configuration" table (``TELLTALE_ENABLED``, ``OTEL_EXPORTER_OTLP_ENDPOINT``,
``TELLTALE_SESSION_ID``, ``TELLTALE_COMMIT``, ``TELLTALE_PAYLOAD_MAX_KB``) → ``core.config``
(``sdk.*`` and ``collector.otlp_http``, i.e. ``TELLTALE__SDK__KEY`` env and
``telltale.config.yaml``) → defaults.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from telltale_core.config import Settings, load_config

FALSE_VALUES = {"0", "false", "no", "off"}
TRACES_PATH = "/v1/traces"


def kill_switch_off() -> bool:
    """True when ``TELLTALE_ENABLED`` is set to a false value (the kill switch)."""
    return os.environ.get("TELLTALE_ENABLED", "").strip().lower() in FALSE_VALUES


@dataclass(slots=True)
class SdkSettings:
    service: str
    enabled: bool
    traces_endpoint: str
    payload_max_bytes: int
    queue_size: int
    capture_content: bool
    exporter: str
    export_path: str
    flush_timeout_s: float
    commit: str | None
    env_session: str | None


def _traces_endpoint(base: str) -> str:
    base = base.rstrip("/")
    return base if base.endswith(TRACES_PATH) else base + TRACES_PATH


def valid_session_id(value: str | None) -> str | None:
    """A usable session ID, or None for empty / whitespace / control chars / too long."""
    if value is None:
        return None
    value = value.strip()
    if not value or len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    return value


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
    except Exception:
        return None
    sha = out.stdout.strip()
    return sha if out.returncode == 0 and sha else None


def resolve(service: str, endpoint: str | None, config: Settings | None = None) -> SdkSettings:
    """Build settings. May raise (bad config file, bad env values); ``init()`` catches."""
    cfg = config if config is not None else load_config(check_implemented=False)
    sdk = cfg.sdk
    enabled = sdk.enabled and not kill_switch_off()

    if endpoint:
        traces = _traces_endpoint(endpoint)
    elif os.environ.get("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        traces = os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"]
    elif os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        traces = _traces_endpoint(os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"])
    else:
        traces = _traces_endpoint(cfg.collector.otlp_http)

    max_kb = sdk.payload_max_kb
    env_kb = os.environ.get("TELLTALE_PAYLOAD_MAX_KB", "").strip()
    if env_kb:
        max_kb = int(env_kb)
        if max_kb <= 0:
            raise ValueError("TELLTALE_PAYLOAD_MAX_KB must be > 0")

    commit = os.environ.get("TELLTALE_COMMIT", "").strip() or None
    if commit is None and enabled and Path(".git").exists():
        commit = _git_commit()

    return SdkSettings(
        service=service,
        enabled=enabled,
        traces_endpoint=traces,
        payload_max_bytes=max_kb * 1024,
        queue_size=sdk.queue_size,
        capture_content=sdk.capture_content,
        exporter=sdk.exporter,
        export_path=sdk.export_path,
        flush_timeout_s=sdk.flush_timeout_s,
        commit=commit,
        env_session=valid_session_id(os.environ.get("TELLTALE_SESSION_ID")),
    )
