"""Thin wrapper over the Claude Code CLI in headless mode (`claude -p`).

Uses the user's existing Claude Code sign-in, so no API key is needed. Tools
and MCP servers are switched off: the model only reads the prompt and answers.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field


class LLMError(RuntimeError):
    pass


@dataclass
class CallLog:
    calls: list[dict] = field(default_factory=list)

    def add(self, **kw):
        self.calls.append(kw)

    @property
    def cost_usd(self) -> float:
        return round(sum(c.get("cost_usd") or 0 for c in self.calls), 4)


def _claude_bin() -> str:
    exe = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        raise LLMError("Claude Code CLI not found. Install it and sign in (run `claude` once).")
    return exe


def ask(prompt: str, system: str, model: str, log: CallLog | None = None, label: str = "", timeout: int = 600) -> str:
    cmd = [
        _claude_bin(), "-p",
        "--model", model,
        "--output-format", "json",
        "--tools", "",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--setting-sources", "",
        "--system-prompt", system,
    ]
    # Isolation: no settings, no CLAUDE.md, run from an empty folder, so the
    # repo's own instructions (or the user's) never leak into the prompt.
    iso = os.path.join(tempfile.gettempdir(), "team-sizing-kit-iso")
    os.makedirs(iso, exist_ok=True)
    t0 = time.time()
    last_err = ""
    for attempt in range(3):
        try:
            proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=timeout, cwd=iso)
        except subprocess.TimeoutExpired:
            last_err = f"timed out after {timeout}s"
            continue
        if proc.returncode != 0:
            last_err = (proc.stderr or proc.stdout)[-800:]
            time.sleep(5 * (attempt + 1))
            continue
        try:
            env = json.loads(proc.stdout)
        except json.JSONDecodeError:
            last_err = "CLI did not return JSON: " + proc.stdout[:300]
            continue
        if env.get("is_error"):
            last_err = str(env.get("result"))[:800]
            time.sleep(5 * (attempt + 1))
            continue
        if log is not None:
            log.add(label=label, model=model, seconds=round(time.time() - t0, 1),
                    cost_usd=env.get("total_cost_usd"), usage=env.get("usage", {}).get("output_tokens"))
        return env.get("result", "")
    raise LLMError(f"claude -p failed for {label}: {last_err}")


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def parse_json(text: str):
    """Pull the JSON object out of a model answer (bare or fenced)."""
    m = _FENCE.search(text)
    body = m.group(1) if m else text
    start = body.find("{")
    end = body.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("no JSON object found in the answer")
    return json.loads(body[start:end + 1])
