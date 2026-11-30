"""Tool 2: fetch_page - download a page and return its readable main text."""

import httpx
import trafilatura

from .context import ToolContext

SCHEMA = {
    "name": "fetch_page",
    "description": (
        "Download a web page and return its main readable text (menus, ads and HTML "
        "removed). Long pages are truncated. Only pages fetched with this tool may be "
        "cited in the final report. There is a limited page budget per run, so pick the "
        "most relevant URLs."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "Full URL starting with http:// or https://"},
        },
        "required": ["url"],
    },
}

MAX_CHARS = 8000  # about 2,000 tokens - keeps one page from flooding Claude's context
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research-agent/0.1; learning project)"}


def fetch_page(url: str, ctx: ToolContext) -> dict:
    # Guard 1: page budget (our code enforces limits, not the model)
    if len(ctx.fetched_urls) >= ctx.max_pages:
        return {"url": url, "error": f"Page budget used up ({ctx.max_pages} pages). Write the report now."}

    if not url.startswith(("http://", "https://")):
        return {"url": url, "error": "URL must start with http:// or https://"}

    # Errors are RETURNED as data (not raised) so Claude can read them and try another URL.
    try:
        resp = httpx.get(url, headers=_HEADERS, timeout=15, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        return {"url": url, "error": f"Could not download page: {type(e).__name__}: {e}"}

    text = trafilatura.extract(resp.text, url=url, include_comments=False, include_tables=True)
    if not text:
        return {"url": url, "error": "Page downloaded but no readable text found (maybe JS-only or a PDF)."}

    meta = trafilatura.extract_metadata(resp.text)
    truncated = len(text) > MAX_CHARS
    ctx.fetched_urls.add(url)

    return {
        "url": url,
        "title": (meta.title if meta and meta.title else ""),
        "text": text[:MAX_CHARS],
        "truncated": truncated,
        "pages_left": ctx.max_pages - len(ctx.fetched_urls),
    }
