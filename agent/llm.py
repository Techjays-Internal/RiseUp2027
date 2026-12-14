"""Model adapters. Both loops talk to a model only through `respond()`.

- SubApiModel calls Claude through the local subAPI gateway, which runs the Claude Code CLI
  under our own login, so it uses the subscription allowance and needs no API key. There is
  no billed (per-token) route.
- ScriptedModel is NOT a language model: it is a fixed rule script that walks the same
  tool sequence, so tests, evals and the demo fallback run offline and free. Its traces
  are labelled model="scripted".
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from agent.analysis import corrected_value
from agent.errors import ModelError
from agent.output import ANSWER_KEYS, VALUE_KEYS
from agent.store import MAX_LEAD
from agent.trace import elapsed_ms

if TYPE_CHECKING:
    import httpx

log = logging.getLogger(__name__)

# Characters of the model's text kept in a log line.
LOG_PREVIEW_CHARS = 200


DEFAULT_EFFORT = os.environ.get("AGENT_EFFORT", "medium")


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
        extra: Adapter-specific details copied into the trace (effort, subscription).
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
        """Always 0.0: the scripted model is free and subAPI runs on the subscription.

        Kept so traces, saved runs and eval results keep their cost field.
        """
        return 0.0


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


# ---------------------------------------------------------------- subAPI (local gateway)

SUBAPI_BASE_URL = os.environ.get("SUBAPI_BASE_URL", "http://127.0.0.1:8787/v1")
SUBAPI_MODEL = os.environ.get("SUBAPI_MODEL", "claude-opus-5-5")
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

        from agent import wire

        self._wire = wire
        key = os.environ.get("SUBAPI_API_KEY") or "local-dev"
        self.client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {key}"},
            timeout=wire.timeout(),
            transport=transport,
        )
        self.model = model
        self.name = f"subapi/{model}"
        self.effort = effort

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Call the gateway, retrying once if busy; convert the reply.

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
        log.info(
            "subAPI request: model %s, %d messages, %d tools, effort %s",
            self.model,
            len(body["messages"]),
            len(body["tools"]),
            self.effort,
        )
        start = time.perf_counter()
        resp = self._wire.post(self.client, "/chat/completions", body)
        latency = elapsed_ms(start)
        if resp.status_code != 200:
            log.error("subAPI answered %s after %.0f ms", resp.status_code, latency)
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

        try:
            data = resp.json()
            choice = data["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            log.error(
                "subAPI reply after %.0f ms is not a chat completion: %s; body starts %r",
                latency,
                exc,
                resp.text[:LOG_PREVIEW_CHARS],
            )
            raise ModelError("subAPI sent a reply that is not a chat completion") from exc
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
        log.info(
            "subAPI reply in %.0f ms: finish %s, tools %s, %s in / %s out tokens, text %r",
            latency,
            choice.get("finish_reason"),
            [b["name"] for b in blocks if b["type"] == "tool_use"] or "none",
            usage.get("prompt_tokens", "?"),
            usage.get("completion_tokens", "?"),
            (message.get("content") or "")[:LOG_PREVIEW_CHARS],
        )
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


_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
# Days named in a range question ("next 10 days") beyond this are not looked up.
MAX_ASKED_DAYS = 7


class ScriptedModel:
    """Deterministic rule script with the same interface as a model. Not an LLM."""

    name = "scripted"

    def respond(self, system: str, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Return the next scripted step for this conversation.

        Step 1 calls get_forecast for every day the question covers; step 2 calls
        get_past_errors and find_similar_days for each day that has a forecast; step 3
        composes one answer covering all those days.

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
        calls = self._calls(messages)
        forecasts = [c for c in calls if c["name"] == "get_forecast"]

        if not forecasts:
            days = self._target_days(question, today)
            if isinstance(days, str):
                return self._final({"status": "unsupported", "reason": days}, start)
            city = (_CITY.search(question) or [None, "Chennai"])[1]
            return self._turn(
                [self._call("get_forecast", {"location": city, "date": d}) for d in days], start
            )

        found = [c["result"] for c in forecasts if not c["is_error"]]
        if not found:
            answer = {"status": "unsupported", "reason": forecasts[0]["result"]["error"]}
            return self._final(answer, start)

        if not any(c["name"] == "get_past_errors" for c in calls):
            blocks = []
            for fc in found:
                blocks.append(
                    self._call(
                        "get_past_errors", {"lead_days": fc["lead_days"], "window_days": 30}
                    )
                )
                blocks.append(self._call("find_similar_days", {"date": fc["date"], "k": 10}))
            return self._turn(blocks, start)

        days = [self._compose(fc, *self._evidence(fc, calls)) for fc in found]
        skipped = [
            {"date": c["input"].get("date", ""), "reason": c["result"]["error"]}
            for c in forecasts
            if c["is_error"]
        ]
        answer = {"status": "ok", "location": "Chennai", "days": days, "skipped": skipped}
        return self._final(answer, start)

    # -- helpers

    @staticmethod
    def _target_days(question: str, today: dt.date) -> list[str] | str:
        """The days the question asks about, as YYYY-MM-DD, or why none can be answered.

        Explicit dates win; then "day after tomorrow", "tomorrow", "this weekend" (Saturday
        and Sunday still to come), a range ("this week", "next few days", "next N days"),
        "in N days", a weekday name, and "today". A question naming no day gets tomorrow.

        Args:
            question: The user's question.
            today: The asking day.

        Returns:
            The days, earliest first; or, for a question only about today, the reason it is
            turned down.
        """
        dates = sorted(set(_DATE.findall(question)))
        if dates:
            return dates
        q = question.lower()

        def ahead(*leads: int) -> list[str]:
            return [(today + dt.timedelta(days=n)).isoformat() for n in leads]

        if "day after tomorrow" in q:
            return ahead(2)
        if "tomorrow" in q:
            return ahead(1)
        if "weekend" in q:
            to_saturday = (5 - today.weekday()) % 7
            if to_saturday == 0:  # Saturday: Sunday is what is left of this weekend
                return ahead(1)
            return ahead(to_saturday, to_saturday + 1)
        m = re.search(r"next (\d+) days", q)
        if m:
            return ahead(*range(1, min(int(m.group(1)), MAX_ASKED_DAYS) + 1))
        if re.search(r"this week|next few days|coming days|week ahead|next week", q):
            return ahead(*range(1, MAX_LEAD + 1))
        m = re.search(r"in (\d+) days", q)
        if m:
            return ahead(int(m.group(1)))
        for index, name in enumerate(_WEEKDAYS):
            if re.search(rf"\b{name}\b", q):
                return ahead((index - today.weekday()) % 7 or 7)
        if re.search(r"\b(today|tonight|right now)\b", q):
            return (
                f"today ({today.isoformat()}) cannot be forecast here; "
                f"ask about 1 to {MAX_LEAD} days ahead"
            )
        return ahead(1)

    @staticmethod
    def _calls(messages: list[dict]) -> list[dict]:
        """Every tool call in the conversation with its input, result and error flag."""
        asked: dict[str, dict] = {}
        out: list[dict] = []
        for msg in messages:
            if not isinstance(msg["content"], list):
                continue
            for block in msg["content"]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    asked[block["id"]] = block
                elif block.get("type") == "tool_result":
                    use = asked.get(block["tool_use_id"], {})
                    out.append(
                        {
                            "name": use.get("name", "?"),
                            "input": use.get("input", {}),
                            "result": json.loads(block["content"]),
                            "is_error": bool(block.get("is_error")),
                        }
                    )
        return out

    @staticmethod
    def _evidence(fc: dict, calls: list[dict]) -> tuple[dict, dict, bool]:
        """The get_past_errors and find_similar_days results for one forecast day."""
        past = next(
            c["result"]
            for c in calls
            if c["name"] == "get_past_errors" and c["input"].get("lead_days") == fc["lead_days"]
        )
        sim = next(
            c
            for c in calls
            if c["name"] == "find_similar_days" and c["input"].get("date") == fc["date"]
        )
        return past, sim["result"], sim["is_error"]

    @staticmethod
    def _compose(fc: dict, past: dict, sim: dict, sim_err: bool) -> dict:
        """Build one day of the answer from its three tool results."""
        raw = {key: fc["forecast"][key] for key in VALUE_KEYS}
        corrected, reasons = {}, []
        track, recent = past.get("track_record", {}), past.get("recent", {})
        for var in ("tmax", "tmin"):
            key = ANSWER_KEYS[var]
            if not track.get(var, {}).get("correction_helped", False):
                corrected[key] = raw[key]
                reasons.append(
                    f"{var}: correcting recent bias did not beat the raw forecast lately, "
                    "so kept raw"
                )
                continue
            parts = [(0.5, recent[var]["mean_error"])]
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
            else recent.get("precip", {}).get("mean_error", 0.0)
        )
        corrected["precip_mm"] = round(corrected_value("precip", raw["precip_mm"], precip_err), 1)
        if not sim_err:
            reasons.append(
                f"rain: {sim['rain_days_among_similar']} of the most similar past days "
                "had 2.5 mm or more"
            )
        mae = (recent if sim_err else sim["summary"]).get("tmax", {}).get("mae", float("inf"))
        confidence = "high" if mae < 0.8 else "medium" if mae < 1.6 else "low"
        return {
            "date": fc["date"],
            "lead_days": fc["lead_days"],
            "raw": raw,
            "corrected": corrected,
            "confidence": confidence,
            "reasons": reasons,
            "evidence": {
                "recent_days": past.get("n_days", 0),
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
        kind: "scripted", "subapi" or "subapi/<model>".

    Returns:
        The matching model adapter.

    Raises:
        ValueError: For any other name. There is no billed Claude route.
    """
    if kind == "scripted":
        return ScriptedModel()
    if kind == "subapi":
        return SubApiModel()
    if kind.startswith("subapi/") and kind != "subapi/":
        return SubApiModel(model=kind.split("/", 1)[1])
    raise ValueError(f"unknown model {kind!r}: use scripted, subapi or subapi/<model>")
