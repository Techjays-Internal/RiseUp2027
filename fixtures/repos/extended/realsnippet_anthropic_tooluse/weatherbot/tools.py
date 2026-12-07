"""The get_weather tool: schema (as in the upstream example) and a local stub."""

tools = [
    {
        "name": "get_weather",
        "description": "Get the weather for a specific location",
        "input_schema": {
            "type": "object",
            "properties": {"location": {"type": "string"}},
        },
    }
]

FORECASTS = {"San Francisco": "The weather is 73f", "London": "The weather is 55f and rainy"}


def get_weather(location: str) -> str:
    return FORECASTS.get(location, "No forecast available")
