"""Weather tool and its OpenAI function schema."""

import requests


def fetch_weather(city: str) -> str:
    """Fetch a short weather report for a city."""
    resp = requests.get(f"https://wttr.in/{city}", params={"format": "3"}, timeout=10)
    return resp.text[:300]


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fetch_weather",
            "description": "Current weather for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]
TOOL_FUNCS = {"fetch_weather": fetch_weather}
