"""M11-T06 (stretch, D-06): install scopes, --lock, plugin, absolute paths, event-ID dedupe.

User scope uses a temporary HOME; managed scope uses ``claude_code.managed_settings_path``
pointed at a temp dir. Nothing touches the real ``~/.claude`` or a system directory.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from telltale_claude_code.cli import app
from telltale_claude_code.settings import (
    HOOK_EVENTS,
    LOCK_KEY,
    InstallOptions,
    install,
    managed_settings_default,
)

runner = CliRunner()
USER_EXISTING = {
    "env": {"MY_VAR": "1", "OTEL_LOGS_EXPORTER": "console"},
    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]},
    "model": "opus",
}
CLAUDE = shutil.which("claude")


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return home


def _cli(*args: str, url: str = "http://127.0.0.1:9", managed: Path | None = None):
    sets = ["--set", f"claude_code.server_url={url}"]
    if managed is not None:
        sets += ["--set", f"claude_code.managed_settings_path={managed}"]
    return runner.invoke(app, [*args, *sets])


def _commands(settings: dict) -> dict[str, str]:
    return {
        event: h["command"]
        for event, groups in settings["hooks"].items()
        for g in groups
        for h in g["hooks"]
        if "telltale-hook" in h.get("command", "")
    }


def _replay(command: str, payload: dict, env: dict | None = None) -> None:
    """Run a hook command exactly as Claude Code does (through a shell, payload on stdin)."""
    subprocess.run(
        command,
        shell=True,
        input=json.dumps(payload).encode(),
        env={**os.environ, **(env or {})},
        timeout=30,
        check=True,
    )


def _pre_tool_use(hook_payloads) -> dict:
    return next(p for p in hook_payloads if p["hook_event_name"] == "PreToolUse")


def test_M11_T06_G1_user_scope_with_temp_home_keeps_existing_hooks(home):
    """--scope user merges into $HOME/.claude/settings.json, keeping user hooks and env."""
    path = home / ".claude" / "settings.json"
    path.parent.mkdir()
    path.write_text(json.dumps(USER_EXISTING))
    result = _cli("install", "--scope", "user")
    assert result.exit_code == 0, result.output
    assert str(path) in result.output
    data = json.loads(path.read_text())
    assert data["model"] == "opus"
    assert data["hooks"]["Stop"][0] == USER_EXISTING["hooks"]["Stop"][0]
    assert set(_commands(data)) == set(HOOK_EVENTS)
    # User scope carries the OTel env (Claude Code honours env from user settings).
    assert data["env"]["MY_VAR"] == "1"
    assert data["env"]["CLAUDE_CODE_ENABLE_TELEMETRY"] == "1"
    assert data["env"]["OTEL_LOGS_EXPORTER"] == "otlp"


def test_M11_T06_G2_managed_scope_with_lock(tmp_path):
    """--scope managed writes valid managed settings at the configured path; --lock sets
    allowManagedHooksOnly."""
    managed = tmp_path / "ClaudeCode" / "managed-settings.json"
    result = _cli("install", "--scope", "managed", "--lock", managed=managed)
    assert result.exit_code == 0, result.output
    assert "allowManagedHooksOnly" in result.output
    data = json.loads(managed.read_text())
    assert data[LOCK_KEY] is True
    assert set(_commands(data)) == set(HOOK_EVENTS)
    assert data["env"]["OTEL_EXPORTER_OTLP_ENDPOINT"]
    # OS defaults (verified against the managed-settings docs).
    assert managed_settings_default("darwin") == (
        "/Library/Application Support/ClaudeCode/managed-settings.json"
    )
    assert managed_settings_default("linux") == "/etc/claude-code/managed-settings.json"
    assert managed_settings_default("win32").endswith(r"ClaudeCode\managed-settings.json")


def test_M11_T06_G3_plugin_builds_validates_and_replays_to_ingest(
    live_ingest, hook_payloads, tmp_path
):
    """Built plugin passes the format check; a payload through its hooks reaches ingest."""
    out = tmp_path / "plugin"
    result = _cli("plugin", "build", "--out", str(out), url=live_ingest.url)
    assert result.exit_code == 0, result.output
    manifest = json.loads((out / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "telltale-capture"
    assert manifest["userConfig"]["server_url"]["default"] == live_ingest.url
    hooks_doc = json.loads((out / "hooks" / "hooks.json").read_text())
    assert set(hooks_doc["hooks"]) == set(HOOK_EVENTS)  # wrapped in {"hooks": {...}}
    if CLAUDE:
        proc = subprocess.run(
            [CLAUDE, "plugin", "validate", str(out)], capture_output=True, text=True, timeout=60
        )
        assert proc.returncode == 0 and "Validation passed" in proc.stdout, proc.stdout
    payload = _pre_tool_use(hook_payloads)
    _replay(_commands(hooks_doc)["PreToolUse"], payload, env={"TELLTALE_URL": ""})
    assert [p for p, _ in live_ingest.requests] == ["/ingest/hook"]
    assert live_ingest.endpoint_names() == ["claude-code › Bash"]


def test_M11_T06_G3b_plugin_server_url_option_overrides_default(
    live_ingest, hook_payloads, tmp_path
):
    """Extra: the plugin's server_url option (CLAUDE_PLUGIN_OPTION_SERVER_URL) wins over the
    built-in default."""
    out = tmp_path / "plugin"
    assert _cli("plugin", "build", "--out", str(out), url="http://127.0.0.1:9").exit_code == 0
    hooks_doc = json.loads((out / "hooks" / "hooks.json").read_text())
    env = {"TELLTALE_URL": "", "CLAUDE_PLUGIN_OPTION_SERVER_URL": live_ingest.url}
    _replay(_commands(hooks_doc)["PreToolUse"], _pre_tool_use(hook_payloads), env=env)
    assert live_ingest.endpoint_names() == ["claude-code › Bash"]


def test_M11_T06_G4_hook_commands_use_existing_absolute_path(home, tmp_path):
    """Every scope (and the plugin) writes an absolute telltale-hook path that exists."""
    project = tmp_path / "proj"
    managed = tmp_path / "managed" / "managed-settings.json"
    assert _cli("install", "--project", str(project)).exit_code == 0
    assert _cli("install", "--scope", "user").exit_code == 0
    assert _cli("install", "--scope", "managed", managed=managed).exit_code == 0
    assert _cli("plugin", "build", "--out", str(tmp_path / "plug")).exit_code == 0
    files = [
        project / ".claude" / "settings.json",
        home / ".claude" / "settings.json",
        managed,
        tmp_path / "plug" / "hooks" / "hooks.json",
    ]
    for f in files:
        commands = _commands(json.loads(f.read_text()))
        assert len(commands) == len(HOOK_EVENTS), f
        for command in commands.values():
            exe = shlex.split(command)[0]
            assert Path(exe).is_absolute() and Path(exe).exists() and os.access(exe, os.X_OK)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_M11_T06_B1_managed_without_write_permission(tmp_path):
    """No write permission → clear error naming the path, suggesting admin/MDM; no change."""
    locked = tmp_path / "Library" / "ClaudeCode"
    locked.mkdir(parents=True)
    managed = locked / "managed-settings.json"
    managed.write_text('{"model": "sonnet"}')
    locked.chmod(0o500)
    managed.chmod(0o400)
    try:
        result = _cli("install", "--scope", "managed", "--lock", managed=managed)
        assert result.exit_code == 1
        out = " ".join(result.output.split())  # rich may wrap long lines
        assert "managed-settings.json" in out
        assert "administrator" in out and "MDM" in out
        assert "nothing was changed" in out
        assert managed.read_text() == '{"model": "sonnet"}'
        assert sorted(p.name for p in locked.iterdir()) == ["managed-settings.json"]
    finally:
        locked.chmod(0o700)
        managed.chmod(0o600)


def test_M11_T06_B2_uninstall_user_and_managed_restore_exactly(home, tmp_path):
    """uninstall --scope user|managed removes only Telltale entries; originals restored."""
    user = home / ".claude" / "settings.json"
    user.parent.mkdir()
    user_original = json.dumps(USER_EXISTING, indent=3) + "\n"
    user.write_text(user_original)
    managed = tmp_path / "m" / "managed-settings.json"
    managed.parent.mkdir()
    managed_original = (
        '{\n "permissions": {"deny": ["WebFetch"]},\n "allowManagedHooksOnly": false\n}'
    )
    managed.write_text(managed_original)

    assert _cli("install", "--scope", "user").exit_code == 0
    assert _cli("install", "--scope", "managed", "--lock", managed=managed).exit_code == 0
    assert json.loads(user.read_text())["env"]["OTEL_LOGS_EXPORTER"] == "otlp"
    assert json.loads(managed.read_text())[LOCK_KEY] is True

    assert _cli("uninstall", "--scope", "user").exit_code == 0
    assert _cli("uninstall", "--scope", "managed", managed=managed).exit_code == 0
    assert user.read_text() == user_original  # env value "console" restored too
    assert managed.read_text() == managed_original  # lock back to false
    assert sorted(p.name for p in user.parent.iterdir()) == ["settings.json"]
    assert sorted(p.name for p in managed.parent.iterdir()) == ["managed-settings.json"]


def test_M11_T06_B3_same_event_from_user_and_project_scope_stored_once(
    live_ingest, hook_payloads, home, tmp_path
):
    """Hooks at user and project scope both fire for one event → stored once."""
    project = tmp_path / "proj"
    install(InstallOptions(project=project, url=live_ingest.url, spool_dir=str(tmp_path / "s1")))
    install(InstallOptions(scope="user", url=live_ingest.url, spool_dir=str(tmp_path / "s2")))
    project_cmd = _commands(json.loads((project / ".claude" / "settings.json").read_text()))
    user_cmd = _commands(json.loads((home / ".claude" / "settings.json").read_text()))
    for event in ("UserPromptSubmit", "PreToolUse", "PostToolUse"):
        payload = next(p for p in hook_payloads if p["hook_event_name"] == event)
        _replay(project_cmd[event], payload)
        _replay(user_cmd[event], payload)
    assert len([p for p, _ in live_ingest.requests if p == "/ingest/hook"]) == 6
    spans = live_ingest.spans("cc-7f2a")
    assert len(spans) == 3
    assert len({s["span_id"] for s in spans}) == 3
    (ep,) = live_ingest.storage.query(
        "SELECT endpoint_id, calls FROM endpoints WHERE name = ?", ["claude-code › Bash"]
    )
    # Pre + Post of one Bash call, each counted once (not twice for the two scopes).
    assert ep["calls"] == len([s for s in spans if s["endpoint_id"] == ep["endpoint_id"]]) == 2


@pytest.mark.sandbox
@pytest.mark.skipif(CLAUDE is None, reason="Claude Code CLI not installed")
def test_M11_T06_G3c_real_claude_code_with_built_plugin(live_ingest, tmp_path):
    """Extra (sandbox): a real `claude -p --plugin-dir <built plugin>` session is captured."""
    from telltale_claude_code.run_headless import run_headless
    from telltale_core.config import load_config

    out = tmp_path / "plugin"
    assert _cli("plugin", "build", "--out", str(out), url=live_ingest.url).exit_code == 0
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    res = run_headless(
        "Use the Bash tool to run: ls. Then reply with the single word DONE.",
        cwd=repo,
        settings=load_config(),
        model="haiku",
        allowed_tools=["Bash"],
        max_turns=4,
        max_budget_usd=0.2,
        extra_args=["--setting-sources", "project,local", "--plugin-dir", str(out)],
        env={**os.environ, "TELLTALE_URL": ""},
        timeout_s=300,
    )
    assert res.ok, (res.stderr, res.raw)
    assert "claude-code › Bash" in live_ingest.endpoint_names()
    assert live_ingest.spans(res.session_id)


def test_M11_T06_default_scope_from_config(home, tmp_path, monkeypatch):
    """Extra: without --scope the scope comes from claude_code.install_scope."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["install", "--set", "claude_code.install_scope=user"])
    assert result.exit_code == 0, result.output
    assert (home / ".claude" / "settings.json").exists()
    assert not (tmp_path / ".claude").exists()
