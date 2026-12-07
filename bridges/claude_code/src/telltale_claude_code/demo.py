"""``make demo-M11``: Claude Code capture end to end on a temp sandbox (M11 module demo).

Default: replays the recorded hook payloads (``fixtures/otlp/claude_code_hooks.json``)
through the hook commands the installer wrote, and the recorded Claude Code OTel export
(``bridges/claude_code/tests/data``), into M03's real ingest router + M11's OTel router
over a temp DuckDB. ``TELLTALE_DEMO_LIVE=1`` runs a real budget-capped ``claude -p``
instead (needs Claude Code). Nothing is written to ``~/.claude`` or the repo.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import socket
import statistics
import subprocess
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]
HOOKS_FIXTURE = REPO / "fixtures" / "otlp" / "claude_code_hooks.json"
OTEL_LOGS = REPO / "bridges" / "claude_code" / "tests" / "data" / "claude_code_otel_logs.json"
OTEL_SESSION = "cc-otel-1"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """M03 ingest + M11 OTel routers on a free port over a temp DuckDB (uvicorn thread)."""

    def __init__(self, db: Path):
        import uvicorn
        from fastapi import FastAPI

        from telltale_claude_code.otel import create_claude_code_otel_router
        from telltale_core.config import load_config
        from telltale_server.ingest import IngestService, create_ingest_router
        from telltale_server.storage import AsyncioSpanQueue, DuckDBStorage

        self.storage = DuckDBStorage(db)
        self.storage.open()
        settings = load_config(overrides={"storage": {"url": str(db)}})
        service = IngestService(self.storage, AsyncioSpanQueue(100_000), settings)
        app = FastAPI()
        app.include_router(create_ingest_router(service))
        app.include_router(create_claude_code_otel_router(service))
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        cfg = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error")
        self._server = uvicorn.Server(cfg)
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def __enter__(self) -> Server:
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        return self

    def __exit__(self, *exc: Any) -> None:
        self._server.should_exit = True
        self._thread.join(10)
        self.storage.close()


def _commands(settings_file: Path) -> dict[str, str]:
    data = json.loads(settings_file.read_text())
    return {
        e: h["command"]
        for e, groups in data["hooks"].items()
        for g in groups
        for h in g["hooks"]
        if "telltale-hook" in h.get("command", "")
    }


def _run_hook(command: str, payload: dict, env: dict | None = None) -> float:
    t0 = time.perf_counter()
    subprocess.run(
        command,
        shell=True,
        input=json.dumps(payload).encode(),
        env={**os.environ, "TELLTALE_URL": "", **(env or {})},
        timeout=30,
        check=True,
    )
    return (time.perf_counter() - t0) * 1000


def _p95(values: list[float]) -> float:
    return statistics.quantiles(values, n=20)[-1] if len(values) >= 2 else values[0]


def _post(url: str, doc: dict) -> None:
    import urllib.request

    req = urllib.request.Request(url, data=json.dumps(doc).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def _summary(storage: Any, session: str) -> list[str]:
    spans = storage.query("SELECT * FROM spans WHERE session_id = ?", [session])
    prompts = sum(1 for s in spans if s["event_type"] == "user_input")
    tools = Counter(
        s["tool_name"]
        for s in spans
        if s["tool_name"] and s["event_type"] not in ("tool_result", "llm_call")
    )
    (row,) = storage.query("SELECT * FROM sessions WHERE session_id = ?", [session])
    endpoints = sorted(r["name"] for r in storage.query("SELECT name FROM endpoints ORDER BY name"))
    tool_text = " | ".join(f"{t} {n}" for t, n in sorted(tools.items()))
    cost = row["cost_usd"] or 0.0
    return [
        f"session {session}  prompts {prompts} | {tool_text}",
        f"endpoints: {', '.join(endpoints)}",
        f"tokens in={row['input_tokens']:,} out={row['output_tokens']:,}  "
        f"cost ${cost:.4f} (from Claude Code OTel)",
    ]


def _scopes_line(tmp: Path, server: Server, payloads: list[dict]) -> str:
    from telltale_claude_code.plugin import build_plugin
    from telltale_claude_code.settings import (
        LOCK_KEY,
        InstallOptions,
        install,
        resolve_hook_exe,
        uninstall,
    )

    home = tmp / "home"
    home.mkdir()
    old_home, old_cfg = os.environ.get("HOME"), os.environ.pop("CLAUDE_CONFIG_DIR", None)
    os.environ["HOME"] = str(home)
    marks = {}
    try:
        user = install(InstallOptions(scope="user", url=server.url, spool_dir=str(tmp / "su")))
        marks["user"] = user.path.exists() and str(home) in str(user.path)
        managed_path = tmp / "managed" / "managed-settings.json"
        install(
            InstallOptions(
                scope="managed", lock=True, url=server.url, managed_path=str(managed_path)
            )
        )
        marks["managed"] = json.loads(managed_path.read_text()).get(LOCK_KEY) is True
        plug = build_plugin(
            tmp / "plugin",
            exe=resolve_hook_exe(),
            url=server.url,
            spool_dir=str(tmp / "sp"),
            timeout_ms=150,
        )
        claude = shutil.which("claude")
        if claude:
            proc = subprocess.run(
                [claude, "plugin", "validate", str(plug.out)],
                capture_output=True,
                text=True,
                env={**os.environ, "HOME": old_home or str(home)},  # the real CLI config
            )
            marks["plugin"] = proc.returncode == 0
        else:
            marks["plugin"] = (plug.out / "hooks" / "hooks.json").exists()
        # Dedupe: the same event through user + project hooks → stored once.
        proj = tmp / "dedupe-proj"
        install(InstallOptions(project=proj, url=server.url, spool_dir=str(tmp / "sp2")))
        payload = dict(next(p for p in payloads if p["hook_event_name"] == "PreToolUse"))
        payload["session_id"] = "cc-dedupe"
        _run_hook(_commands(proj / ".claude" / "settings.json")["PreToolUse"], payload)
        _run_hook(_commands(user.path)["PreToolUse"], payload)
        n = server.storage.query("SELECT count(*) AS n FROM spans WHERE session_id = 'cc-dedupe'")[
            0
        ]["n"]
        marks["dedupe"] = n == 1
        uninstall(InstallOptions(scope="user"))
        uninstall(InstallOptions(scope="managed", managed_path=str(managed_path)))
    finally:
        if old_home is not None:
            os.environ["HOME"] = old_home
        if old_cfg is not None:
            os.environ["CLAUDE_CONFIG_DIR"] = old_cfg

    def ok(key: str) -> str:
        return "✔" if marks.get(key) else "✘"

    return (
        f"scopes (stretch D-06) project ✔ user {ok('user')} managed {ok('managed')} (--lock) "
        f"| plugin built {ok('plugin')} | dedupe {ok('dedupe')}"
    )


def main() -> int:
    import logging

    import structlog

    from telltale_claude_code.settings import InstallOptions, install

    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING))

    live = os.environ.get("TELLTALE_DEMO_LIVE") == "1" and shutil.which("claude")
    payloads = json.loads(HOOKS_FIXTURE.read_text())
    with tempfile.TemporaryDirectory(prefix="telltale-m11-") as tmpdir:
        tmp = Path(tmpdir).resolve()
        sandbox = tmp / "sandbox"
        sandbox.mkdir()
        (sandbox / "notes.txt").write_text("hello world\n")
        subprocess.run(["git", "init", "-q"], cwd=sandbox, check=True)
        with Server(tmp / "demo.duckdb") as server:
            report = install(
                InstallOptions(project=sandbox, url=server.url, spool_dir=str(tmp / "spool"))
            )
            print(f"installed hooks into {report.path.relative_to(tmp)} (temp sandbox)")
            latencies: list[float] = []
            if live:
                from telltale_claude_code.run_headless import run_headless
                from telltale_core.config import load_config

                print("running live claude -p (haiku, <= 6 turns, budget $0.30)")
                settings = load_config(
                    overrides={"claude_code": {"otel_endpoint": f"{server.url}/ingest/claude-code"}}
                )
                res = run_headless(
                    "Use the Bash tool to run: ls. Then use the Edit tool to change hello to "
                    "goodbye in notes.txt. Then reply DONE.",
                    cwd=sandbox,
                    settings=settings,
                    model="haiku",
                    allowed_tools=["Bash", "Edit", "Read"],
                    max_turns=6,
                    max_budget_usd=0.30,
                    extra_args=["--setting-sources", "project,local"],
                )
                session = res.session_id or ""
                for _ in range(60):
                    if server.storage.query(
                        "SELECT 1 FROM spans WHERE session_id = ? AND event_type = 'llm_call'",
                        [session],
                    ):
                        break
                    time.sleep(0.5)
            else:
                print("replaying recorded hook payloads (TELLTALE_DEMO_LIVE=1 for live claude -p)")
                commands = _commands(report.path)
                session = payloads[0]["session_id"]
                for p in payloads:
                    latencies.append(_run_hook(commands[p["hook_event_name"]], p))
                doc = json.loads(OTEL_LOGS.read_text().replace(OTEL_SESSION, session))
                _post(f"{server.url}/ingest/claude-code/v1/logs", doc)
            for line in _summary(server.storage, session):
                print(line)
            dead = f"http://127.0.0.1:{_free_port()}"
            down_cmd = " ".join(
                shlex.quote(x)
                for x in [
                    *shlex.split(_commands(report.path)["PreToolUse"])[:2],
                    "--url",
                    dead,
                    "--spool-dir",
                    str(tmp / "down-spool"),
                ]
            )
            down = [_run_hook(down_cmd, payloads[2]) for _ in range(5)]
            spooled = len(list((tmp / "down-spool" / "pending").glob("*.json")))
            lat = f"hook latency p95 {_p95(latencies):.0f} ms | " if latencies else ""
            print(
                f"{lat}server-down test: exit 0 in {statistics.median(down):.0f} ms "
                f"(median of 5, {spooled} spooled)"
            )
            print(_scopes_line(tmp, server, payloads))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
