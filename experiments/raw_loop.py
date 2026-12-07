"""Tuesday: a hand-written agent loop with no framework, kept for comparison.

model call -> tool call -> tool result -> repeat, until the model answers or MAX_STEPS is hit.
Run: python experiments/raw_loop.py W-1002
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from openai import OpenAI

from warrantylens.tools import get_claim, get_vehicle_build

MAX_STEPS = 6

# Hand-written JSON schemas: one per tool, kept in sync with the Python signatures by hand.
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "get_claim",
        "description": "Look up a warranty claim by ID.",
        "parameters": {"type": "object", "properties": {"claim_id": {"type": "string"}}, "required": ["claim_id"]}}},
    {"type": "function", "function": {
        "name": "get_vehicle_build",
        "description": "List the parts fitted to a vehicle at build time.",
        "parameters": {"type": "object", "properties": {"vehicle_id": {"type": "string"}}, "required": ["vehicle_id"]}}},
]
FUNCTIONS = {"get_claim": get_claim, "get_vehicle_build": get_vehicle_build}

SYSTEM = (
    "You identify which part failed in a warranty claim. Look up the claim. If it has no part number, "
    "look up the vehicle build and pick the part the mechanic note says was replaced. "
    "Answer with the part number and component, or say you cannot tell."
)


def run(claim_id: str) -> None:
    load_dotenv()
    client = OpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                    max_retries=0, timeout=150)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"Claim {claim_id}"}]

    for step in range(1, MAX_STEPS + 1):
        start = time.perf_counter()
        response = client.chat.completions.create(
            model=os.environ["OPENAI_MODEL"], messages=messages, tools=TOOL_SCHEMAS, parallel_tool_calls=False)
        latency = time.perf_counter() - start
        msg, usage = response.choices[0].message, response.usage
        print(f"[step {step}] model call  {latency:.1f}s  tokens in={usage.prompt_tokens} out={usage.completion_tokens}")

        if not msg.tool_calls:
            print(f"[answer] {msg.content}")
            return

        # The assistant message must be echoed back exactly, then one tool message per call.
        messages.append({"role": "assistant", "content": msg.content,
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for call in msg.tool_calls:
            args = json.loads(call.function.arguments)
            result = FUNCTIONS[call.function.name](**args)
            print(f"[step {step}] tool {call.function.name}({args}) -> {json.dumps(result)[:160]}")
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    print(f"[stopped] hit MAX_STEPS={MAX_STEPS} without an answer")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "W-1002")
