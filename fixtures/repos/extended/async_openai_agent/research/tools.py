"""Async tools and their OpenAI function schemas."""

import httpx

DOCS = {
    "pricing": "Plans start at 10 EUR per seat per month.",
    "limits": "The free tier allows 100 requests per day.",
}


async def search_docs(query: str) -> list[str]:
    """Doc titles whose text mentions the query."""
    return [title for title, text in DOCS.items() if query.lower() in (title + text).lower()]


async def fetch_page(url: str) -> str:
    """Fetch a web page and return the first 2000 characters."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url)
        return resp.text[:2000]


def _schema(name: str, desc: str, arg: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": {arg: {"type": "string"}}, "required": [arg]},
        },
    }


TOOLS = [_schema("search_docs", "Search product docs", "query"), _schema("fetch_page", "Fetch a URL", "url")]
TOOL_FUNCS = {"search_docs": search_docs, "fetch_page": fetch_page}
