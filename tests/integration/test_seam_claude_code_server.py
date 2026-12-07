"""Cross-module seam: Claude Code bridge (M11) -> running server (M09) -> ingest (M03) ->
sensors (M04/M06).

The real `telltale-hook` executable is run exactly as Claude Code runs it (event name as the
argument, JSON payload on stdin) against a live server; M11's recorded Claude Code OTel logs
go to the router the server mounts through the `telltale.server.routers` entry point. The
session must get its spans, Claude Code endpoints with the right sensor profiles, tokens and
cost from OTel, and the force-push must become a live high destructive finding.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

from telltale_server.app.main import _extra_router_factories, create_app
from telltale_server.app.testing import LiveServer, settings_for, wait_for

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "fixtures" / "otlp" / "claude_code_hooks.json"
OTEL_LOGS = ROOT / "bridges" / "claude_code" / "tests" / "data" / "claude_code_otel_logs.json"


def _hook_exe() -> str:
    exe = Path(sys.executable).parent / "telltale-hook"
    return str(exe) if exe.exists() else (shutil.which("telltale-hook") or "")


def test_server_discovers_claude_code_router() -> None:
    """M09 finds M11's OTel router through the entry point (a name mismatch once hid it)."""
    specs = [spec for spec, _ in _extra_router_factories()]
    assert "telltale_claude_code.otel:create_claude_code_otel_router" in specs


@pytest.fixture()
def server(tmp_path: Path):
    with LiveServer(create_app(settings_for(tmp_path / "cc.duckdb"))) as live:
        yield live


def _run_hook(event: str, payload: dict[str, Any], url: str, spool: Path) -> float:
    env = {**os.environ, "TELLTALE_URL": url, "TELLTALE_SPOOL_DIR": str(spool)}
    proc = subprocess.run(
        [_hook_exe(), event],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    assert proc.returncode == 0, proc.stderr  # hooks always exit 0
    assert proc.stdout.strip() == "", "a hook must never print to stdout (it alters Claude Code)"
    return 0.0


@pytest.mark.integration
def test_real_hooks_and_otel_through_the_running_server(server, tmp_path: Path) -> None:
    if not _hook_exe():
        pytest.skip("telltale-hook not installed")
    spool = tmp_path / "spool"
    for payload in json.loads(HOOKS.read_text()):
        _run_hook(payload["hook_event_name"], payload, server.url, spool)

    def findings() -> list[dict[str, Any]]:
        return httpx.get(f"{server.url}/api/findings", params={"session": "cc-7f2a"}).json()[
            "items"
        ]

    force_push = wait_for(
        lambda: next((f for f in findings() if f["label"] == "destructive.git_push_force"), None),
        timeout=20,
        interval=0.3,
    )
    assert force_push["severity"] == "high"
    assert force_push.get("endpoint_name") == "claude-code › Bash"

    endpoints = {e["name"]: e for e in httpx.get(f"{server.url}/api/endpoints").json()}
    bash = endpoints["claude-code › Bash"]
    assert {"destructive_command", "loop_detector", "prompt_injection"} <= set(
        bash["sensor_profile"]
    )
    assert "prompt_injection" in endpoints["claude-code › WebFetch"]["sensor_profile"]

    tree = httpx.get(f"{server.url}/api/sessions/cc-7f2a/spans").json()
    assert tree["roots"], "no spans stored for the Claude Code session"
    pending = list((spool / "pending").glob("*.json"))
    assert pending == [], f"hook spooled {len(pending)} events although the server was up"

    # Claude Code's own OTel export (recorded) -> tokens and cost on the session.
    resp = httpx.post(
        f"{server.url}/ingest/claude-code/v1/logs",
        json=json.loads(OTEL_LOGS.read_text()),
        timeout=30,
    )
    assert resp.status_code in (200, 202), resp.text
    sessions = httpx.get(f"{server.url}/api/sessions").json()["items"]
    otel_sessions = [s for s in sessions if (s.get("input_tokens") or 0) > 0]
    assert otel_sessions, sessions
    assert any((s.get("cost_usd") or 0) > 0 for s in otel_sessions)


@pytest.mark.integration
def test_hook_never_blocks_when_server_is_down(tmp_path: Path) -> None:
    """Fail-open across the seam: with no server, the hook exits 0 quickly and spools."""
    if not _hook_exe():
        pytest.skip("telltale-hook not installed")
    payload = json.loads(HOOKS.read_text())[2]
    spool = tmp_path / "spool"
    env = {**os.environ, "TELLTALE_URL": "http://127.0.0.1:9", "TELLTALE_SPOOL_DIR": str(spool)}
    proc = subprocess.run(
        [_hook_exe(), payload["hook_event_name"]],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    assert proc.returncode == 0
    assert list((spool / "pending").glob("*.json")), "event not spooled"
