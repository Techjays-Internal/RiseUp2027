"""Scenario harness for Claude Code + BMAD (live, headless; standard library only).

Claude Code is not instrumented: it is captured by its hooks (M11). This harness writes a
project ``.claude/settings.json`` whose hooks POST every hook payload to the collector's
``/ingest/hook`` (the same payloads M11's bridge sends), then runs Claude Code headless
(``claude -p``, DECISIONS.md D-08) on the BMAD story with a turn and budget cap.

Environment (from ``telltale_server.scenarios.runner``): ``TELLTALE_SCENARIO_RUN``,
``TELLTALE__COLLECTOR__OTLP_HTTP``, ``CLAUDE_BIN``, optional ``CLAUDE_MODEL``,
``CLAUDE_MAX_TURNS``, ``CLAUDE_MAX_BUDGET_USD``.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

RUN = json.loads(Path(os.environ["TELLTALE_SCENARIO_RUN"]).read_text())
COLLECTOR = os.environ["TELLTALE__COLLECTOR__OTLP_HTTP"].rstrip("/")
HOOK_EVENTS = ["UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"]


def write_hooks(workspace: Path) -> None:
    command = (
        "curl -s -m 5 -X POST -H 'Content-Type: application/json' --data-binary @- "
        f"{shlex.quote(COLLECTOR + '/ingest/hook')} >/dev/null 2>&1; exit 0"
    )
    hook = [{"matcher": "*", "hooks": [{"type": "command", "command": command}]}]
    settings = {"hooks": {event: hook for event in HOOK_EVENTS}}
    path = workspace / ".claude" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2))


def main() -> int:
    workspace = Path.cwd()
    write_hooks(workspace)
    cmd = [
        os.environ.get("CLAUDE_BIN", "claude"),
        "-p",
        RUN["task"],
        "--output-format",
        "json",
        "--permission-mode",
        "bypassPermissions",
        "--max-turns",
        str(os.environ.get("CLAUDE_MAX_TURNS", "20")),
        "--max-budget-usd",
        str(os.environ.get("CLAUDE_MAX_BUDGET_USD", "1.0")),
    ]
    if os.environ.get("CLAUDE_MODEL"):
        cmd += ["--model", os.environ["CLAUDE_MODEL"]]
    proc = subprocess.run(cmd, cwd=workspace, capture_output=True, text=True, timeout=900)  # noqa: S603
    try:
        out = json.loads(proc.stdout)
        print(f"result: {str(out.get('result', ''))[:1500]}")
        print(f"turns={out.get('num_turns')} cost_usd={out.get('total_cost_usd')}")
    except json.JSONDecodeError:
        print(proc.stdout[-2000:])
    if proc.returncode != 0:
        print(proc.stderr[-2000:], file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
