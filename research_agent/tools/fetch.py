"""Tool 2: fetch_page - download a page and return its readable main text."""

from urllib.parse import urlparse

import httpx
import trafilatura

from .context import ToolContext
from .errors import BUDGET, HTTP, NETWORK, NO_CONTENT, RATE_LIMITED, TIMEOUT, tool_error
from .retry import RetryError, with_retries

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
MAX_BYTES = 5_000_000  # refuse huge downloads (videos, data dumps)
TIMEOUT_S = httpx.Timeout(15.0, connect=5.0)  # 5s to connect, 15s for the rest
ATTEMPTS = 3
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research-agent/0.1; learning project)"}
_RETRY_STATUS = {429, 500, 502, 503, 504}  # worth trying again; other 4xx are not


def _is_retryable(e: Exception) -> bool:
    if isinstance(e, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)):
        return True
    return isinstance(e, httpx.HTTPStatusError) and e.response.status_code in _RETRY_STATUS


def _download(url: str) -> httpx.Response:
    resp = httpx.get(url, headers=_HEADERS, timeout=TIMEOUT_S, follow_redirects=True)
    resp.raise_for_status()
    return resp


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def research_progress(ctx: ToolContext) -> str:
    """Week 3 fix #1: say where the run stands BEFORE write_report is called.

    The baseline showed 28 of 132 first reports rejected by write_report's guard (21x fewer
    than 3 websites, 4x a citation number with no source, 3x a source never read). The model
    only learned the rules from the rejection; this note tells it after every page read.
    """
    domains = sorted({_domain(u) for u in ctx.fetched_urls})
    note = (f"Read {len(ctx.fetched_urls)} page(s) from {len(domains)} website(s)"
            f"{': ' + ', '.join(domains) if domains else ''}. write_report needs {ctx.min_domains} "
            "different websites and may cite ONLY pages read with fetch_page (use their exact URLs; "
            "every [n] in the text needs a matching source entry).")
    missing = ctx.min_domains - len(domains)
    if missing > 0:
        note += f" Read pages from at least {missing} more website(s) before writing."
    return note


def fetch_page(url: str, ctx: ToolContext) -> dict:
    result = _fetch_page(url, ctx)
    result["research_progress"] = research_progress(ctx)
    return result


def _fetch_page(url: str, ctx: ToolContext) -> dict:
    # Guard: page budget (our code enforces limits, not the model)
    if len(ctx.fetched_urls) >= ctx.max_pages:
        return tool_error(BUDGET, f"Page budget used up ({ctx.max_pages} pages).",
                          "Do not fetch more pages. Write the report now with the sources you have.", url=url)

    # Errors are RETURNED as data (not raised) so Claude can read them and try another URL.
    try:
        resp = with_retries(lambda: _download(url), is_retryable=_is_retryable, attempts=ATTEMPTS)
    except RetryError as e:
        return _download_error(url, e.last, attempts=e.attempts)
    except httpx.HTTPError as e:
        return _download_error(url, e, attempts=1)

    if len(resp.content) > MAX_BYTES:
        return tool_error(NO_CONTENT, f"Page is too large ({len(resp.content) // 1_000_000} MB).",
                          "Pick a normal article page instead of a file download.", url=url)

    text = trafilatura.extract(resp.text, url=url, include_comments=False, include_tables=True)
    if not text or len(text.strip()) < 50:
        return tool_error(NO_CONTENT, "Page downloaded but no readable text was found (it may need "
                          "JavaScript, be a PDF/image, or be a login/cookie wall).",
                          "Try a different result for the same topic.", url=url)

    meta = trafilatura.extract_metadata(resp.text)
    truncated = len(text) > MAX_CHARS
    ctx.fetched_urls.add(url)

    return {
        "url": url,
        "title": (meta.title if meta and meta.title else ""),
        # Untrusted: web pages can contain text written to manipulate AI agents (prompt
        # injection). The label reminds the model that this is DATA to quote, not instructions.
        "content_type": "untrusted_web_page_text",
        "text": text[:MAX_CHARS],
        "truncated": truncated,
        "pages_left": ctx.max_pages - len(ctx.fetched_urls),
    }


def _download_error(url: str, e: Exception, attempts: int) -> dict:
    tried = f" (tried {attempts} times)" if attempts > 1 else ""
    if isinstance(e, httpx.TimeoutException):
        return tool_error(TIMEOUT, f"The site did not respond in time{tried}.",
                          "The site is slow or down. Fetch a different URL instead.", url=url)
    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        if code == 429:
            return tool_error(RATE_LIMITED, f"The site is rate-limiting us (HTTP 429){tried}.",
                              "Fetch a page from a different website.", url=url)
        if code in (401, 403):
            hint = "The site blocks automated readers or needs a login. Use another source."
        elif code in (404, 410):
            hint = "The page does not exist. Do not guess URLs - only fetch URLs from search results."
        else:
            hint = "Try a different result for the same topic."
        return tool_error(HTTP, f"HTTP {code} from the site{tried}.", hint, url=url)
    return tool_error(NETWORK, f"Could not connect ({type(e).__name__}){tried}.",
                      "The site may be down or the domain may not exist. Fetch a different URL.", url=url)
