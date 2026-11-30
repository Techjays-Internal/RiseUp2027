"""One place that talks to the model (D-025, D-047).

Two backends, same interface:
- SubAPI (when LLM_BASE_URL is set): OpenAI-compatible Chat Completions over our Claude plan.
- The `claude` command (when SubAPI is not configured but Claude Code is installed and signed in):
  one isolated `claude -p` call per request, with the same flags SubAPI uses (no tools, no MCP,
  no settings, no session), and tool calls emulated through a JSON schema.

Every call is one trace line with latency and token counts (D-042).
"""

import json
import os
import re
import shutil
import subprocess

import httpx

from collections import Counter

from . import trace

USED: Counter = Counter()  # which backend actually answered, per process (for reports)


def _claude_cli() -> str | None:
    if os.getenv("SUKHAMANO_CLAUDE_CLI", "auto") == "off":
        return None
    return shutil.which("claude") or (
        os.path.expanduser("~/.local/bin/claude") if os.path.exists(os.path.expanduser("~/.local/bin/claude")) else None)


def configured() -> bool:
    """SubAPI is set up (used by the symptom reader, which must stay fast and is optional)."""
    return bool(os.getenv("LLM_BASE_URL"))


def available() -> bool:
    """Any model backend at all (used by the family Q&A)."""
    return configured() or _claude_cli() is not None


def backend() -> str:
    return "subapi" if configured() else "claude-cli" if _claude_cli() else "none"


def chat(messages: list[dict], *, tools: list[dict] | None = None,
         response_format: dict | None = None, purpose: str = "chat") -> dict:
    """Return the assistant message ({"content", "tool_calls"?}). Raises on any failure."""
    if configured():
        try:
            return _subapi(messages, tools, response_format, purpose)
        except httpx.ConnectError:
            if not _claude_cli():  # SubAPI is not running: use the claude command instead
                raise
            return _claude(messages, tools, response_format, purpose)
    if _claude_cli():
        return _claude(messages, tools, response_format, purpose)
    raise RuntimeError("no model backend: set LLM_BASE_URL (SubAPI) or install Claude Code")


def _subapi(messages, tools, response_format, purpose) -> dict:
    body: dict = {"model": os.getenv("LLM_MODEL", "claude"), "messages": messages}
    if tools:
        body["tools"] = tools
    if response_format:
        body["response_format"] = response_format
    with trace.span("llm", purpose, backend="subapi", model=body["model"]) as out:
        r = httpx.post(
            f"{os.environ['LLM_BASE_URL'].rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {os.getenv('LLM_API_KEY', 'local-dev')}"},
            json=body,
            timeout=120,
        )
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage") or {}
        out["prompt_tokens"] = usage.get("prompt_tokens")
        out["completion_tokens"] = usage.get("completion_tokens")
        message = data["choices"][0]["message"]
        out["tool_calls"] = [c["function"]["name"] for c in message.get("tool_calls") or []]
        out["reply"] = (message.get("content") or "")[:200]
        USED["subapi"] += 1
        return message


# ---- claude CLI backend ---------------------------------------------------------------

CLI_FLAGS = [  # isolation flags, as SubAPI uses them: a plain model call, nothing else
    "-p", "--output-format", "json", "--no-session-persistence", "--tools", "",
    "--permission-mode", "dontAsk", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
    "--setting-sources", "", "--disable-slash-commands", "--no-chrome", "--safe-mode",
]

TOOL_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "tool_calls": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "arguments": {"type": "object"}},
            "required": ["name", "arguments"]}},
        "answer": {"type": "string"},
    },
    "required": ["tool_calls", "answer"],
}


def _render(messages: list[dict], tools: list[dict] | None) -> tuple[str, str]:
    """Turn chat messages (and tool specs) into a system prompt and one transcript prompt."""
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    lines = []
    for m in messages:
        if m["role"] == "user":
            lines.append(f"USER: {m['content']}")
        elif m["role"] == "assistant" and m.get("tool_calls"):
            calls = [{"name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"] or "{}")}
                     for c in m["tool_calls"]]
            lines.append(f"YOU CALLED TOOLS: {json.dumps(calls)}")
        elif m["role"] == "assistant":
            lines.append(f"YOU: {m['content']}")
        elif m["role"] == "tool":
            lines.append(f"TOOL RESULT: {m['content']}")
    if tools:
        specs = [t["function"] for t in tools]
        system += (
            "\n\nYou can call these tools:\n" + json.dumps(specs) +
            "\n\nReply with JSON only. To look something up, put one or more calls in tool_calls "
            "(name and arguments matching the tool's parameters) and leave answer empty. When you "
            "have the facts you need, leave tool_calls empty and put your final reply in answer."
        )
    return system, "\n".join(lines)


TOOL_FAILURE = re.compile(r"(?:tool|lookup)\w*\W+(?:\w+\W+){0,6}?(?:fail|not available|unavailable|error)"
                          r"|(?:unable|can'?t|cannot)\W+(?:\w+\W+){0,3}?(?:look\W?up|access|use the tool)", re.I)


def _claude(messages, tools, response_format, purpose) -> dict:
    """One claude-command call; with tools, retry once if the model claims a tool failed without
    calling any (seen once in four live runs: the emulated tool call went off-script) (D-057)."""
    message = _claude_once(messages, tools, response_format, purpose, nudge=False)
    if tools and not message.get("tool_calls") and TOOL_FAILURE.search(message.get("content") or ""):
        message = _claude_once(messages, tools, response_format, purpose + "_retry", nudge=True)
    return message


def _claude_once(messages, tools, response_format, purpose, nudge: bool) -> dict:
    system, prompt = _render(messages, tools)
    if nudge:
        system += ("\n\nThe tools are available and working. If you need a fact, put the call in "
                   "tool_calls; do not say a tool failed.")
    schema = TOOL_REPLY_SCHEMA if tools else (response_format or {}).get("json_schema", {}).get("schema")
    model = os.getenv("SUKHAMANO_CLAUDE_MODEL", "sonnet")
    args = [_claude_cli(), *CLI_FLAGS, "--model", model, "--effort", "low",
            "--system-prompt", system or "You are a helpful assistant."]
    if schema:
        args += ["--json-schema", json.dumps(schema)]
    with trace.span("llm", purpose, backend="claude-cli", model=model) as out:
        proc = subprocess.run([*args, prompt], capture_output=True, text=True, timeout=120,
                              cwd=os.path.expanduser("~"))
        data = json.loads(proc.stdout or "{}")
        if proc.returncode != 0 or data.get("is_error"):
            raise RuntimeError(f"claude failed: {data.get('result') or proc.stderr[:200]}")
        usage = data.get("usage") or {}
        out["prompt_tokens"] = (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                                + usage.get("cache_read_input_tokens", 0))
        out["completion_tokens"] = usage.get("output_tokens")
        structured = data.get("structured_output")
        USED["claude-cli"] += 1
        if not tools:
            out["tool_calls"] = []
            content = json.dumps(structured) if structured is not None else data.get("result", "")
            out["reply"] = content[:200]
            return {"content": content}
        reply = structured if structured is not None else json.loads(data.get("result") or "{}")
        calls = [{"id": f"call_{i}", "type": "function",
                  "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments") or {})}}
                 for i, c in enumerate(reply.get("tool_calls") or [])]
        out["tool_calls"] = [c["function"]["name"] for c in calls]
        out["reply"] = (reply.get("answer") or "")[:200]
        message = {"content": reply.get("answer") or ""}
        if calls:
            message["tool_calls"] = calls
        return message
