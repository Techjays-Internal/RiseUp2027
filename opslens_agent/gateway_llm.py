"""An ADK model that talks to any OpenAI-compatible chat endpoint, such as Arjun's SubAPI gateway.

The gateway's native tool calling is experimental, so this adapter does not use it.
It describes ADK's tools in the prompt, asks the model to reply with one JSON object
({"tools": [...]}, {"tool": ..., "args": ...} or {"final": ...}), and turns a tool reply into
ADK function calls. ADK then runs the tools, records the events and loops as usual.
A reply that is not a usable JSON object gets one corrective re-prompt, as in the raw loop.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import AsyncGenerator, Callable

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models._capabilities import LlmCapabilities
from google.genai import types
from pydantic import PrivateAttr

from .llm import LLMError, chat

PROTOCOL = """
How to reply
Reply with ONE JSON object and nothing else.
- To call tools: {"tools": [{"tool": "<name>", "args": {...}}, ...]}
  Put every call you already know you need in one list, for example several read_document calls,
  or one calculate_cost per task once you have the numbers. They run together and you get all results back.
- To finish: {"final": {...}} in the format the instructions above describe.

Tools
"""
REPAIR = 'Your last reply was not one JSON object in the format above. Reply again with only {"tools": [...]} or {"final": {...}}.'


def _strip(d):
    """Drop schema noise ("title") so the prompt stays short."""
    if isinstance(d, dict):
        return {k: _strip(v) for k, v in d.items() if k != "title"}
    if isinstance(d, list):
        return [_strip(v) for v in d]
    return d


def _schema(fd) -> dict:
    """A tool's parameters as plain JSON schema, whichever field ADK filled in."""
    js = getattr(fd, "parameters_json_schema", None)
    if js:
        return _strip(js)
    if fd.parameters is not None:
        return _strip(fd.parameters.model_dump(exclude_none=True, mode="json"))
    return {}


def parse_reply(text: str):
    """The JSON object in a model reply, tolerating code fences and stray prose around it.

    If the reply holds several objects, the first one with a "final", "tool" or "tools" key wins.
    """
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    dec, found = json.JSONDecoder(), []
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            if obj.keys() & {"final", "tool", "tools"}:
                return obj
            found.append(obj)
    if found:
        return found[0]
    raise ValueError("no JSON object in the reply")


def _usable(action) -> bool:
    """True if the reply is a tool request or something the runner can read as a final answer."""
    return isinstance(action, dict) and bool(action.keys() & {"final", "tool", "tools", "summary", "items"})


def requested_tools(action) -> list[tuple[str, dict]]:
    """Tool calls in a model reply: {"tools": [...]} or the single form {"tool": ..., "args": ...}."""
    if not isinstance(action, dict):
        return []
    items = action.get("tools") if isinstance(action.get("tools"), list) else ([action] if action.get("tool") else [])
    out = []
    for it in items:
        if isinstance(it, dict) and it.get("tool"):
            args = it.get("args") if isinstance(it.get("args"), dict) else {}
            out.append((str(it["tool"]), args))
    return out


class GatewayLlm(BaseLlm):
    """ADK model over a plain chat endpoint. `chat_fn` can be swapped for tests."""

    model: str = "gateway"
    _state: dict = PrivateAttr(default_factory=dict)

    def __init__(self, chat_fn: Callable[[list[dict]], dict] | None = None, **kw):
        super().__init__(**kw)
        self._state = {"chat": chat_fn or chat, "calls": []}

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=False)

    @property
    def calls(self) -> list:
        """One record per model call: latency, tokens, raw output. Read by the runner for the trace."""
        return self._state["calls"]

    def _messages(self, req: LlmRequest) -> list[dict]:
        cfg = req.config
        system = ""
        if cfg and cfg.system_instruction:
            si = cfg.system_instruction
            system = si if isinstance(si, str) else "\n".join(p.text or "" for p in getattr(si, "parts", []) or [])
        decls = []
        for tool in (cfg.tools or []) if cfg else []:
            for fd in getattr(tool, "function_declarations", None) or []:
                decls.append(f"- {fd.name}: {fd.description or ''} parameters: {json.dumps(_schema(fd))}")
        msgs = [{"role": "system", "content": system + "\n" + PROTOCOL + "\n".join(decls)}]
        for c in req.contents or []:
            parts = c.parts or []
            calls = [p.function_call for p in parts if p.function_call]
            results = [p.function_response for p in parts if p.function_response]
            if calls:            # one assistant turn per model reply, however many tools it asked for
                msgs.append({"role": "assistant", "content": json.dumps(
                    {"tools": [{"tool": fc.name, "args": fc.args or {}} for fc in calls]})})
            if results:          # one user turn holding every result of that reply
                msgs.append({"role": "user", "content": "\n".join(
                    f"TOOL RESULT {fr.name}: " + json.dumps(fr.response, default=str) for fr in results)})
            for p in parts:
                if p.text and not p.function_call and not p.function_response:
                    msgs.append({"role": "assistant" if c.role == "model" else "user", "content": p.text})
        return msgs

    async def _call(self, msgs: list[dict]):
        """One model call, recorded in self.calls. Returns (raw reply, text, parsed action or None)."""
        t0 = time.monotonic()
        try:
            r = await asyncio.to_thread(self._state["chat"], msgs)
        except LLMError as e:
            self._state["calls"].append({"error": str(e), "latency_ms": round((time.monotonic() - t0) * 1000)})
            raise
        text = r.get("text") or ""
        try:
            action = parse_reply(text)
        except ValueError:
            action = None
        self._state["calls"].append({"latency_ms": r.get("latency_ms"), "prompt_tokens": r.get("prompt_tokens"),
                                     "completion_tokens": r.get("completion_tokens"), "model": r.get("model"),
                                     "attempts": r.get("attempts", 1), "tool_calls": [n for n, _ in requested_tools(action)],
                                     "output": text[:2000]})
        return r, text, action

    async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False) -> AsyncGenerator[LlmResponse, None]:
        msgs = self._messages(llm_request)
        try:
            r, text, action = await self._call(msgs)
            if not _usable(action):         # prose, empty or a stray object: ask once more instead of ending the run
                self._state["calls"][-1]["repair_requested"] = True
                r, text, action = await self._call(msgs + [{"role": "assistant", "content": text},
                                                           {"role": "user", "content": REPAIR}])
        except LLMError as e:
            yield LlmResponse(error_code="MODEL_ERROR", error_message=str(e), turn_complete=True)
            return
        usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=r.get("prompt_tokens"), candidates_token_count=r.get("completion_tokens"))
        calls = requested_tools(action)
        if calls:
            parts = [types.Part(function_call=types.FunctionCall(name=n, args=a)) for n, a in calls]
        else:
            parts = [types.Part(text=json.dumps(action) if isinstance(action, dict) else text)]
        yield LlmResponse(content=types.Content(role="model", parts=parts), usage_metadata=usage, turn_complete=True)
