"""Week 1 Tuesday: the agent loop written by hand, with no framework.

Model call -> tool calls -> tool results -> repeat, until the model answers in text
or MAX_STEPS is hit. Two tools only. Kept to show what LangGraph does for us.

    python -m medbuddy.raw_loop "Is there a cheaper Telma 40?"
"""
import json
import sys
import time

from openai import OpenAI

from . import config
from .tools import find_generic, find_medicine
from .trace import Tracer

SYSTEM = ("You help a family member find cheaper Jan Aushadhi generics for their parent's medicines. "
          "Call find_medicine for each medicine, then find_generic with the exact salt, strength and form "
          "it returned. Quote prices only from tool results. Never give dose advice. "
          "End with: Please show this list to the doctor before changing anything.")

# Hand-written JSON schemas: the framework generates these from type hints.
TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "find_medicine",
        "description": "Look up a medicine by brand name. Returns salt, strength, form and monthly cost.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string"},
            "tablets_per_day": {"type": "number", "default": 1}},
            "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "find_generic",
        "description": "Find the Jan Aushadhi generic with the exact salt, strength and form.",
        "parameters": {"type": "object", "properties": {
            "salt": {"type": "string"}, "strength": {"type": "string"}, "form": {"type": "string"},
            "tablets_per_day": {"type": "number", "default": 1}},
            "required": ["salt", "strength", "form"]}}},
]
TOOL_FUNCS = {"find_medicine": find_medicine, "find_generic": find_generic}


def run(message, max_steps=config.MAX_STEPS):
    client = OpenAI(base_url=config.OPENAI_BASE_URL, api_key=config.OPENAI_API_KEY, timeout=150)
    tracer = Tracer()
    tracer.log("run_start", message=message, model=config.MODEL_NAME, loop="raw")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": message}]

    for _ in range(max_steps):
        started = time.perf_counter()
        response = client.chat.completions.create(
            model=config.MODEL_NAME, messages=messages, tools=TOOL_SPECS)
        reply = response.choices[0].message
        usage = response.usage
        tracer.log("model_call", model=response.model,
                   input_tokens=usage.prompt_tokens if usage else None,
                   output_tokens=usage.completion_tokens if usage else None,
                   latency_ms=round((time.perf_counter() - started) * 1000),
                   tool_calls=[{"name": c.function.name, "args": c.function.arguments}
                               for c in reply.tool_calls or []],
                   text=(reply.content or "")[:500])

        if not reply.tool_calls:
            tracer.close(stop_reason="answered")
            return reply.content, tracer

        # The assistant turn must be echoed back before its tool results.
        # Content must be a string, not None: the subAPI only accepts text content.
        messages.append({"role": "assistant", "content": reply.content or "",
                         "tool_calls": [c.model_dump() for c in reply.tool_calls]})
        for call in reply.tool_calls:
            started = time.perf_counter()
            try:
                args = json.loads(call.function.arguments or "{}")
                result = TOOL_FUNCS[call.function.name](**args)
            except Exception as e:  # bad JSON, unknown tool, wrong arguments
                result = {"error": repr(e)}
            tracer.log("tool_call", tool=call.function.name, args=call.function.arguments,
                       result=result, latency_ms=round((time.perf_counter() - started) * 1000))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    tracer.close(stop_reason="max_steps")
    return f"Stopped after {max_steps} steps without a final answer.", tracer


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Usage: python -m medbuddy.raw_loop "Is there a cheaper Telma 40?"')
    text, tracer = run(" ".join(sys.argv[1:]))
    for r in tracer.records:
        print(f"[{r['step']:>2}] {r['kind']:<10} {r.get('tool') or r.get('model') or ''}")
    print("\n" + (text or ""))
    print(f"\nTrace: {tracer.path}")
