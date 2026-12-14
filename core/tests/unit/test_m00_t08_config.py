"""M00-T08 — Configuration layer and pluggable backends."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from telltale_core.backends import ComputeRuntime, QueueBackend, SandboxSpec, StorageBackend
from telltale_core.canary import load_canaries
from telltale_core.config import (
    ConfigError,
    Settings,
    load_config,
    mask_value,
    masked_dump,
    overrides_from_pairs,
)

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate from the developer's environment and any telltale.config.yaml in cwd."""
    import os

    for key in list(os.environ):
        if key.startswith("TELLTALE__") or key == "TELLTALE_CONFIG":
            monkeypatch.delenv(key, raising=False)
    monkeypatch.chdir(tmp_path)


def _write_config(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "telltale.config.yaml"
    p.write_text(text)
    return p


def test_M00_T08_G1_defaults_without_file() -> None:
    """M00-T08-G1: defaults load with no config file present."""
    s = load_config()
    assert s.storage.backend == "duckdb"
    assert s.queue.backend == "asyncio"
    assert s.compute.runtime == "docker"
    assert s.proxy.mode == "replay"
    assert s.claude_code.mode == "headless"
    assert s.claude_code.install_scope == "project"
    assert s.models.decision.device == "cpu"
    assert s.retention.payload_days == 7
    assert s.server.host == "127.0.0.1" and s.server.port == 8080


def test_M00_T08_G2_precedence_file_env_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M00-T08-G2: env var overrides file value; CLI flag overrides env var."""
    _write_config(tmp_path, "server:\n  port: 9000\nproxy:\n  mode: live\n")
    assert load_config().server.port == 9000  # file over default (found in cwd)

    monkeypatch.setenv("TELLTALE__SERVER__PORT", "9100")
    s = load_config()
    assert s.server.port == 9100  # env over file
    assert s.proxy.mode == "live"  # untouched file value survives

    s = load_config(overrides=overrides_from_pairs(["server.port=9200"]))
    assert s.server.port == 9200  # flag over env

    monkeypatch.setenv("TELLTALE__MODELS__DECISION__THRESHOLDS__INJECTION", "0.8")
    assert load_config().models.decision.thresholds.injection == 0.8  # deep nesting via env


def test_config_path_lookup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Extra (M00-Q5): --config path, then $TELLTALE_CONFIG, then ./telltale.config.yaml."""
    other = tmp_path / "elsewhere.yaml"
    other.write_text("server:\n  port: 7000\n")
    assert load_config(other).server.port == 7000
    monkeypatch.setenv("TELLTALE_CONFIG", str(other))
    assert load_config().server.port == 7000
    with pytest.raises(ConfigError, match="config file not found"):
        load_config(tmp_path / "missing.yaml")


def test_M00_T08_G3_config_show_masks_secrets(tmp_path: Path) -> None:
    """M00-T08-G3: `telltale config show` masks API keys and URLs with passwords."""
    canary_key = load_canaries()["openai_key"]
    cfg = _write_config(
        tmp_path,
        "storage:\n  url: postgres://telltale:hunter2pass@db:5432/app\n"
        f"proxy:\n  master_key: {canary_key}\n"
        "queue:\n  url: redis://:qpass123@cache:6379/0\n",
    )
    result = subprocess.run(
        [sys.executable, "-m", "telltale_cli.main", "config", "show", "--config", str(cfg)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "hunter2pass" not in out and "qpass123" not in out and canary_key not in out
    assert "postgres://telltale:***@db:5432/app" in out
    assert "master_key: '***'" in out


def test_mask_value_rules() -> None:
    """Extra: secret-named keys, URL credentials and known key formats are masked."""
    aws = load_canaries()["aws_access_key"]
    assert mask_value("api_key", "abc") == "***"
    assert mask_value("url", "mysql://u:p4ss@h/db") == "mysql://u:***@h/db"
    assert aws not in mask_value("note", f"use {aws}")
    assert mask_value("model", "anthropic/model-x") == "anthropic/model-x"
    assert mask_value("token", None) is None
    assert masked_dump(Settings())["storage"]["backend"] == "duckdb"


def test_M00_T08_B1_unknown_backend_lists_valid_values(tmp_path: Path) -> None:
    """M00-T08-B1: storage.backend: mongo fails with the list of valid values."""
    _write_config(tmp_path, "storage:\n  backend: mongo\n")
    with pytest.raises(ConfigError) as info:
        load_config()
    msg = str(info.value)
    assert "storage.backend" in msg
    assert "'duckdb'" in msg and "'postgres'" in msg and "'clickhouse'" in msg


@pytest.mark.parametrize(
    "pair",
    ["compute.runtime=kubernetes", "storage.backend=postgres", "queue.backend=kafka"],
)
def test_M00_T08_B2_stub_backend_fails_at_startup(pair: str) -> None:
    """M00-T08-B2: a stub backend fails at load ("not implemented in this build")."""
    with pytest.raises(ConfigError, match="not implemented in this build"):
        load_config(overrides=overrides_from_pairs([pair]))
    # Still loadable for inspection when explicitly asked not to check.
    load_config(overrides=overrides_from_pairs([pair]), check_implemented=False)


def test_M00_T08_B3_invalid_threshold(tmp_path: Path) -> None:
    """M00-T08-B3: invalid threshold (1.5) in models.decision fails validation."""
    _write_config(tmp_path, "models:\n  decision:\n    thresholds:\n      injection: 1.5\n")
    with pytest.raises(ConfigError, match=r"models\.decision\.thresholds\.injection"):
        load_config()


def test_unknown_key_rejected(tmp_path: Path) -> None:
    """Extra: typos in the config file fail loudly."""
    _write_config(tmp_path, "storage:\n  backnd: duckdb\n")
    with pytest.raises(ConfigError, match="backnd"):
        load_config()


def test_bad_override_pair() -> None:
    """Extra: malformed --set flag is a clear error."""
    with pytest.raises(ConfigError, match="section.key=value"):
        overrides_from_pairs(["storage.backend"])


def test_example_config_documents_every_key() -> None:
    """Extra: telltale.config.example.yaml loads, equals the defaults, and covers every key."""
    example = ROOT / "telltale.config.example.yaml"
    data = YAML(typ="safe").load(example.read_text())

    def keys(d: dict, prefix: str = "") -> set[str]:
        out = set()
        for k, v in d.items():
            path = f"{prefix}{k}"
            out |= keys(v, path + ".") if isinstance(v, dict) else {path}
        return out

    defaults = Settings().model_dump(mode="json")
    assert keys(data) == keys(defaults)
    assert load_config(example).model_dump(mode="json") == defaults


def test_backend_protocols_are_checkable() -> None:
    """Extra: protocols are runtime-checkable; partial implementations don't satisfy them."""

    class NotAQueue:
        def size(self) -> int:
            return 0

    assert not isinstance(NotAQueue(), QueueBackend)
    assert not isinstance(object(), StorageBackend)
    assert not isinstance(object(), ComputeRuntime)
    spec = SandboxSpec(name="t", image="python:3.12", command=["python", "-V"])
    assert spec.mounts == {}
