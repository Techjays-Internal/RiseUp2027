"""Weather tool and its OpenAI function schema."""

import requests

WEATHER_API = "https://api.weather.example.com/v1/current"


def get_weather(city: str) -> dict:
    """Current weather for a city."""
    resp = requests.get(WEATHER_API, params={"q": city}, timeout=10)
    return resp.json()


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Current weather for a city",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }
]
TOOL_FUNCS = {"get_weather": get_weather}
