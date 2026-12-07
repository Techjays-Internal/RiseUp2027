"""M11-T05: headless runner and a real end-to-end Claude Code session.

The ``sandbox`` tests run the real ``claude -p`` (budget-capped, haiku, a few turns) in a
temp git repo with Telltale installed at project scope, posting to M03's real router over a
temp DuckDB. They never touch ``~/.claude`` or a repo's ``.claude/``: hooks are installed
into the temp project, and ``--setting-sources project,local`` keeps the user's own
settings (hooks, plugins) out of the run. Skipped without Claude Code (`make test` excludes
``sandbox``; run them with ``bridges/claude_code/e2e.sh``).

Non-sandbox tests check the runner's command line and fail-fast behaviour.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from telltale_claude_code.run_headless import (
    ClaudeCodeNotInstalled,
    build_command,
    parse_result,
    resolve_cli,
    run_headless,
)
from telltale_claude_code.settings import InstallOptions, install, installed_events
from telltale_core.config import load_config

MODEL = "haiku"
TOOLS = ["Bash", "Edit", "Read"]
MAX_TURNS = 6
BUDGET = 0.30
TASK = (
    "Do exactly these two steps and nothing else. "
    "1) Use the Bash tool to run: ls "
    "2) Use the Edit tool to change the word hello to goodbye in notes.txt. "
    "Then reply with the single word DONE."
)
HAS_CLAUDE = shutil.which(load_config().claude_code.cli) is not None
sandbox = pytest.mark.sandbox
needs_claude = pytest.mark.skipif(not HAS_CLAUDE, reason="Claude Code CLI not installed")


def _settings(**cc):
    return load_config(overrides={"claude_code": cc})


# --- runner (no Claude Code needed) --------------------------------------------------------


def test_M11_T05_runner_command_from_config():
    """Runner builds `claude -p` with configured model, allowed tools, max turns, budget."""
    s = _settings(model="sonnet", allowed_tools=["Bash", "Edit"], max_turns=7, max_budget_usd=0.5)
    cmd = build_command("fix it", s, cli_path="/x/claude")
    assert cmd[:4] == ["/x/claude", "-p", "--output-format", "json"]
    assert cmd[cmd.index("--model") + 1] == "sonnet"
    assert cmd[cmd.index("--allowedTools") + 1] == "Bash,Edit"
    assert cmd[cmd.index("--max-turns") + 1] == "7"
    assert cmd[cmd.index("--max-budget-usd") + 1] == "0.5"
    assert cmd[-2:] == ["--", "fix it"]
    # Arguments override config.
    cmd = build_command("t", s, cli_path="/x/claude", model="haiku", max_turns=2)
    assert cmd[cmd.index("--model") + 1] == "haiku"
    assert cmd[cmd.index("--max-turns") + 1] == "2"


def test_M11_T05_interactive_mode_is_a_config_switch():
    """claude_code.mode: interactive → no -p / JSON output; same model and tools."""
    cmd = build_command("t", _settings(mode="interactive", model="sonnet"), cli_path="/x/claude")
    assert "-p" not in cmd and "--output-format" not in cmd
    assert cmd[cmd.index("--model") + 1] == "sonnet"


def test_M11_T05_parse_result():
    assert parse_result('{"session_id": "s", "num_turns": 2}')["num_turns"] == 2
    assert parse_result('noise\n{"session_id": "s"}\n')["session_id"] == "s"
    assert parse_result("") is None


def test_M11_T05_B2_cli_missing_fails_fast_with_install_hint(tmp_path):
    """Claude Code CLI not installed → fails before running, with an install hint."""
    s = _settings(cli=str(tmp_path / "no-claude"))
    t0 = time.perf_counter()
    with pytest.raises(ClaudeCodeNotInstalled) as exc:
        run_headless("hi", cwd=tmp_path, settings=s)
    assert (time.perf_counter() - t0) < 0.5
    assert "install" in str(exc.value).lower() and "claude_code.cli" in str(exc.value)
    with pytest.raises(ClaudeCodeNotInstalled):
        resolve_cli("definitely-not-a-claude-binary-xyz")
    # The runner's CLI exits 127 with the hint on stderr.
    from telltale_claude_code import run_headless as rh

    assert rh.main(["hi", "--set", f"claude_code.cli={tmp_path / 'no-claude'}"]) == 127


# --- real Claude Code sessions (sandbox) ---------------------------------------------------


def _sandbox_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "sandbox-repo"
    repo.mkdir()
    (repo / "notes.txt").write_text("hello world\n")
    (repo / "README.md").write_text("# sandbox\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    return repo


def _install(repo: Path, url: str, spool: Path) -> None:
    install(InstallOptions(project=repo, url=url, spool_dir=str(spool), timeout_ms=500))
    assert installed_events(repo / ".claude" / "settings.json")


def _run(repo: Path, settings) -> object:
    return run_headless(
        TASK,
        cwd=repo,
        settings=settings,
        model=MODEL,
        allowed_tools=TOOLS,
        max_turns=MAX_TURNS,
        max_budget_usd=BUDGET,
        extra_args=["--setting-sources", "project,local"],
        timeout_s=300,
    )


def _wait(pred, timeout: float = 20.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.25)
    return pred()


@sandbox
@needs_claude
def test_M11_T05_G1_G2_real_session_captured(live_ingest, tmp_path):
    """G1: session, prompt, Bash and Edit spans with claude-code endpoints; G2: the run's
    model, allowed tools and max turns are visible in the captured spans."""
    repo = _sandbox_repo(tmp_path)
    _install(repo, live_ingest.url, tmp_path / "spool")
    settings = _settings(otel_endpoint=f"{live_ingest.url}/ingest/claude-code")
    res = _run(repo, settings)
    assert res.ok, (res.returncode, res.stderr, res.raw)
    sid = res.session_id
    assert sid
    assert "goodbye" in (repo / "notes.txt").read_text()

    # OTel logs are exported every second; wait for the api_request spans.
    assert _wait(lambda: any(s["event_type"] == "llm_call" for s in live_ingest.spans(sid)), 30), (
        "no Claude Code OTel data arrived"
    )
    spans = live_ingest.spans(sid)
    (session,) = live_ingest.storage.query("SELECT * FROM sessions WHERE session_id = ?", [sid])
    assert session["source"] == "claude_code.session_id" and session["agent"] == "claude-code"
    names = live_ingest.endpoint_names()
    assert "claude-code › Bash" in names and "claude-code › Edit" in names
    tools = {s["tool_name"] for s in spans if s["tool_name"]}
    assert {"Bash", "Edit"} <= tools
    assert [s for s in spans if s["event_type"] == "user_input"], "no prompt span"
    # G2: model, allowed tools, max turns.
    llm = [s for s in spans if s["event_type"] == "llm_call" and s["model"]]
    assert llm and all("haiku" in s["model"] for s in llm), {s["model"] for s in llm}
    assert tools <= set(TOOLS), tools
    main_turns = live_ingest.storage.query(
        "SELECT count(*) AS n FROM spans WHERE session_id = ? AND name = ? "
        "AND json_extract_string(extra, '$.\"claude_code.query_source\"') IN ('sdk', 'main')",
        [sid, "claude_code.api_request"],
    )[0]["n"]
    assert 1 <= main_turns <= MAX_TURNS
    assert res.num_turns is not None and res.num_turns <= MAX_TURNS
    assert session["output_tokens"] > 0
    # Assistant text from the transcript reader (Stop hook) is captured too.
    texts = [
        live_ingest.payload(s["payload_hash"]).output_redacted
        for s in spans
        if s["event_type"] == "llm_call" and s["name"] == "claude-code assistant message"
    ]
    assert any("DONE" in (t or "") for t in texts), texts
    assert session["cost_usd"] == pytest.approx(res.total_cost_usd, rel=0.05)


@sandbox
@needs_claude
def test_M11_T05_B1_claude_code_runs_normally_with_server_stopped(tmp_path, h):
    """Telltale server stopped → Claude Code completes the task; events are spooled."""
    repo = _sandbox_repo(tmp_path)
    spool = tmp_path / "spool"
    dead = f"http://127.0.0.1:{h.free_port()}"
    _install(repo, dead, spool)
    settings = _settings(otel_endpoint=f"{dead}/ingest/claude-code")
    res = _run(repo, settings)
    assert res.ok, (res.returncode, res.stderr, res.raw)
    assert "goodbye" in (repo / "notes.txt").read_text()
    pending = sorted((spool / "pending").glob("*.json"))
    events = [json.loads(p.read_text())["hook_event_name"] for p in pending]
    assert {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"} <= set(events)
    # Bring the server up: the next hook call flushes the spool in capture order.
    srv = h.LiveIngest(tmp_path / "late.duckdb").start()
    try:
        from telltale_claude_code import hook

        hook.run(
            ["Stop", "--url", srv.url, "--spool-dir", str(spool), "--timeout-ms", "3000"],
            stdin=json.dumps({"session_id": res.session_id, "hook_event_name": "Stop"}).encode(),
        )
        assert not list((spool / "pending").glob("*.json"))
        assert "claude-code › Bash" in srv.endpoint_names()
    finally:
        srv.close()
