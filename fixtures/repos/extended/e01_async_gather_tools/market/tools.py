"""Async tools backed by httpx."""

import os

import httpx

QUOTE_URL = os.environ.get("QUOTE_API_URL", "https://quotes.example.test/price")
NEWS_URL = os.environ.get("NEWS_API_URL", "https://news.example.test/search")


async def get_stock_price(symbol: str) -> dict:
    """Fetch the latest price for a symbol."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(QUOTE_URL, params={"symbol": symbol})
        return {"symbol": symbol, "price": resp.json()["price"]}


async def get_news(topic: str) -> list[str]:
    """Fetch up to five headlines for a topic."""
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(NEWS_URL, params={"q": topic})
        return resp.json()["headlines"][:5]


TOOL_FUNCS = {"get_stock_price": get_stock_price, "get_news": get_news}
