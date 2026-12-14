"""M11-T02: ``telltale claude-code install|uninstall`` on temp projects (never a real .claude)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from telltale_claude_code.cli import app
from telltale_claude_code.settings import (
    HOOK_EVENTS,
    InstallError,
    InstallOptions,
    install,
    installed_events,
    otel_env,
    uninstall,
)

runner = CliRunner()
SETS = ["--set", "claude_code.server_url=http://127.0.0.1:9"]
EXISTING = {
    "permissions": {"allow": ["Bash(ls:*)"]},
    "hooks": {
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "./my-guard.sh"}]}
        ],
        "Notification": [{"hooks": [{"type": "command", "command": "notify-send hi"}]}],
    },
}


def _cli(*args: str):
    return runner.invoke(app, [*args, *SETS])


def _settings_file(project: Path) -> Path:
    return project / ".claude" / "settings.json"


def _telltale_handlers(data: dict, event: str) -> list[dict]:
    return [
        h
        for g in data["hooks"].get(event, [])
        for h in g["hooks"]
        if "telltale-hook" in h.get("command", "")
    ]


def test_M11_T02_G1_install_on_empty_project_creates_valid_settings(tmp_path):
    """Empty project → valid .claude/settings.json with one Telltale hook per event."""
    result = _cli("install", "--project", str(tmp_path))
    assert result.exit_code == 0, result.output
    assert "installed hooks into" in result.output
    data = json.loads(_settings_file(tmp_path).read_text())
    assert set(data["hooks"]) == set(HOOK_EVENTS)
    for event in HOOK_EVENTS:
        (handler,) = _telltale_handlers(data, event)
        assert handler["type"] == "command"
        exe, ev, *rest = handler["command"].split(" ")
        assert Path(exe).is_absolute() and Path(exe).exists()
        assert ev == event
        assert "--url" in rest and rest[rest.index("--url") + 1] == "http://127.0.0.1:9"
        assert isinstance(handler["timeout"], int)
    assert data["hooks"]["PreToolUse"][0]["matcher"] == "*"
    # Project scope: Claude Code ignores OTel exporter vars here, so none are written.
    assert "env" not in data
    assert installed_events(_settings_file(tmp_path)) == list(HOOK_EVENTS)


def test_M11_T02_G1b_otel_env_documented_values(tmp_path):
    """OTel env (CLAUDE_CODE_ENABLE_TELEMETRY=1, OTLP endpoint) via `env` for project scope."""
    result = runner.invoke(app, ["env", "--set", "claude_code.otel_endpoint=http://h:4318/"])
    assert result.exit_code == 0
    assert "export CLAUDE_CODE_ENABLE_TELEMETRY=1" in result.output
    assert "export OTEL_EXPORTER_OTLP_ENDPOINT=http://h:4318" in result.output
    assert "export OTEL_LOGS_EXPORTER=otlp" in result.output
    assert otel_env(None) == {}


def test_M11_T02_G2_install_keeps_existing_hooks(tmp_path):
    """Existing hooks and other keys survive; Telltale's group is appended after them."""
    path = _settings_file(tmp_path)
    path.parent.mkdir()
    path.write_text(json.dumps(EXISTING, indent=4))
    assert _cli("install", "--project", str(tmp_path)).exit_code == 0
    data = json.loads(path.read_text())
    assert data["permissions"] == EXISTING["permissions"]
    assert data["hooks"]["PreToolUse"][0] == EXISTING["hooks"]["PreToolUse"][0]
    assert data["hooks"]["Notification"] == EXISTING["hooks"]["Notification"]
    assert len(_telltale_handlers(data, "PreToolUse")) == 1
    assert len(data["hooks"]["PreToolUse"]) == 2


def test_M11_T02_G3_uninstall_restores_original_exactly(tmp_path):
    """Install then uninstall → byte-identical original; sidecar files cleaned up."""
    path = _settings_file(tmp_path)
    path.parent.mkdir()
    original = json.dumps(EXISTING, indent=4) + "\n\n"  # odd formatting on purpose
    path.write_text(original)
    assert _cli("install", "--project", str(tmp_path)).exit_code == 0
    assert path.with_name("settings.json.telltale-backup").read_text() == original
    result = _cli("uninstall", "--project", str(tmp_path))
    assert result.exit_code == 0, result.output
    assert path.read_text() == original
    assert sorted(p.name for p in path.parent.iterdir()) == ["settings.json"]


def test_M11_T02_G3b_uninstall_after_fresh_install_removes_file(tmp_path):
    """No settings file before install → none after uninstall."""
    assert _cli("install", "--project", str(tmp_path)).exit_code == 0
    assert _cli("uninstall", "--project", str(tmp_path)).exit_code == 0
    assert not _settings_file(tmp_path).exists()
    assert list(_settings_file(tmp_path).parent.iterdir()) == []


def test_M11_T02_G3c_uninstall_keeps_user_edits_made_after_install(tmp_path):
    """Edits made after install are kept; only Telltale entries go."""
    path = _settings_file(tmp_path)
    path.parent.mkdir()
    path.write_text(json.dumps(EXISTING))
    assert _cli("install", "--project", str(tmp_path)).exit_code == 0
    data = json.loads(path.read_text())
    data["model"] = "sonnet"
    path.write_text(json.dumps(data))
    assert _cli("uninstall", "--project", str(tmp_path)).exit_code == 0
    after = json.loads(path.read_text())
    assert after == {**EXISTING, "model": "sonnet"}
    assert path.with_name("settings.json.telltale-backup").exists()  # original kept


def test_M11_T02_B1_invalid_json_refused_nothing_changed(tmp_path):
    """Invalid existing JSON → exit 1 with the parse error; file and folder untouched."""
    path = _settings_file(tmp_path)
    path.parent.mkdir()
    broken = '{"hooks": {,}'
    path.write_text(broken)
    result = _cli("install", "--project", str(tmp_path))
    assert result.exit_code == 1
    assert "not valid JSON" in result.output and "line 1" in result.output
    assert path.read_text() == broken
    assert [p.name for p in path.parent.iterdir()] == ["settings.json"]


def test_M11_T02_B2_install_twice_no_duplicates(tmp_path):
    """Second install changes nothing and adds no duplicate entries."""
    path = _settings_file(tmp_path)
    path.parent.mkdir()
    path.write_text(json.dumps(EXISTING))
    assert _cli("install", "--project", str(tmp_path)).exit_code == 0
    first = path.read_bytes()
    second = _cli("install", "--project", str(tmp_path))
    assert second.exit_code == 0 and "already installed" in second.output
    assert path.read_bytes() == first
    data = json.loads(first)
    for event in HOOK_EVENTS:
        assert len(_telltale_handlers(data, event)) == 1
    # ...and uninstall still restores the original after a double install.
    assert _cli("uninstall", "--project", str(tmp_path)).exit_code == 0
    assert json.loads(path.read_text()) == EXISTING


def test_M11_T02_http_transport_option(tmp_path):
    """Extra: --transport http writes URL hooks; uninstall recognises and removes them."""
    assert _cli("install", "--project", str(tmp_path), "--transport", "http").exit_code == 0
    data = json.loads(_settings_file(tmp_path).read_text())
    handler = data["hooks"]["Stop"][0]["hooks"][0]
    assert handler == {"type": "http", "url": "http://127.0.0.1:9/ingest/hook", "timeout": 2}
    assert _cli("uninstall", "--project", str(tmp_path)).exit_code == 0
    assert not _settings_file(tmp_path).exists()


def test_M11_T02_bad_flags_and_lock_outside_managed(tmp_path):
    """Extra: unknown scope/transport → exit 1; --lock without managed refused, no change."""
    assert _cli("install", "--project", str(tmp_path), "--scope", "team").exit_code == 1
    assert _cli("install", "--project", str(tmp_path), "--transport", "x").exit_code == 1
    result = _cli("install", "--project", str(tmp_path), "--lock")
    assert result.exit_code == 1 and "--lock" in result.output
    assert not (tmp_path / ".claude").exists()
    with pytest.raises(InstallError):
        install(InstallOptions(project=tmp_path, lock=True, hook_exe="/x/telltale-hook"))


def test_M11_T02_status_command(tmp_path):
    """Extra: status reports installed events."""
    assert "not installed" in _cli("status", "--project", str(tmp_path)).output
    install(InstallOptions(project=tmp_path, hook_exe="/x/telltale-hook"))
    assert "installed in" in _cli("status", "--project", str(tmp_path)).output
    uninstall(InstallOptions(project=tmp_path))
    assert not _settings_file(tmp_path).exists()


def test_M11_T02_console_script_via_telltale_cli(tmp_path, h):
    """Extra: the real `telltale claude-code install` console script works end to end."""
    proc = subprocess.run(
        [str(h.VENV_BIN / "telltale"), "claude-code", "install", "--project", str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert installed_events(_settings_file(tmp_path)) == list(HOOK_EVENTS)
