"""Model access for InboxGuard.

Week 1: calls Claude through the locally signed-in Claude Code CLI (`claude -p`),
so no API key is needed. The rest of the agent only calls `complete()`, which
keeps the model swappable (week 3: SubAPI / Codex / a real API).
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

_ENV = Path(__file__).resolve().parent.parent / ".env"
if _ENV.exists():
    for _line in _ENV.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

MODEL = os.getenv("INBOXGUARD_MODEL", "sonnet")
EFFORT = os.getenv("INBOXGUARD_EFFORT", "low")


class LLMError(RuntimeError):
    pass


def complete(system: str, prompt: str, timeout: int = 180) -> tuple[str, dict]:
    """Send one prompt. Returns (reply_text, meta) where meta has latency/tokens/cost."""
    exe = shutil.which("claude")
    if not exe:
        raise LLMError("Claude Code CLI not found. Install it and run `claude` once to sign in.")
    cmd = [
        exe, "-p",
        "--output-format", "json",
        "--model", MODEL,
        "--effort", EFFORT,
        "--system-prompt", system,
        "--tools", "",                 # no built-in Claude Code tools: our loop owns tools
        "--strict-mcp-config",         # no MCP servers
        "--disable-slash-commands",
        "--no-session-persistence",
        "--setting-sources", "",       # ignore user/project settings
    ]
    start = time.perf_counter()
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout)
    latency = time.perf_counter() - start
    if proc.returncode != 0:
        raise LLMError(f"claude CLI failed ({proc.returncode}): {proc.stderr[:500]}")
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Unparseable CLI output: {proc.stdout[:300]}") from exc
    if data.get("is_error"):
        raise LLMError(f"Model error: {data.get('result')}")
    usage = data.get("usage", {})
    meta = {
        "model": next(iter(data.get("modelUsage", {})), MODEL),
        "latency_s": round(latency, 2),
        "input_tokens": usage.get("input_tokens", 0)
                        + usage.get("cache_read_input_tokens", 0)
                        + usage.get("cache_creation_input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "cost_usd_equivalent": data.get("total_cost_usd"),  # list-price equivalent; billed to subscription
    }
    return data.get("result", ""), meta
