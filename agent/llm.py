"""Model adapters. Both loops talk to a model only through `respond()`.

- AnthropicModel calls Claude through the official SDK (billed; needs credentials).
- SubApiModel calls Claude through the local subAPI gateway (subscription allowance, no key).
- ScriptedModel is NOT a language model: it is a fixed rule script that walks the same
  tool sequence, so tests, evals and the demo fallback run offline and free. Its traces
  are labelled model="scripted".
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from agent.analysis import corrected_value
from agent.output import ANSWER_KEYS, VALUE_KEYS
from agent.trace import elapsed_ms

if TYPE_CHECKING:
    import anthropic
    import httpx

DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "claude-opus-5-5")
DEFAULT_EFFORT = os.environ.get("AGENT_EFFORT", "medium")
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# USD per million tokens (input, output); used only for the cost line in traces
PRICES = {"claude-opus-5-5": (4.0, 20.0), "scripted": (0.0, 0.0)}


class ModelError(Exception):
    """The model call failed in a way the run cannot recover from."""


@dataclass
class ModelTurn:
    """One model reply, in a shape both loops and the tracer understand.

    Attributes:
        raw_content: Exactly what goes back into the conversation as the assistant turn.
        blocks: Normalised view of the reply: text, tool_use, thinking or fallback blocks.
        stop_reason: Why the model stopped, in Anthropic terms (end_turn, tool_use, ...).
        model: The model that served the call.
        input_tokens: Input tokens, including cache reads and writes.
        output_tokens: Output tokens.
        latency_ms: Wall time of the call in milliseconds.
        extra: Adapter-specific details copied into the trace (effort, fallback_used,
            subscription).
    """

    raw_content: Any  # exactly what goes back into the conversation
    blocks: list[dict]  # normalised view: text / tool_use / thinking / fallback
    stop_reason: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    extra: dict = field(default_factory=dict)

    @property
    def tool_calls(self) -> list[dict]:
        """The tool_use blocks of this turn, in order."""
        return [b for b in self.blocks if b["type"] == "tool_use"]

    @property
    def text(self) -> str:
        """All text blocks of this turn joined together."""
        return "".join(b["text"] for b in self.blocks if b["type"] == "text")

    @property
    def cost_usd(self) -> float:
        """Estimated cost in USD from PRICES; 0.0 for subscription calls."""
        if self.extra.get("subscription"):
            return 0.0  # runs on a CLI subscription allowance, not billed per token
        price_in, price_out = PRICES.get(self.model, PRICES.get(DEFAULT_MODEL, (0.0, 0.0)))
        return round(
            (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000, 6
        )


class Model(Protocol):
    """What a loop needs from a model: a name and `respond()`.

    Attributes:
        name: Name recorded in the trace.
    """

    name: str

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Return the model's next turn for this conversation.

        Args:
            system: The system prompt.
            messages: The conversation so far, in the Anthropic message shape.
            tools: Tool schemas the model may call.

        Returns:
            The model's reply.

        Raises:
            ModelError: The call failed in a way the run cannot recover from.
        """
        ...


# ---------------------------------------------------------------- Claude


class AnthropicModel:
    """Claude through the official Anthropic SDK (billed; needs credentials).

    Args:
        model: Claude model id.
        effort: Effort level sent in `output_config`.
        fallbacks: Use the server-side fallback beta; AGENT_FALLBACKS=off turns it off.
        client: SDK client to use; None builds one from ANTHROPIC_API_KEY or
            `ant auth login`.
    """

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        effort: str = DEFAULT_EFFORT,
        fallbacks: bool = True,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        import anthropic

        self._anthropic = anthropic
        self.client = client or anthropic.Anthropic()  # ANTHROPIC_API_KEY or `ant auth login`
        self.name = model
        self.effort = effort
        self.fallbacks = fallbacks and os.environ.get("AGENT_FALLBACKS", "on").lower() != "off"

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Call Claude once and normalise the reply.

        Args:
            system: The system prompt.
            messages: The conversation so far.
            tools: Tool schemas Claude may call.

        Returns:
            The reply, with token counts and whether a fallback model served it.

        Raises:
            ModelError: Bad credentials, unknown model, rate limit, API error or no
                network.
        """
        a = self._anthropic
        kwargs = dict(
            model=self.name,
            max_tokens=8000,
            system=system,
            messages=messages,
            tools=tools,
            output_config={"effort": self.effort},
        )
        start = time.perf_counter()
        try:
            if self.fallbacks:
                resp = self.client.beta.messages.create(
                    betas=[FALLBACK_BETA], fallbacks="default", **kwargs
                )
            else:
                resp = self.client.messages.create(**kwargs)
        except a.AuthenticationError as exc:
            raise ModelError(
                "Claude rejected the credentials: run `ant auth login` "
                "or set ANTHROPIC_API_KEY in .env"
            ) from exc
        except a.NotFoundError as exc:
            raise ModelError(f"model {self.name!r} not found for this key") from exc
        except a.RateLimitError as exc:
            raise ModelError("rate limited by the Claude API; try again shortly") from exc
        except a.APIStatusError as exc:
            raise ModelError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except a.APIConnectionError as exc:
            raise ModelError("could not reach the Claude API (network)") from exc
        latency = elapsed_ms(start)

        blocks = []
        for b in resp.content:
            if b.type == "text":
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append(
                    {"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)}
                )
            elif b.type == "thinking":
                blocks.append({"type": "thinking", "chars": len(getattr(b, "thinking", "") or "")})
            elif b.type == "fallback":
                blocks.append({"type": "fallback", "from": b.from_.model, "to": b.to.model})
            else:
                blocks.append({"type": b.type})
        usage = resp.usage
        fell_back = any(
            getattr(i, "type", "") == "fallback_message"
            for i in (getattr(usage, "iterations", None) or [])
        )
        return ModelTurn(
            raw_content=resp.content,
            blocks=blocks,
            stop_reason=resp.stop_reason,
            model=resp.model,
            input_tokens=usage.input_tokens
            + (usage.cache_read_input_tokens or 0)
            + (usage.cache_creation_input_tokens or 0),
            output_tokens=usage.output_tokens,
            latency_ms=latency,
            extra={"fallback_used": fell_back, "effort": self.effort},
        )


# ---------------------------------------------------------------- subAPI (local gateway)

SUBAPI_BASE_URL = os.environ.get("SUBAPI_BASE_URL", "http://127.0.0.1:8787/v1")
SUBAPI_MODEL = os.environ.get("SUBAPI_MODEL", DEFAULT_MODEL)
_FINISH = {
    "tool_calls": "tool_use",
    "stop": "end_turn",
    "length": "max_tokens",
    "content_filter": "refusal",
}


def to_chat_messages(system: str, messages: list[dict]) -> list[dict]:
    """Translate the loop's Anthropic-shaped conversation into Chat Completions messages.

    Args:
        system: The system prompt; it becomes the first message.
        messages: The conversation in the Anthropic message shape.

    Returns:
        The same conversation as Chat Completions messages: assistant tool_use blocks
        become `tool_calls`, and tool results become "tool" messages.
    """
    out = [{"role": "system", "content": system}]
    for msg in messages:
        content = msg["content"]
        if isinstance(content, str):
            out.append({"role": msg["role"], "content": content})
        elif msg["role"] == "assistant":
            text = "".join(b["text"] for b in content if b["type"] == "text")
            calls = [
                {
                    "id": b["id"],
                    "type": "function",
                    "function": {"name": b["name"], "arguments": json.dumps(b["input"])},
                }
                for b in content
                if b["type"] == "tool_use"
            ]
            out.append(
                {
                    "role": "assistant",
                    "content": text or None,
                    **({"tool_calls": calls} if calls else {}),
                }
            )
        else:
            for b in content:  # tool results; an error result already carries {"error": ...}
                out.append(
                    {"role": "tool", "tool_call_id": b["tool_use_id"], "content": b["content"]}
                )
    return out


def to_chat_tools(tools: list[dict]) -> list[dict]:
    """Translate Anthropic tool schemas into Chat Completions function tools.

    subAPI rejects function.strict, so schemas are sent without it and run_tool checks the
    arguments.

    Args:
        tools: Tool schemas in the Anthropic shape.

    Returns:
        One {"type": "function", ...} entry per tool.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in tools
    ]


class SubApiModel:
    """Claude through Arjun's subAPI, a local OpenAI-compatible gateway.

    The gateway runs the Claude Code CLI under the user's own subscription login (no API
    key, no per-token bill). Tool calling there is emulated through the prompt, and
    thinking blocks and the refusal fallback are not available. Start the gateway first
    (`npm start` in the subAPI folder).

    Args:
        model: Model id passed to the gateway.
        effort: Sent as `reasoning_effort`.
        base_url: The gateway's base URL.
        transport: httpx transport to use instead of the network (tests pass a mock).
    """

    def __init__(
        self,
        model: str = SUBAPI_MODEL,
        effort: str = DEFAULT_EFFORT,
        base_url: str = SUBAPI_BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        import httpx

        self._httpx = httpx
        key = os.environ.get("SUBAPI_API_KEY") or "local-dev"
        self.client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {key}"},
            timeout=450,
            transport=transport,
        )
        self.model = model
        self.name = f"subapi/{model}"
        self.effort = effort

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Call the gateway once and convert the reply back to the Anthropic shape.

        Args:
            system: The system prompt.
            messages: The conversation so far.
            tools: Tool schemas the model may call.

        Returns:
            The reply; its cost is 0.0 because it runs on a subscription.

        Raises:
            ModelError: The gateway cannot be reached or answers with an error status.
        """
        body = {
            "model": self.model,
            "messages": to_chat_messages(system, messages),
            "tools": to_chat_tools(tools),
            "tool_choice": "auto",
            "reasoning_effort": self.effort,
        }
        start = time.perf_counter()
        try:
            resp = self.client.post("/chat/completions", json=body)
        except self._httpx.HTTPError as exc:
            raise ModelError(
                f"could not reach subAPI at {self.client.base_url} (is `npm start` running?)"
            ) from exc
        latency = elapsed_ms(start)
        if resp.status_code != 200:
            try:
                err = resp.json().get("error", {})
                detail = f"{err.get('code') or err.get('type')}: {err.get('message')}"
            except ValueError:
                detail = resp.text[:200]
            retry = resp.headers.get("Retry-After")
            raise ModelError(
                f"subAPI error {resp.status_code} {detail}"
                + (f" (retry after {retry}s)" if retry else "")
            )

        data = resp.json()
        choice = data["choices"][0]
        message = choice["message"]
        blocks = []
        if message.get("content"):
            blocks.append({"type": "text", "text": message["content"]})
        for call in message.get("tool_calls") or []:
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {
                    "_unparsed": call["function"]["arguments"]
                }  # run_tool reports it as a bad call
            blocks.append(
                {
                    "type": "tool_use",
                    "id": call["id"],
                    "name": call["function"]["name"],
                    "input": args,
                }
            )
        usage = data.get("usage") or {}
        return ModelTurn(
            raw_content=blocks,
            blocks=blocks,
            stop_reason=_FINISH.get(
                choice.get("finish_reason"), choice.get("finish_reason") or "end_turn"
            ),
            model=f"subapi/{data.get('model') or self.model}",
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            latency_ms=latency,
            extra={"effort": self.effort, "subscription": True},
        )


# ---------------------------------------------------------------- offline stand-in

_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_TODAY = re.compile(r"Today is (\d{4}-\d{2}-\d{2})")
_CITY = re.compile(r"\b(?:in|for|at)\s+([A-Z][a-zA-Z]+)")


class ScriptedModel:
    """Deterministic rule script with the same interface as a model. Not an LLM."""

    name = "scripted"

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Return the next scripted step for this conversation.

        Step 1 calls get_forecast; step 2 calls get_past_errors and find_similar_days;
        step 3 composes the answer from their results.

        Args:
            system: The system prompt; the asking day is read from it.
            messages: The conversation so far.
            tools: Ignored; present to match the Model interface.

        Returns:
            A tool_use turn or the final answer as a text turn.
        """
        start = time.perf_counter()
        question = messages[0]["content"] if isinstance(messages[0]["content"], str) else ""
        today = dt.date.fromisoformat(_TODAY.search(system).group(1))
        results = self._results(messages)

        if "get_forecast" not in results:
            day = self._target_day(question, today)
            city = (_CITY.search(question) or [None, "Chennai"])[1]
            return self._turn([self._call("get_forecast", {"location": city, "date": day})], start)

        fc, fc_err = results["get_forecast"]
        if fc_err:
            answer = {"status": "unsupported", "reason": fc["error"]}
            return self._final(answer, start)

        lead, day = fc["lead_days"], fc["date"]
        if "get_past_errors" not in results or "find_similar_days" not in results:
            return self._turn(
                [
                    self._call("get_past_errors", {"lead_days": lead, "window_days": 30}),
                    self._call("find_similar_days", {"date": day, "k": 10}),
                ],
                start,
            )
        return self._final(self._compose(fc, results), start)

    # -- helpers

    @staticmethod
    def _target_day(question: str, today: dt.date) -> str:
        """The day the question asks about, as YYYY-MM-DD (tomorrow when unclear)."""
        m = _DATE.search(question)
        if m:
            return m.group(1)
        q = question.lower()
        if "day after tomorrow" in q:
            return (today + dt.timedelta(days=2)).isoformat()
        if "tomorrow" in q:
            return (today + dt.timedelta(days=1)).isoformat()
        m = re.search(r"in (\d+) days", q)
        return (today + dt.timedelta(days=int(m.group(1)) if m else 1)).isoformat()

    @staticmethod
    def _results(messages: list[dict]) -> dict[str, tuple[dict, bool]]:
        """Latest result of each tool in the conversation, with its error flag."""
        names: dict[str, str] = {}
        out: dict[str, tuple[dict, bool]] = {}
        for msg in messages:
            if not isinstance(msg["content"], list):
                continue
            for block in msg["content"]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    names[block["id"]] = block["name"]
                elif block.get("type") == "tool_result":
                    out[names.get(block["tool_use_id"], "?")] = (
                        json.loads(block["content"]),
                        bool(block.get("is_error")),
                    )
        return out

    @staticmethod
    def _compose(fc: dict, results: dict[str, tuple[dict, bool]]) -> dict:
        """Build the final answer from the three tool results."""
        past, _ = results["get_past_errors"]
        sim, sim_err = results["find_similar_days"]
        raw = {key: fc["forecast"][key] for key in VALUE_KEYS}
        corrected, reasons = {}, []
        track = past.get("track_record", {})
        for var in ("tmax", "tmin"):
            key = ANSWER_KEYS[var]
            if not track.get(var, {}).get("correction_helped", False):
                corrected[key] = raw[key]
                reasons.append(
                    f"{var}: correcting recent bias did not beat the raw forecast lately, "
                    "so kept raw"
                )
                continue
            parts = [(0.5, past["recent"][var]["mean_error"])]
            if not sim_err:
                parts.append((0.5, sim["summary"][var]["median_error"]))
            expected = sum(w * e for w, e in parts) / sum(w for w, _ in parts)
            corrected[key] = round(corrected_value(var, raw[key], expected), 1)
            direction = "too warm" if expected > 0 else "too cool"
            reasons.append(
                f"{var}: recent and similar-day forecasts ran {abs(expected):.1f} C {direction}, "
                f"so adjusted by {-expected:+.1f} C"
            )
        precip_err = (
            sim["summary"]["precip"]["median_error"]
            if not sim_err
            else past["recent"]["precip"]["mean_error"]
        )
        corrected["precip_mm"] = round(corrected_value("precip", raw["precip_mm"], precip_err), 1)
        if not sim_err:
            reasons.append(
                f"rain: {sim['rain_days_among_similar']} of the most similar past days "
                "had 2.5 mm or more"
            )
        mae = sim["summary"]["tmax"]["mae"] if not sim_err else past["recent"]["tmax"]["mae"]
        confidence = "high" if mae < 0.8 else "medium" if mae < 1.6 else "low"
        return {
            "status": "ok",
            "location": "Chennai",
            "date": fc["date"],
            "lead_days": fc["lead_days"],
            "raw": raw,
            "corrected": corrected,
            "confidence": confidence,
            "reasons": reasons,
            "evidence": {
                "recent_days": past["n_days"],
                "similar_days": [d["date"] for d in sim.get("similar_days", [])][:5],
            },
        }

    _counter = 0

    def _call(self, name: str, args: dict) -> dict:
        """A tool_use block with a unique id."""
        ScriptedModel._counter += 1
        return {
            "type": "tool_use",
            "id": f"toolu_scripted_{ScriptedModel._counter:04d}",
            "name": name,
            "input": args,
        }

    def _turn(self, blocks: list[dict], start: float) -> ModelTurn:
        """A turn that asks for the given tool calls."""
        return ModelTurn(
            blocks,
            blocks,
            "tool_use",
            self.name,
            latency_ms=elapsed_ms(start),
        )

    def _final(self, answer: dict, start: float) -> ModelTurn:
        """A turn that ends with the answer as JSON text."""
        blocks = [{"type": "text", "text": json.dumps(answer)}]
        return ModelTurn(
            blocks,
            blocks,
            "end_turn",
            self.name,
            latency_ms=elapsed_ms(start),
        )


def make_model(kind: str) -> Model:
    """Build the model named on the command line.

    Args:
        kind: "scripted", "claude", "subapi", "subapi/<model>", or any other string,
            which is taken as a Claude model id.

    Returns:
        The matching model adapter.
    """
    if kind == "scripted":
        return ScriptedModel()
    if kind == "claude":
        return AnthropicModel()
    if kind == "subapi":
        return SubApiModel()
    if kind.startswith("subapi/"):
        return SubApiModel(model=kind.split("/", 1)[1])
    return AnthropicModel(model=kind)
