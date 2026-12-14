"""OpenAI function schemas for the market tools."""


def _schema(name: str, desc: str, arg: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]},
        },
    }


TOOL_SCHEMAS = [
    _schema("get_stock_price", "Latest price for a ticker symbol", "symbol"),
    _schema("get_news", "Recent headlines about a topic", "topic"),
]
