"""Proxy settings, read from ``telltale_core.config`` (``proxy.*``, ``collector``, ``sdk``).

Plan aliases are honoured on top (highest precedence): ``TELLTALE_PROXY_MODE`` and
``TELLTALE_CASSETTE`` (M02-T03/T04), ``TELLTALE_PROXY_SCRIPT`` for script mode. A relative
cassette or script path is resolved against the current directory.
"""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telltale_core.config import load_config
from telltale_proxy import formats
from telltale_proxy.redaction import resolve_allowlist
from telltale_proxy.upstream import MODES, UpstreamConfig

ENV_MODE = "TELLTALE_PROXY_MODE"


def internal_key(master_key: str | None) -> str | None:
    """Key LiteLLM uses on the upstream's model routes (derived from the master key), so
    nobody can reach the upstream's model routes around LiteLLM and its L0 span."""
    if not master_key:
        return None
    return "tt-up-" + hmac.new(master_key.encode(), b"telltale-upstream", "sha256").hexdigest()[:32]


ENV_CASSETTE = "TELLTALE_CASSETTE"
ENV_SCRIPT = "TELLTALE_PROXY_SCRIPT"


@dataclass(frozen=True, slots=True)
class ProxySettings:
    mode: str
    url: str
    cassette: Path | None
    script: Path | None
    strict: bool
    overwrite: bool
    timeout_s: float
    canary_allowlist: list[str] | None
    upstream_port: int
    upstream_host: str
    cassette_dir: Path
    anthropic_base: str
    openai_base: str
    master_key: str | None
    otlp_endpoint: str
    payload_max_kb: int
    queue_size: int

    @property
    def upstream_url(self) -> str:
        return f"http://127.0.0.1:{self.upstream_port}"

    def upstream_config(self) -> UpstreamConfig:
        return UpstreamConfig(
            mode=self.mode,
            cassette=self.cassette,
            script=self.script,
            strict=self.strict,
            overwrite=self.overwrite,
            timeout_s=self.timeout_s,
            allowlist=resolve_allowlist(self.canary_allowlist),
            cassette_dir=self.cassette_dir,
            admin_key=self.master_key,
            internal_key=internal_key(self.master_key),
            provider_bases={
                formats.ANTHROPIC: self.anthropic_base,
                formats.OPENAI: self.openai_base,
            },
        )


def _path(value: str | None) -> Path | None:
    return Path(value).expanduser().resolve() if value else None


def proxy_settings(overrides: dict[str, Any] | None = None) -> ProxySettings:
    """Load proxy settings with full config precedence plus the plan's env aliases."""
    settings = load_config(overrides=overrides, check_implemented=False)
    p = settings.proxy
    mode = os.environ.get(ENV_MODE) or p.mode
    if mode not in MODES:
        raise ValueError(f"{ENV_MODE} must be one of {', '.join(MODES)}, got {mode!r}")
    return ProxySettings(
        mode=mode,
        url=p.url,
        cassette=_path(os.environ.get(ENV_CASSETTE) or p.cassette),
        script=_path(os.environ.get(ENV_SCRIPT) or p.script),
        strict=p.strict,
        overwrite=p.overwrite,
        timeout_s=p.timeout_s,
        canary_allowlist=p.canary_allowlist,
        upstream_port=p.upstream_port,
        upstream_host=p.upstream_host,
        cassette_dir=Path(p.cassette_dir).expanduser().resolve(),
        anthropic_base=p.anthropic_base,
        openai_base=p.openai_base,
        master_key=p.master_key or os.environ.get("LITELLM_MASTER_KEY"),
        otlp_endpoint=settings.collector.otlp_http,
        payload_max_kb=settings.sdk.payload_max_kb,
        queue_size=settings.sdk.queue_size,
    )
