"""Tool 1: web_search - find candidate sources on the web (DuckDuckGo, no API key)."""

from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from .context import ToolContext
from .errors import NETWORK, RATE_LIMITED, TIMEOUT, tool_error
from .retry import RetryError, with_retries

ATTEMPTS = 3
TIMEOUT_S = 10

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


class _NoResults(Exception):
    """DuckDuckGo said 'no results'. Often it is really throttling us, so we retry it."""


def _is_retryable(e: Exception) -> bool:
    # Measured in week 1: the same query returned a false "no results" in 2 of 8 tries.
    # Rate limits and timeouts are also transient. Anything else is not retried.
    return isinstance(e, (_NoResults, RatelimitException, TimeoutException))


def _search(query: str, n: int) -> list:
    try:
        raw = DDGS(timeout=TIMEOUT_S).text(query, max_results=n)
    except DDGSException as e:
        if "no results" in str(e).lower():
            raise _NoResults(str(e)) from e
        raise
    if not raw:
        raise _NoResults("empty result list")
    return raw


def web_search(query: str, ctx: ToolContext, max_results: int = 5) -> dict:
    """The real function our code runs when Claude asks for web_search."""
    try:
        raw = with_retries(lambda: _search(query, max_results + 3),  # a few extra, ads get dropped
                           is_retryable=_is_retryable, attempts=ATTEMPTS)
    except RetryError as e:
        if isinstance(e.last, _NoResults):
            return {"query": query, "results": [],
                    "note": f"No matching pages found (searched {ATTEMPTS} times).",
                    "hint": "Rephrase with fewer or different keywords. If several phrasings find "
                            "nothing, the information may not be public - say so in the report."}
        if isinstance(e.last, RatelimitException):
            return tool_error(RATE_LIMITED, f"The search engine is rate-limiting us (tried {ATTEMPTS} times).",
                              "Work with the results and pages you already have, or try one more "
                              "search later with a different query.", retryable=True, query=query)
        return tool_error(TIMEOUT, f"The search engine did not respond in time (tried {ATTEMPTS} times).",
                          "Try one more search with a shorter query, or continue with what you have.",
                          retryable=True, query=query)
    except DDGSException as e:
        return tool_error(NETWORK, f"Search failed: {str(e)[:200]}",
                          "Try a different query, or continue with the sources you have.", query=query)

    # Defend against malformed results: skip anything that is not a dict with an absolute URL.
    # (Seen in a real trace: a relative '/go/v1/...' link returned as a result URL.)
    results = []
    for r in raw:
        url = r.get("href", "") if isinstance(r, dict) else ""
        if not isinstance(url, str) or not url.startswith(("http://", "https://")) \
                or any(m in url for m in _AD_MARKERS):
            continue
        results.append({"title": str(r.get("title") or "")[:200], "url": url,
                        "snippet": str(r.get("body") or "")[:300]})
        if len(results) == max_results:
            break

    out = {"query": query, "results": results}
    if not results:
        out["note"] = "The search returned only ads or broken links."
        out["hint"] = "Rephrase the query and search again."
    return out
