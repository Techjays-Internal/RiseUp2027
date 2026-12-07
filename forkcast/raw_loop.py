"""The agent loop written by hand, with no framework: what Google ADK does for Forkcast, spelled out.

    uv run python -m forkcast.raw_loop "I just drank a glass of water."
    uv run python -m forkcast.raw_loop "I had two boiled eggs and toast for breakfast." "Yes, log it."

One loop per user message: call the model; if it asks for tools, check each call's arguments
against the hand-written declaration, run the tool, and send the results back; stop when the
model answers in text or after MAX_STEPS model calls, with a fixed reply. Every model call, tool
call and result goes to the same per-step trace as the rest of Forkcast (forkcast.trace), with
latency, tokens and cost.

The model is Gemini through google-genai's plain generate_content (GEMINI_API_KEY in the
environment or a .env file), or, with no key or --offline, the rule-based stand-in
(forkcast.offline_planner), so the loop runs on a fresh clone. The tools, store and calorie maths
are Forkcast's own, in a throwaway database (forkcast.sandbox); only four of the eight tools are
declared here, because each declaration is written by hand. DECISIONS.md ("Hand-rolling the loop
first") records what was tedious.
"""

import argparse
import asyncio
import os
import re
import sys
import time
from dataclasses import dataclass, field

from dotenv import load_dotenv
from google.genai import types

from forkcast.offline_planner import plan
from forkcast.pricing import cost_usd
from forkcast.sandbox import Sandbox, ToolCall
from forkcast.textmode import MODEL_ERROR_REPLY, MODEL_TIMEOUT_MS, TEXT_MODEL, TEXT_RETRY, text_instruction
from forkcast.trace import Tracer, format_call, summarize_result, tokens_from_usage

MAX_STEPS = 6
STEP_LIMIT_REPLY = "I've reached my step limit for this message, so I'll stop here. Please ask again."

_ITEM = {
    "type": "object",
    "properties": {
        "food": {"type": "string", "description": "The food, named the way a food database would"},
        "grams": {"type": "number", "description": "Estimated grams on the plate"},
        "fallback_kcal_per_100g": {
            "type": "number",
            "description": "Your own estimate of kcal per 100 g, used only if the database has no match",
        },
    },
    "required": ["food", "grams", "fallback_kcal_per_100g"],
}
DECLARATIONS = [
    {
        "name": "lookup_nutrition",
        "description": "Look up calories for every food on one plate in USDA FoodData Central, in one call.",
        "parameters": {
            "type": "object",
            "properties": {"items": {"type": "array", "items": _ITEM}},
            "required": ["items"],
        },
    },
    {
        "name": "log_meal",
        "description": "Save a meal the user confirmed. Every food must have been looked up first.",
        "parameters": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"food": {"type": "string"}, "grams": {"type": "number"}},
                        "required": ["food", "grams"],
                    },
                },
                "label": {"type": "string", "enum": ["breakfast", "lunch", "dinner", "snack"]},
            },
            "required": ["items", "label"],
        },
    },
    {
        "name": "log_water",
        "description": "Log water the user drank. A glass is about 250 ml, a bottle about 500 ml.",
        "parameters": {"type": "object", "properties": {"ml": {"type": "integer"}}, "required": ["ml"]},
    },
    {
        "name": "get_today_summary",
        "description": "Today's logged meals, calorie range and water so far.",
        "parameters": {"type": "object", "properties": {}},
    },
]
_BY_NAME = {d["name"]: d for d in DECLARATIONS}


def check_args(schema: dict, value, path: str = "") -> str | None:
    """The first way `value` breaks the JSON-schema subset the declarations use, or None."""
    kind = schema.get("type")
    where = path or "arguments"
    if kind == "object":
        if not isinstance(value, dict):
            return f"{where} must be an object"
        for key in schema.get("required", []):
            if key not in value:
                return f"{path + '.' if path else ''}{key} is required"
        for key, sub in schema.get("properties", {}).items():
            if key in value and (err := check_args(sub, value[key], f"{path + '.' if path else ''}{key}")):
                return err
        return None
    if kind == "array":
        if not isinstance(value, list) or not value:
            return f"{where} must be a non-empty list"
        return next(
            (e for i, v in enumerate(value) if (e := check_args(schema["items"], v, f"{where}[{i}]"))), None
        )
    if kind == "integer":
        ok = isinstance(value, int | float) and not isinstance(value, bool) and float(value).is_integer()
        return None if ok else f"{where} must be an integer"
    if kind == "number":
        return (
            None
            if isinstance(value, int | float) and not isinstance(value, bool)
            else f"{where} must be a number"
        )
    if kind == "string":
        if not isinstance(value, str) or not value.strip():
            return f"{where} must be a non-empty string"
        if "enum" in schema and value not in schema["enum"]:
            return f"{where} must be one of {', '.join(schema['enum'])}"
    return None


_LOCAL_TIME = re.compile(r"Current local time: \w+ (\d{2}):\d{2}")


class PlannerModel:
    """The rule-based stand-in for the model (forkcast.offline_planner). No tokens, no cost."""

    name = "offline-planner"

    def next(self, messages: list[dict], instruction: str) -> tuple[dict, dict | None]:
        m = _LOCAL_TIME.search(instruction)
        return plan(messages, hour=int(m.group(1)) if m else None), None


class GeminiModel:
    """Gemini through plain generate_content: the request is built by hand from the messages."""

    def __init__(self, api_key: str, model: str = TEXT_MODEL, *, client=None):
        if client is None:
            from google import genai

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=MODEL_TIMEOUT_MS, retry_options=TEXT_RETRY),
            )
        self.client = client
        self.name = model
        self.last_content = None  # the model's last turn, to send back as it came

    def contents(self, messages: list[dict]) -> list:
        out, sent_raw = [], set()
        for m in messages:
            role = m["role"]
            if role == "user":
                out.append(types.Content(role="user", parts=[types.Part(text=m["text"])]))
            elif role == "assistant":
                out.append(types.Content(role="model", parts=[types.Part(text=m["text"])]))
            elif role == "tool_call":
                raw = m.get("raw")
                if raw is not None:
                    # Gemini 3 checks the thought signature on its own function-call turn, so the
                    # turn goes back exactly as it came, once even when it asked for several tools.
                    if id(raw) not in sent_raw:
                        sent_raw.add(id(raw))
                        out.append(raw)
                else:
                    call = types.FunctionCall(name=m["name"], args=m["args"])
                    out.append(types.Content(role="model", parts=[types.Part(function_call=call)]))
            elif role == "tool_result":
                part = types.Part(
                    function_response=types.FunctionResponse(name=m["name"], response=m["result"])
                )
                if out and getattr(out[-1], "role", None) == "user" and out[-1].parts[0].function_response:
                    out[-1].parts.append(part)  # all of one turn's results go back together
                else:
                    out.append(types.Content(role="user", parts=[part]))
        return out

    def next(self, messages: list[dict], instruction: str) -> tuple[dict, dict | None]:
        config = types.GenerateContentConfig(
            system_instruction=instruction,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=d["name"],
                            description=d["description"],
                            parameters_json_schema=d["parameters"],
                        )
                        for d in DECLARATIONS
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        response = self.client.models.generate_content(
            model=self.name, contents=self.contents(messages), config=config
        )
        tokens = tokens_from_usage(getattr(response, "usage_metadata", None))
        content = response.candidates[0].content
        self.last_content = content
        parts = content.parts or []
        calls = [p.function_call for p in parts if getattr(p, "function_call", None)]
        if len(calls) == 1:
            return {"tool": calls[0].name, "args": dict(calls[0].args or {})}, tokens
        if calls:
            return {"calls": [{"name": c.name, "args": dict(c.args or {})} for c in calls]}, tokens
        text = "".join(p.text for p in parts if getattr(p, "text", None) and not getattr(p, "thought", False))
        return {"text": text.strip()}, tokens


@dataclass
class LoopResult:
    reply: str
    stopped: str  # "answer", "max_steps" or "model_error"
    steps: int  # model calls made
    calls: list[ToolCall] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)  # the conversation so far, to continue it


async def _run_tool(box: Sandbox, name: str, args: dict) -> dict:
    decl = _BY_NAME.get(name)
    if decl is None:
        return {"error": f"unknown tool {name!r}; the tools are {', '.join(_BY_NAME)}"}
    if err := check_args(decl["parameters"], args):
        return {"error": f"{name} was not run: {err}. Fix the arguments and call it again."}
    return await box.tool(name)(**args)


def _ms(since: float) -> float:
    return (time.perf_counter() - since) * 1000


async def run_loop(
    text: str,
    *,
    model,
    box: Sandbox,
    tracer: Tracer,
    max_steps: int = MAX_STEPS,
    history: list[dict] | None = None,
    turn: int = 1,
    summarize: bool = True,
) -> LoopResult:
    """Answer one user message with the hand-written loop; writes every step to `tracer`."""
    box.loop_guard.new_turn()
    box.budget_meter.new_turn()
    messages = [*(history or []), {"role": "user", "text": text}]
    calls: list[ToolCall] = []
    started = time.perf_counter()
    reply, stopped, steps = STEP_LIMIT_REPLY, "max_steps", 0
    for _ in range(max_steps):
        steps += 1
        t0 = time.perf_counter()
        try:
            step, tokens = model.next(messages, text_instruction(box.store, box.clock, box.user_id))
        except Exception as e:  # the model call failed even after its retries: stop honestly
            tracer.step(
                "model_call",
                turn=turn,
                model=model.name,
                latency_ms=_ms(t0),
                cost_usd=0.0,
                error=type(e).__name__,
            )
            reply, stopped = MODEL_ERROR_REPLY, "model_error"
            break
        cost = cost_usd(model.name, tokens)
        box.budget_meter.add_cost(cost)
        wanted = step.get("calls") or (
            [{"name": step["tool"], "args": step["args"]}] if "tool" in step else []
        )
        tracer.step(
            "model_call",
            turn=turn,
            model=model.name,
            latency_ms=_ms(t0),
            tokens=tokens,
            cost_usd=cost,
            tool_calls=[w["name"] for w in wanted],
            **({} if wanted else {"text": step.get("text", "")}),
        )
        if not wanted:
            reply, stopped = step.get("text", ""), "answer"
            break
        raw = getattr(model, "last_content", None)
        for w in wanted:
            tracer.step("tool_call", turn=turn, name=w["name"], call=format_call(w["name"], w["args"]))
            t1 = time.perf_counter()
            result = await _run_tool(box, w["name"], w["args"])
            tracer.step(
                "tool_result",
                turn=turn,
                name=w["name"],
                latency_ms=_ms(t1),
                summary=summarize_result(w["name"], result),
            )
            calls.append(ToolCall(w["name"], w["args"], result))
            messages.append({"role": "tool_call", "name": w["name"], "args": w["args"], "raw": raw})
        messages += [
            {"role": "tool_result", "name": c.name, "result": c.result} for c in calls[-len(wanted) :]
        ]
    tracer.step("final", turn=turn, user=text, text=reply, latency_ms=_ms(started), stopped=stopped)
    if summarize:
        tracer.summary()
    messages.append({"role": "assistant", "text": reply})
    return LoopResult(reply, stopped, steps, calls, messages)


STAND_IN_NOTE = (
    "Note: with no Gemini key the model is a rule-based stand-in (forkcast/offline_planner.py), "
    "not a language model. The tools, store and calorie maths are the real ones."
)


async def _main(args) -> int:
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if args.offline or not key:
        model = PlannerModel()
        print(f"Model: offline planner ({'--offline' if args.offline else 'no API key'})")
        print(STAND_IN_NOTE)
    else:
        model = GeminiModel(key, args.model)
        print(f"Model: {args.model} (google-genai generate_content, no framework)")
    tracer = Tracer(args.trace)
    history: list[dict] = []
    async with Sandbox() as box:
        for n, text in enumerate(args.turns, 1):
            print(f"\nYou: {text}")
            result = await run_loop(
                text,
                model=model,
                box=box,
                tracer=tracer,
                max_steps=args.max_steps,
                history=history,
                turn=n,
                summarize=False,
            )
            for c in result.calls:
                print(f"  → tool_call {format_call(c.name, c.args)}")
                print(f"  ← {c.name}: {summarize_result(c.name, c.result)}")
            print(f"Forkcast: {result.reply}")
            if result.stopped == "max_steps":
                print(f"  (stopped after {result.steps} model calls: the step cap)")
            history = result.messages
        summary = tracer.summary()
    from forkcast.cli import format_summary

    print("\n" + format_summary(summary, tracer.display))
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    p = argparse.ArgumentParser(prog="python -m forkcast.raw_loop", description=__doc__.splitlines()[0])
    p.add_argument("turns", nargs="+", help="what you say, one argument per turn")
    p.add_argument("--offline", action="store_true", help="use the rule-based stand-in even if a key is set")
    p.add_argument("--model", default=TEXT_MODEL, help=f"Gemini text model (default {TEXT_MODEL})")
    p.add_argument(
        "--max-steps", type=int, default=MAX_STEPS, help=f"model calls per message (default {MAX_STEPS})"
    )
    p.add_argument("--trace", default=None, help="trace file (default traces/<run_id>.jsonl; '-' for stderr)")
    return asyncio.run(_main(p.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
