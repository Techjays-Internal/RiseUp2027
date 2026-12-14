"""One place that talks to the model (D-025, D-047).

Two backends, same interface:
- SubAPI (when LLM_BASE_URL is set): OpenAI-compatible Chat Completions over our Claude plan.
- The `claude` command (when SubAPI is not configured but Claude Code is installed and signed in):
  one isolated `claude -p` call per request, with the same flags SubAPI uses (no tools, no MCP,
  no settings, no session), and tool calls emulated through a JSON schema.

Every call is one trace line with latency, token counts and cost in USD (D-042). The claude command
reports its own cost; SubAPI does not, so its cost is estimated from tokens (cost_estimated: true).
Each run has a cost cap (SUKHAMANO_RUN_COST_CAP_USD): the loops check cost_cap_reached() before
every model call and stop cleanly once the run has spent it. The cap is checked before each call,
not during it. The answer classifier (guardrails.classify_answer) is exempt: it is the safety check on
an answer already paid for. So a run can exceed the cap by at most one call's cost plus that check.

Every returned message carries a normalized "stop_reason" (why the model stopped): "end_turn",
"tool_use", "max_tokens", "refusal" or "error". Only an end_turn reply is an answer; the loops treat
anything else as a stopped run. Rate limits, overloads, timeouts and dropped connections are retried a
little, with exponential backoff, before giving up. SubAPI not running at all (connection refused) is a
planned fallback to the claude command, traced as "fallback", not as an error.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import time

import httpx

from collections import Counter
from contextvars import ContextVar

from . import trace

USED: Counter = Counter()  # which backend actually answered, per process (for reports)

STOP_REASONS = ("end_turn", "tool_use", "max_tokens", "refusal", "error")
FINISH_REASONS = {  # OpenAI finish_reason (and Anthropic names, if a gateway passes them through)
    "stop": "end_turn", "end_turn": "end_turn", "stop_sequence": "end_turn",
    "tool_calls": "tool_use", "function_call": "tool_use", "tool_use": "tool_use",
    "length": "max_tokens", "max_tokens": "max_tokens",
    "content_filter": "refusal", "refusal": "refusal",
}
MAX_RETRIES = 2  # SubAPI: retries on 429 / 5xx, timeouts and transport errors (not connection refused)
MAX_WAIT = 10.0  # seconds: cap on any one pause, even if Retry-After asks for more
CLI_ATTEMPTS = 3  # the claude command: tries on a usage limit, overload, timeout or non-JSON output
CLI_RETRY_WAIT = 5.0  # seconds before the first claude-command retry; doubles each time (capped at MAX_WAIT)
CLI_TIMEOUT_S = 120
TRANSIENT = re.compile(r"usage limit|rate.?limit|overloaded|too many requests|\b(?:429|529)\b|try again", re.I)
sleep = time.sleep  # patched in tests

# USD per million tokens (input, output), Anthropic list prices for the current models (Claude
# Sonnet 5.5: $2 / $10; checked against the claude command's own total_cost_usd, which matches to the
# cent fraction). Used only to estimate SubAPI calls: SubAPI runs on our Claude subscription, so this
# is the API-equivalent cost, not money spent. Its usage has no cache split, so all prompt tokens are
# priced as fresh input (an upper bound). SUKHAMANO_PRICE_IN_PER_MTOK / _OUT_PER_MTOK override it.
PRICES = {"opus": (4.0, 20.0), "sonnet": (2.0, 10.0), "haiku": (0.10, 0.50)}
DEFAULT_PRICE = PRICES["sonnet"]  # SubAPI's "claude" model name says nothing: assume Sonnet
# USD per run. Live Q&A runs cost $0.007-0.015 (avg $0.009, Dec 2026); the 4-call turn limit allows
# about 5 backend calls (~$0.04), so the cap only bites on a runaway or unusually large run.
DEFAULT_RUN_COST_CAP = 0.05


def estimate_cost(model: str, prompt_tokens: int | None, completion_tokens: int | None) -> float:
    """API-equivalent USD for one call, from token counts and the price table (env overrides win)."""
    price_in, price_out = next((p for name, p in PRICES.items() if name in (model or "").lower()), DEFAULT_PRICE)
    price_in = float(os.getenv("SUKHAMANO_PRICE_IN_PER_MTOK") or price_in)
    price_out = float(os.getenv("SUKHAMANO_PRICE_OUT_PER_MTOK") or price_out)
    return ((prompt_tokens or 0) * price_in + (completion_tokens or 0) * price_out) / 1_000_000


def _charge(out: dict, usd: float, estimated: bool) -> None:
    """Put one call's cost on its trace line and add it to the run's total."""
    out["cost_usd"] = round(usd, 6)
    if estimated:
        out["cost_estimated"] = True
    trace.add_cost(usd)


# A lower cap the /simulate harness demo sets for one of its own runs (D-111); per thread, like DEMO_FAULT.
DEMO_COST_CAP: ContextVar[float | None] = ContextVar("demo_cost_cap", default=None)


def run_cost_cap() -> float:
    demo = DEMO_COST_CAP.get()
    if demo is not None:
        return demo
    return float(os.getenv("SUKHAMANO_RUN_COST_CAP_USD") or DEFAULT_RUN_COST_CAP)


def cost_cap_reached(name: str) -> bool:
    """True (and one trace line) when the current run has already spent its cost cap. Checked by the
    callers before each model call, so a run never starts a call it cannot afford to finish twice."""
    spent, cap = trace.run_cost(), run_cost_cap()
    if spent < cap:
        return False
    trace.write("guard", name, allowed=False, rule="cost_cap", run_cost_usd=round(spent, 6), cap_usd=cap)
    return True


def _stop_reason(raw: str | None, has_calls: bool) -> str:
    """Normalize a backend's stop reason. Missing means it did not say: judge by the tool calls."""
    if raw is None:
        return "tool_use" if has_calls else "end_turn"
    reason = FINISH_REASONS.get(raw, "error")  # an unknown reason is not an answer
    return "tool_use" if reason == "end_turn" and has_calls else reason


def _claude_cli() -> str | None:
    if os.getenv("SUKHAMANO_CLAUDE_CLI", "auto") == "off":
        return None
    return shutil.which("claude") or (
        os.path.expanduser("~/.local/bin/claude") if os.path.exists(os.path.expanduser("~/.local/bin/claude")) else None)


def stop_reason(message: dict) -> str:
    """The message's normalized stop reason. A message without one (a test fake) is judged by its tool
    calls; "tool_use" with no tool calls is an error (nothing to run, so the loop would spin)."""
    calls = bool(message.get("tool_calls"))
    reason = message.get("stop_reason") or ("tool_use" if calls else "end_turn")
    return "error" if reason == "tool_use" and not calls else reason


def calls(message: dict) -> int:
    """Backend calls one chat() made, retries included (a test fake that does not say made one)."""
    return message.get("calls") or 1


def cli_retries(message: dict) -> int:
    """Of calls(message), the claude command's nudge retries (D-057): 0 for any other reply."""
    return message.get("cli_retries") or 0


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
    """Return the assistant message ({"content", "tool_calls"?, "stop_reason", "calls", "cost_usd"}).
    "calls" counts every backend call made, retries included, so the loops' step counts match the trace;
    "cost_usd" is their total cost. Raises on any failure (after retrying rate limits and overloads)."""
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
        for attempt in range(MAX_RETRIES + 1):
            try:
                r = httpx.post(
                    f"{os.environ['LLM_BASE_URL'].rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {os.getenv('LLM_API_KEY', 'local-dev')}"},
                    json=body,
                    timeout=120,
                )
            except httpx.ConnectError as e:  # SubAPI is not running: chat() falls back to the claude command
                if _claude_cli():
                    out.update(step="fallback", fallback="claude-cli", detail=type(e).__name__)
                raise
            except httpx.TransportError as e:  # timeouts and dropped connections: worth another try
                if attempt == MAX_RETRIES:
                    raise
                wait = min(2.0 ** attempt, MAX_WAIT)
                trace.write("retry", purpose, backend="subapi", attempt=attempt + 1, status=None,
                            detail=type(e).__name__, wait_s=wait)
                sleep(wait)
                continue
            if attempt == MAX_RETRIES or not (r.status_code == 429 or r.status_code >= 500):
                break
            wait = _retry_after(r.headers.get("retry-after"), default=2.0 ** attempt)
            trace.write("retry", purpose, backend="subapi", attempt=attempt + 1, status=r.status_code, wait_s=wait)
            sleep(wait)
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage") or {}
        out["prompt_tokens"] = usage.get("prompt_tokens")
        out["completion_tokens"] = usage.get("completion_tokens")
        _charge(out, estimate_cost(body["model"], out["prompt_tokens"], out["completion_tokens"]), estimated=True)
        choice = data["choices"][0]
        message = dict(choice["message"])
        message["stop_reason"] = _stop_reason(choice.get("finish_reason"), bool(message.get("tool_calls")))
        out["stop_reason"] = message["stop_reason"]
        out["tool_calls"] = [c["function"]["name"] for c in message.get("tool_calls") or []]
        out["reply"] = (message.get("content") or "")[:200]
        message["calls"], message["cost_usd"] = attempt + 1, out["cost_usd"]
        USED["subapi"] += 1
        return message


def _retry_after(header: str | None, default: float) -> float:
    """Seconds to wait: the Retry-After header if it is a number of seconds, else our backoff; capped."""
    try:
        wait = float(header) if header is not None else default
    except ValueError:  # an HTTP-date: not worth parsing for a pause this short
        wait = default
    return min(max(wait, 0.0), MAX_WAIT)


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


TOOL_FAILURE = re.compile(r"(?:tool|lookup)\w*\W+(?:\w+\W+){0,6}?(?:fail|not available|unavailable|error|not working"
                          r"|isn'?t working|aren'?t working|broken|down)"
                          r"|(?:unable|can'?t|cannot)\W+(?:\w+\W+){0,3}?(?:look\W?up|access|use the tool)", re.I)


def _claude(messages, tools, response_format, purpose) -> dict:
    """One claude-command call. With tools, retry once if the first reply calls no tool at all, or a
    later reply claims a tool failed (the emulated tool call goes off-script about 1 time in 4) (D-057, D-059)."""
    message = _claude_once(messages, tools, response_format, purpose, nudge=False)
    first_turn = not any(m["role"] == "tool" for m in messages)
    if tools and not message.get("tool_calls") and (
            first_turn or TOOL_FAILURE.search(message.get("content") or "")):
        # First reply without any tool call: every family question is about the record, so look first.
        first = message
        message = _claude_once(messages, tools, response_format, purpose + "_retry", nudge=True)
        message["calls"] += first["calls"]  # both replies were model calls, and both cost money
        message["cli_retries"] = 1  # this nudge retry, so evals can tell it from the agent's own calls
        message["cost_usd"] = round(message["cost_usd"] + first["cost_usd"], 6)
    return message


def _claude_once(messages, tools, response_format, purpose, nudge: bool) -> dict:
    """One traced claude-command call (one llm trace line), with its calls and cost on the message."""
    meta: dict = {}
    message = _claude_run(messages, tools, response_format, purpose, nudge, meta)
    message["calls"], message["cost_usd"] = meta["calls"], meta["cost_usd"]
    return message


def _claude_run(messages, tools, response_format, purpose, nudge: bool, meta: dict) -> dict:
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
        reported = None  # the command's own total_cost_usd, summed over attempts
        for attempt in range(CLI_ATTEMPTS):  # retry a usage limit, overload, timeout or garbled output
            data, failed, detail, transient = _cli_attempt([*args, prompt])
            if data.get("total_cost_usd") is not None:
                reported = (reported or 0.0) + float(data["total_cost_usd"])
            if not failed or attempt == CLI_ATTEMPTS - 1 or not transient:
                break
            wait = min(CLI_RETRY_WAIT * 2 ** attempt, MAX_WAIT)
            trace.write("retry", purpose, backend="claude-cli", attempt=attempt + 1, detail=detail[:200], wait_s=wait)
            sleep(wait)
        meta["calls"] = attempt + 1
        usage = data.get("usage") or {}
        out["prompt_tokens"] = (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                                + usage.get("cache_read_input_tokens", 0))
        out["completion_tokens"] = usage.get("output_tokens")
        if reported is not None or not failed:  # a failed call that reports nothing cost nothing we know of
            _charge(out, reported if reported is not None else
                    estimate_cost(model, out["prompt_tokens"], out["completion_tokens"]), estimated=reported is None)
        meta["cost_usd"] = out.get("cost_usd", 0.0)
        if failed:
            raise RuntimeError(f"claude failed: {detail}")
        structured = data.get("structured_output")
        USED["claude-cli"] += 1
        stop = _cli_stop_reason(data)
        if stop:  # cut off or refused: the reply may not even be valid JSON, and it is not an answer
            out["tool_calls"], out["stop_reason"] = [], stop
            return {"content": str(data.get("result") or ""), "stop_reason": stop}
        if not tools:
            out["tool_calls"] = []
            content = json.dumps(structured) if structured is not None else data.get("result", "")
            out["reply"] = content[:200]
            out["stop_reason"] = "end_turn"
            return {"content": content, "stop_reason": "end_turn"}
        reply = structured if structured is not None else json.loads(data.get("result") or "{}")
        calls = [{"id": f"call_{i}", "type": "function",
                  "function": {"name": c["name"], "arguments": json.dumps(c.get("arguments") or {})}}
                 for i, c in enumerate(reply.get("tool_calls") or [])]
        out["tool_calls"] = [c["function"]["name"] for c in calls]
        out["reply"] = (reply.get("answer") or "")[:200]
        message = {"content": reply.get("answer") or ""}
        if calls:
            message["tool_calls"] = calls
        message["stop_reason"] = out["stop_reason"] = "tool_use" if calls else "end_turn"
        return message


def _cli_attempt(args: list[str]) -> tuple[dict, bool, str, bool]:
    """Run the claude command once: (its JSON output, failed, failure detail, worth retrying).
    A timeout or output that is not JSON is transient: the next run usually works."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=CLI_TIMEOUT_S,
                              cwd=os.path.expanduser("~"))
    except subprocess.TimeoutExpired:
        return {}, True, f"timed out after {CLI_TIMEOUT_S} s", True
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return {}, True, f"output is not JSON: {(proc.stdout or '')[:100]!r}", True
    if not isinstance(data, dict):
        return {}, True, f"output is not a JSON object: {proc.stdout[:100]!r}", True
    failed = bool(proc.returncode != 0 or data.get("is_error"))
    detail = str(data.get("result") or proc.stderr[:200])
    return data, failed, detail, failed and bool(TRANSIENT.search(detail))


def vision(prompt: str, image: bytes, mime: str, schema: dict, purpose: str = "vision") -> dict:
    """One model call that looks at an image and answers as JSON matching schema (D-112). Same backends
    as chat(): SubAPI (an OpenAI image_url part), else the claude command (an image block on stdin).
    Not retried on bad output: the caller treats any failure as "could not read the photo"."""
    data_b64 = base64.b64encode(image).decode()
    if configured():
        try:
            message = _subapi([{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data_b64}"}}]}],
                None, {"type": "json_schema", "json_schema": {"name": purpose, "schema": schema}}, purpose)
            return json.loads(message["content"])
        except httpx.ConnectError:
            if not _claude_cli():
                raise
    if not _claude_cli():
        raise RuntimeError("no model backend: set LLM_BASE_URL (SubAPI) or install Claude Code")
    model = os.getenv("SUKHAMANO_CLAUDE_MODEL", "sonnet")
    flags = [f for f in CLI_FLAGS if f not in ("json",)]
    flags[flags.index("--output-format") + 1:flags.index("--output-format") + 1] = ["stream-json"]
    args = [_claude_cli(), *flags, "--verbose", "--input-format", "stream-json", "--model", model,
            "--effort", "low", "--json-schema", json.dumps(schema)]
    stdin = json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data_b64}},
        {"type": "text", "text": prompt}]}}) + "\n"
    with trace.span("llm", purpose, backend="claude-cli", model=model, image_bytes=len(image)) as out:
        try:
            proc = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=CLI_TIMEOUT_S,
                                  cwd=os.path.expanduser("~"))
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"timed out after {CLI_TIMEOUT_S} s") from e
        result = next((json.loads(line) for line in reversed(proc.stdout.splitlines())
                       if line.startswith("{") and '"type":"result"' in line.replace(" ", "")), {})
        usage = result.get("usage") or {}
        out["prompt_tokens"] = (usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)
                                + usage.get("cache_read_input_tokens", 0))
        out["completion_tokens"] = usage.get("output_tokens")
        if result.get("total_cost_usd") is not None:
            _charge(out, float(result["total_cost_usd"]), estimated=False)
        if proc.returncode != 0 or result.get("is_error") or result.get("structured_output") is None:
            raise RuntimeError(f"claude failed: {str(result.get('result') or proc.stderr)[:200]}")
        USED["claude-cli"] += 1
        out["reply"] = json.dumps(result["structured_output"])[:200]
        return result["structured_output"]


def _cli_stop_reason(data: dict) -> str | None:
    """A non-answer stop the claude command reported, or None if it finished normally.

    A subtype other than "success" (e.g. "error_max_turns") is an error. "stop_reason" is not always
    present; when it is, max_tokens / refusal override. Its end_turn/tool_use are ignored: tool calls
    are emulated through the JSON schema, so the command's own value says nothing about them."""
    if data.get("subtype") not in (None, "success"):
        return "error"
    raw = data.get("stop_reason")
    return FINISH_REASONS.get(raw) if raw in ("max_tokens", "length", "refusal", "content_filter") else None
