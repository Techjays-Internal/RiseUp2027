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

from agent import faults

_ENV = Path(__file__).resolve().parent.parent / ".env"
if _ENV.exists():
    for _line in _ENV.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

MODEL = os.getenv("INBOXGUARD_MODEL", "sonnet")
EFFORT = os.getenv("INBOXGUARD_EFFORT", "low")
TIMEOUT_S = int(os.getenv("INBOXGUARD_TIMEOUT", "90"))     # one model call
RETRIES = int(os.getenv("INBOXGUARD_RETRIES", "2"))        # extra attempts after a failure
BACKOFF_S = float(os.getenv("INBOXGUARD_BACKOFF", "2"))    # waits 2s, then 4s, ...


class LLMError(RuntimeError):
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


def complete(system: str, prompt: str, timeout: int | None = None) -> tuple[str, dict]:
    """Send one prompt, retrying transient failures with exponential backoff.
    Returns (reply_text, meta); meta has latency/tokens/cost and how many attempts it took."""
    errors = []
    for attempt in range(1, RETRIES + 2):
        try:
            reply, meta = _call_once(system, prompt, timeout or TIMEOUT_S)
            meta["attempts"] = attempt
            if errors:
                meta["retried_after"] = errors
            return reply, meta
        except LLMError as exc:
            errors.append(str(exc)[:200])
            if not exc.retryable or attempt > RETRIES:
                break
            time.sleep(BACKOFF_S * 2 ** (attempt - 1))
    raise LLMError(f"model unavailable after {len(errors)} attempt(s): {errors[-1]}", retryable=False)


def _call_once(system: str, prompt: str, timeout: int) -> tuple[str, dict]:
    fault = faults.mode("llm")
    if fault == "down" or (fault == "flaky" and faults.odd_call()):
        raise LLMError("injected fault: model call failed")
    if fault == "badjson" and faults.odd_call():
        return "Sure! This looks like a normal message to me.", {
            "model": "injected-fault", "latency_s": 0.0, "input_tokens": 0, "output_tokens": 0,
            "cost_usd_equivalent": 0.0}
    exe = shutil.which("claude")
    if not exe:
        raise LLMError("Claude Code CLI not found. Install it and run `claude` once to sign in.",
                       retryable=False)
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
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise LLMError(f"model call timed out after {timeout}s") from exc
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
