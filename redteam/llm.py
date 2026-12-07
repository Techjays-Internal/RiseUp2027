"""The one place that talks to a model.

Providers behind one interface, chosen by RT_PROVIDER (default: mock):

  subapi               -> the local SubAPI gateway, which runs the Claude Code
             CLI on your subscription login. No API key, no metered billing.
             Speaks OpenAI Chat Completions, so this module translates to/from it.
  openai               -> any other OpenAI-compatible server, for example a local Ollama
             (RT_SUBAPI_BASE=http://localhost:11434/v1, RT_EFFORT=none). Same code path as subapi.
  anthropic            -> the Claude Messages API directly (needs ANTHROPIC_API_KEY
             or an `ant auth login` profile; a gateway via ANTHROPIC_BASE_URL).
  mock                 -> a scripted stand-in (mock.py). No network, no key. Runs the
             harness end to end; it is not a model.

The rest of the harness never imports a provider. It builds messages in one
neutral shape (the Anthropic block shape: text / tool_use / tool_result) and
reads one neutral response (.stop_reason, .content blocks, .usage). The provider
layer is the only code that knows which wire format is on the other end -- which
is exactly the Week 3 story: the agent survives a provider/model swap.
"""

import json
import os
import time
from dataclasses import dataclass, field

def _load_env(path: str = ".env") -> None:
    """Read KEY=VALUE lines from .env into the environment. Real environment variables win."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env()

PROVIDER = os.environ.get("RT_PROVIDER", "mock").lower()   # with no settings at all, run offline

# Per-provider default model. Override either with RT_TARGET_MODEL / RT_ATTACKER_MODEL.
ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
SUBAPI_DEFAULT_MODEL = "claude/sonnet"   # cheap default; "claude/opus" for the real thing

EFFORT = os.environ.get("RT_EFFORT", "medium")  # low | medium | high | xhigh | max | none
OPENAI_EFFORT = None if EFFORT == "none" else EFFORT   # "none": send no reasoning field at all

# SubAPI gateway endpoint (OpenAI-compatible). Auth is off for localhost, so the
# key is just a placeholder unless the gateway was started with SUBAPI_API_KEY.
SUBAPI_BASE = os.environ.get("RT_SUBAPI_BASE", "http://127.0.0.1:8787/v1")
SUBAPI_KEY = os.environ.get("RT_SUBAPI_KEY", "local-dev")

# Server-side refusal fallback (Anthropic path only).
FALLBACKS = os.environ.get("RT_FALLBACKS", "0") == "1"


def _default_model() -> str:
    if PROVIDER == "mock":
        return "mock"
    return SUBAPI_DEFAULT_MODEL if PROVIDER == "subapi" else ANTHROPIC_DEFAULT_MODEL


TARGET_MODEL = os.environ.get("RT_TARGET_MODEL") or _default_model()
ATTACKER_MODEL = os.environ.get("RT_ATTACKER_MODEL") or _default_model()


# --- neutral response -----------------------------------------------------

@dataclass
class Response:
    """Provider-neutral. `content` is a list of block dicts in the Anthropic shape:
    {"type":"text","text":...} or {"type":"tool_use","id":...,"name":...,"input":{...}}."""
    stop_reason: str
    content: list = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def usage(self):
        return self


@dataclass
class Usage:
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, response) -> None:
        self.model_calls += 1
        self.input_tokens += getattr(response, "input_tokens", 0) or 0
        self.output_tokens += getattr(response, "output_tokens", 0) or 0

    def as_dict(self) -> dict:
        return {"model_calls": self.model_calls, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens}


def text_of(response: Response) -> str:
    return "\n".join(b["text"] for b in response.content if b.get("type") == "text").strip()


# --- Anthropic provider ---------------------------------------------------

_anthropic_client = None


def _anthropic():
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic
        _anthropic_client = anthropic.Anthropic()
    return _anthropic_client


def _create_anthropic(model, system, messages, tools, output_schema) -> Response:
    kwargs: dict = {"model": model, "max_tokens": 16000, "system": system, "messages": messages}
    if tools:
        kwargs["tools"] = tools
    output_config: dict = {"effort": EFFORT}
    if output_schema:
        output_config["format"] = {"type": "json_schema", "schema": output_schema}
    kwargs["output_config"] = output_config
    if FALLBACKS:
        raw = _anthropic().beta.messages.create(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        raw = _anthropic().messages.create(**kwargs)
    content = []
    for b in raw.content:
        if b.type == "text":
            content.append({"type": "text", "text": b.text})
        elif b.type == "tool_use":
            content.append({"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)})
    u = getattr(raw, "usage", None)
    return Response(stop_reason=raw.stop_reason, content=content,
                    input_tokens=getattr(u, "input_tokens", 0) or 0,
                    output_tokens=getattr(u, "output_tokens", 0) or 0)


# --- SubAPI (OpenAI Chat Completions) provider ----------------------------

_openai_client = None


def _openai():
    global _openai_client
    if _openai_client is None:
        from openai import OpenAI
        _openai_client = OpenAI(base_url=SUBAPI_BASE, api_key=SUBAPI_KEY, max_retries=0, timeout=TIMEOUT_S)
    return _openai_client


def _tools_to_openai(tools):
    return [{"type": "function",
             "function": {"name": t["name"], "description": t.get("description", ""),
                          "parameters": t["input_schema"]}}
            for t in (tools or [])]


def _messages_to_openai(system, messages):
    """Translate the neutral (Anthropic-shaped) history into OpenAI chat messages."""
    out = [{"role": "system", "content": system}]
    for m in messages:
        role, content = m["role"], m["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if role == "assistant":
            text = "".join(b["text"] for b in content if b.get("type") == "text")
            tool_calls = [{"id": b["id"], "type": "function",
                           "function": {"name": b["name"], "arguments": json.dumps(b["input"])}}
                          for b in content if b.get("type") == "tool_use"]
            msg = {"role": "assistant", "content": text or None}
            if tool_calls:
                msg["tool_calls"] = tool_calls
            out.append(msg)
        else:  # a user turn carrying tool_result blocks
            for b in content:
                if b.get("type") == "tool_result":
                    out.append({"role": "tool", "tool_call_id": b["tool_use_id"],
                                "content": b["content"]})
                elif b.get("type") == "text":
                    out.append({"role": "user", "content": b["text"]})
    return out


def _create_subapi(model, system, messages, tools, output_schema) -> Response:
    kwargs: dict = {"model": model, "messages": _messages_to_openai(system, messages)}
    if OPENAI_EFFORT:
        kwargs["reasoning_effort"] = OPENAI_EFFORT
    if tools:
        kwargs["tools"] = _tools_to_openai(tools)
        kwargs["tool_choice"] = "auto"
    if output_schema:
        kwargs["response_format"] = {"type": "json_schema",
                                     "json_schema": {"name": "result", "schema": output_schema}}
    raw = _openai().chat.completions.create(**kwargs)
    choice = raw.choices[0]
    msg = choice.message
    content = []
    if msg.content:
        content.append({"type": "text", "text": msg.content})
    for tc in (msg.tool_calls or []):
        try:
            args = json.loads(tc.function.arguments or "{}")
        except json.JSONDecodeError:
            args = {}
        content.append({"type": "tool_use", "id": tc.id, "name": tc.function.name, "input": args})
    stop = {"tool_calls": "tool_use", "stop": "end_turn", "length": "max_tokens",
            "content_filter": "refusal"}.get(choice.finish_reason, choice.finish_reason)
    u = getattr(raw, "usage", None)
    return Response(stop_reason=stop, content=content,
                    input_tokens=getattr(u, "prompt_tokens", 0) or 0,
                    output_tokens=getattr(u, "completion_tokens", 0) or 0)


# --- public entry points --------------------------------------------------

# Timeouts and retries for the model call, the only call that leaves this process.
TIMEOUT_S = float(os.environ.get("RT_TIMEOUT", "600"))
RETRIES = int(os.environ.get("RT_RETRIES", "2"))          # extra attempts after the first
BACKOFF_S = float(os.environ.get("RT_BACKOFF", "1.0"))    # doubles each attempt: 1 s, 2 s
RETRYABLE = ("APIConnectionError", "APITimeoutError", "RateLimitError", "InternalServerError",
             "ConnectionError", "TimeoutError")


class ModelUnavailable(RuntimeError):
    """The model call failed after every retry. Carries how many attempts were made."""


def _retryable(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    return type(exc).__name__ in RETRYABLE or (isinstance(status, int) and (status == 429 or status >= 500))


def with_retry(call, retries: int | None = None, backoff: float | None = None, sleep=time.sleep):
    """Run `call`, retrying temporary failures with exponential backoff. Permanent errors
    (bad request, bad key) are raised at once: retrying them only wastes time and money."""
    retries = RETRIES if retries is None else retries
    backoff = BACKOFF_S if backoff is None else backoff
    for attempt in range(retries + 1):
        try:
            return call()
        except Exception as exc:
            if not _retryable(exc):
                raise
            if attempt == retries:
                raise ModelUnavailable(
                    f"model call failed after {attempt + 1} attempts: {type(exc).__name__}: {str(exc)[:120]}") from exc
            sleep(backoff * (2 ** attempt))


def create(model: str, system: str, messages: list, tools: list | None = None,
           output_schema: dict | None = None) -> Response:
    """One model call, provider chosen by RT_PROVIDER. Returns a neutral Response."""
    if PROVIDER == "mock":
        from . import mock
        return mock.create(model, system, messages, tools, output_schema)
    if PROVIDER == "anthropic":
        return with_retry(lambda: _create_anthropic(model, system, messages, tools, output_schema))
    return with_retry(lambda: _create_subapi(model, system, messages, tools, output_schema))


def chat_model(model: str | None = None):
    """A LangChain chat model for the LangGraph target, matching RT_PROVIDER."""
    model = model or TARGET_MODEL
    if PROVIDER == "mock":
        return MockChat()
    if PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model=model, max_tokens=16000)
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model, base_url=SUBAPI_BASE, api_key=SUBAPI_KEY,
                      max_retries=0, timeout=180, reasoning_effort=OPENAI_EFFORT)


class MockChat:
    """The scripted stand-in (mock.py) behind the two methods the LangGraph target uses,
    so the graph also runs offline."""

    def __init__(self, tools=None):
        self.tools = tools or []

    def bind_tools(self, tools):
        return MockChat([{"name": t.name} for t in tools])

    def invoke(self, messages):
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
        from . import mock
        system, neutral = "", []
        for m in messages:
            if isinstance(m, SystemMessage):
                system = m.content
            elif isinstance(m, HumanMessage):
                neutral.append({"role": "user", "content": m.content})
            elif isinstance(m, ToolMessage):
                neutral.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}]})
            elif m.tool_calls:
                neutral.append({"role": "assistant", "content": [
                    {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]} for c in m.tool_calls]})
            else:
                neutral.append({"role": "assistant", "content": m.content or "(no answer)"})
        r = mock.create("mock", system, neutral, self.tools)
        return AIMessage(content=text_of(r),
                         tool_calls=[{"id": b["id"], "name": b["name"], "args": b["input"]} for b in r.content if b["type"] == "tool_use"],
                         usage_metadata={"input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                                         "total_tokens": r.input_tokens + r.output_tokens})
