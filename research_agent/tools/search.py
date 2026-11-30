"""Tool 1: web_search - find candidate sources on the web (DuckDuckGo, no API key)."""

import time

from ddgs import DDGS
from ddgs.exceptions import DDGSException

from .context import ToolContext

MAX_ATTEMPTS = 3

# What Claude sees. The description tells it WHEN and HOW to use the tool.
SCHEMA = {
    "name": "web_search",
    "description": (
        "Search the web. Returns up to `max_results` results, each with title, url and a "
        "short snippet. Snippets are NOT enough evidence on their own - use fetch_page to "
        "read the most promising results. Use specific queries, and call this several "
        "times for different sub-topics of the question."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query."},
            "max_results": {
                "type": "integer",
                "description": "How many results to return (1-10). Default 5.",
            },
        },
        "required": ["query"],
    },
}

# Ad redirect links look like real results; drop them.
_AD_MARKERS = ("bing.com/aclick", "duckduckgo.com/y.js")


def web_search(query: str, ctx: ToolContext, max_results: int = 5) -> dict:
    """The real function our code runs when Claude asks for web_search."""
    max_results = max(1, min(int(max_results), 10))
    # DuckDuckGo sometimes answers "No results found" when it is really throttling us
    # (measured: the same query returned 0 results in 2 of 8 tries). So an empty answer is
    # retried before we believe it. Rate limits / timeouts are other errors and still raise.
    for attempt in range(MAX_ATTEMPTS):
        try:
            raw = DDGS().text(query, max_results=max_results + 3)  # a few extra, ads get dropped
            break
        except DDGSException as e:
            if "no results" not in str(e).lower():
                raise
            if attempt == MAX_ATTEMPTS - 1:
                return {"query": query, "results": [],
                        "note": f"No matching pages found (searched {MAX_ATTEMPTS} times)."}
            time.sleep(1 + attempt)  # short backoff: 1s, then 2s

    results = []
    for r in raw:
        url = r.get("href", "")
        if not url or any(m in url for m in _AD_MARKERS):
            continue
        results.append({"title": r.get("title", ""), "url": url, "snippet": r.get("body", "")[:300]})
        if len(results) == max_results:
            break

    return {"query": query, "results": results}
