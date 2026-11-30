"""Smoke check: does the SubAPI endpoint support native OpenAI tool calling?"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()

from standup_copilot.data.datasources.llm_client import make_openai_client, model_name

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get the current weather for a city.",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]


def main() -> None:
    client = make_openai_client()
    messages = [{"role": "user", "content": "What's the weather in Paris? Use the tool."}]
    resp = client.chat.completions.create(model=model_name(), messages=messages, tools=TOOLS)
    msg = resp.choices[0].message
    ok = bool(msg.tool_calls)
    print(f"NATIVE_TOOL_CALLS={'OK' if ok else 'FAIL'}")
    print("RAW_MESSAGE:", msg.model_dump_json())
    if not ok:
        return
    call = msg.tool_calls[0]
    print("TOOL_CALL:", call.function.name, call.function.arguments)
    messages.append(
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.function.name, "arguments": call.function.arguments},
                }
            ],
        }
    )
    messages.append(
        {
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps({"city": "Paris", "temp_c": 18, "sky": "cloudy"}),
        }
    )
    final = client.chat.completions.create(model=model_name(), messages=messages, tools=TOOLS)
    print("FINAL_REPLY:", final.choices[0].message.content)


if __name__ == "__main__":
    main()
