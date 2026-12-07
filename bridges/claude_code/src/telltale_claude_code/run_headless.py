"""Run Claude Code headless (``claude -p``) with Telltale capture (M11-T05).

Used by M12 scenarios and M13 jobs. Everything comes from ``claude_code.*`` config:
``mode`` (headless | interactive), ``model``, ``allowed_tools``, ``max_turns``,
``max_budget_usd``, ``permission_mode``, ``cli``; arguments override config.

- Headless: ``claude -p <task> --output-format json [--model M] [--allowedTools ...]
  --max-turns N [--max-budget-usd X] [--permission-mode P]``, stdin closed, JSON result
  parsed (session ID, cost, turns, result text).
- Interactive (``claude_code.mode: interactive``): ``claude <task>`` attached to the
  terminal, for local exploration; no JSON result.
- The OTel environment Claude Code needs to export tokens and cost to Telltale is added to
  the child's environment (project-scope settings can't carry it, M11-D5).
- The CLI is resolved before anything runs: missing → ``ClaudeCodeNotInstalled`` with an
  install hint (fails in milliseconds).

CLI: ``python -m telltale_claude_code.run_headless "<task>" [--cwd DIR] [--model M]
[--allowed-tools Bash,Edit] [--max-turns N] [--max-budget-usd X] [--config F] [--set k=v]``.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_core.config import Settings, load_config, overrides_from_pairs

INSTALL_HINT = (
    "Claude Code CLI not found ({cli!r}). Install it: "
    "`curl -fsSL https://claude.ai/install.sh | bash` or "
    "`npm install -g @anthropic-ai/claude-code`, then check `claude --version`; "
    "or point claude_code.cli at the executable"
)


class ClaudeCodeNotInstalled(RuntimeError):
    """The configured Claude Code executable doesn't exist."""


@dataclass
class HeadlessResult:
    returncode: int
    command: list[str]
    duration_s: float
    session_id: str | None = None
    result: str | None = None
    is_error: bool = False
    num_turns: int | None = None
    total_cost_usd: float | None = None
    model_usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] | None = None
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.is_error


def resolve_cli(cli: str) -> str:
    """Absolute path of the Claude Code executable, or ClaudeCodeNotInstalled."""
    path = shutil.which(cli) if os.sep not in cli else (cli if os.access(cli, os.X_OK) else None)
    if not path or not Path(path).is_file():
        raise ClaudeCodeNotInstalled(INSTALL_HINT.format(cli=cli))
    return str(Path(path).absolute())


def headless_env(settings: Settings, base: dict[str, str] | None = None) -> dict[str, str]:
    """Child environment: ``base`` (default os.environ) + Claude Code OTel export settings."""
    from telltale_claude_code.cli import otel_endpoint
    from telltale_claude_code.settings import otel_env

    env = dict(os.environ if base is None else base)
    env.update(otel_env(otel_endpoint(settings)))
    return env


def build_command(
    task: str,
    settings: Settings,
    *,
    cli_path: str,
    model: str | None = None,
    allowed_tools: list[str] | None = None,
    max_turns: int | None = None,
    max_budget_usd: float | None = None,
    permission_mode: str | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    cc = settings.claude_code
    model = model or cc.model
    tools = cc.allowed_tools if allowed_tools is None else allowed_tools
    turns = max_turns or cc.max_turns
    budget = cc.max_budget_usd if max_budget_usd is None else max_budget_usd
    perm = permission_mode or cc.permission_mode
    if cc.mode == "interactive":
        cmd = [cli_path]
    else:
        cmd = [cli_path, "-p", "--output-format", "json", "--max-turns", str(turns)]
        if budget is not None:
            cmd += ["--max-budget-usd", f"{budget:g}"]
    if model:
        cmd += ["--model", model]
    if tools:
        cmd += ["--allowedTools", ",".join(tools)]
    if perm:
        cmd += ["--permission-mode", perm]
    cmd += list(extra_args or [])
    cmd += ["--", task]
    return cmd


def parse_result(stdout: str) -> dict[str, Any] | None:
    """The JSON result object from ``--output-format json`` (last JSON line wins)."""
    text = stdout.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except ValueError:
        pass
    for line in reversed(text.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def run_headless(
    task: str,
    *,
    cwd: str | Path,
    settings: Settings | None = None,
    model: str | None = None,
    allowed_tools: list[str] | None = None,
    max_turns: int | None = None,
    max_budget_usd: float | None = None,
    permission_mode: str | None = None,
    extra_args: list[str] | None = None,
    env: dict[str, str] | None = None,
    timeout_s: float = 600,
) -> HeadlessResult:
    """Run one Claude Code task in ``cwd``. Raises ClaudeCodeNotInstalled before running."""
    settings = settings or load_config()
    cli_path = resolve_cli(settings.claude_code.cli)
    cmd = build_command(
        task,
        settings,
        cli_path=cli_path,
        model=model,
        allowed_tools=allowed_tools,
        max_turns=max_turns,
        max_budget_usd=max_budget_usd,
        permission_mode=permission_mode,
        extra_args=extra_args,
    )
    child_env = headless_env(settings, env)
    started = time.monotonic()
    if settings.claude_code.mode == "interactive":
        rc = subprocess.call(cmd, cwd=str(cwd), env=child_env)
        return HeadlessResult(rc, cmd, time.monotonic() - started)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=child_env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    data = parse_result(proc.stdout)
    res = HeadlessResult(
        returncode=proc.returncode,
        command=cmd,
        duration_s=time.monotonic() - started,
        raw=data,
        stderr=proc.stderr[-4000:],
    )
    if data:
        res.session_id = data.get("session_id")
        res.result = data.get("result") if isinstance(data.get("result"), str) else None
        res.is_error = bool(data.get("is_error")) or data.get("subtype", "success") != "success"
        res.num_turns = data.get("num_turns")
        res.total_cost_usd = data.get("total_cost_usd")
        res.model_usage = data.get("modelUsage") or {}
    else:
        res.is_error = True
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="run_headless", description=__doc__.split("\n")[0])
    ap.add_argument("task")
    ap.add_argument("--cwd", default=".")
    ap.add_argument("--model")
    ap.add_argument("--allowed-tools", help="comma-separated, e.g. Bash,Edit,Read")
    ap.add_argument("--max-turns", type=int)
    ap.add_argument("--max-budget-usd", type=float)
    ap.add_argument("--permission-mode")
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], dest="set_")
    args = ap.parse_args(argv)
    settings = load_config(args.config, overrides_from_pairs(args.set_))
    tools = [t.strip() for t in args.allowed_tools.split(",")] if args.allowed_tools else None
    try:
        res = run_headless(
            args.task,
            cwd=args.cwd,
            settings=settings,
            model=args.model,
            allowed_tools=tools,
            max_turns=args.max_turns,
            max_budget_usd=args.max_budget_usd,
            permission_mode=args.permission_mode,
        )
    except ClaudeCodeNotInstalled as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 127
    summary = {
        "ok": res.ok,
        "session_id": res.session_id,
        "num_turns": res.num_turns,
        "total_cost_usd": res.total_cost_usd,
        "duration_s": round(res.duration_s, 2),
        "result": res.result,
    }
    print(json.dumps(summary, indent=1))
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
