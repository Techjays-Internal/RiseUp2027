"""Web search and page reading about the company: DuckDuckGo (no key) for search, direct fetch plus BeautifulSoup
for pages. Results are public pages, each cited by URL. If search fails, research is NOT ASSESSED, never guessed.
"""
import http.client
import ipaddress
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from verity.sources.passive import clean, is_public_host

TIMEOUT = 30
UA = "verity-security-assessment/0.1"  # Python's default user agent is blocked by some APIs


_CACHE: dict[str, tuple[float, object]] = {}
CACHE_TTL_S = 6 * 3600  # web answers barely change within hours; re-runs (e.g. after owner answers) reuse them


def _cached(key: str, make):
    """Answer from the cache, else call make() and keep the result unless it is None (a failure is never cached).
    ponytail: in-process cache; move to sqlite if several processes need to share it."""
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL_S:
        return hit[1]
    value = make()
    if value is not None:
        _CACHE[key] = (time.time(), value)
    return value


def _get_json(url: str, headers: dict, tries: int = 3):
    """GET JSON with retries (3 attempts with backoff), cached."""
    return _cached(url, lambda: _fetch_json(url, headers, tries))


def _fetch_json(url: str, headers: dict, tries: int):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **headers})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode(errors="replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404 or attempt == tries - 1:
                raise
        except Exception:
            if attempt == tries - 1:
                raise
        time.sleep(2 ** attempt)


def ddg_search(query: str, k: int = 5) -> list[dict] | None:
    """DuckDuckGo via the ddgs package: no key."""
    def fetch():
        try:
            from ddgs import DDGS
            rows = DDGS(timeout=TIMEOUT).text(query, region="wt-wt", max_results=k) or []
        except Exception:
            return None
        return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")} for r in rows]
    return _cached("ddg:" + query, fetch)


def search(query: str, k: int = 5) -> list[dict] | None:
    """DuckDuckGo results de-duplicated by URL. None means the search failed (not the same as "nothing found")."""
    got = ddg_search(query, k)
    if got is None:
        return None
    seen: set[str] = set()
    return [r for r in got if r["url"] and not (r["url"] in seen or seen.add(r["url"]))]


class _PublicOnly(urllib.request.HTTPRedirectHandler):
    """Search results are untrusted URLs: never follow one (or a redirect) to a private or local address."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _safe_url(newurl):
            raise urllib.error.URLError("redirect to a non-public address refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _pinned_address(host: str, port: int) -> str:
    """Resolve once; refuse unless every address is public; return the address we will actually connect to."""
    infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    if not infos or not all(ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise OSError(f"{host} does not resolve only to public addresses")
    return infos[0][4][0]


class _PinnedHTTP(http.client.HTTPConnection):
    def connect(self):  # connect to the vetted IP, so DNS can't be swapped between the check and the connect
        self.sock = socket.create_connection((_pinned_address(self.host, self.port), self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def connect(self):
        sock = socket.create_connection((_pinned_address(self.host, self.port), self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)  # SNI + cert check on the name


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_PinnedHTTP, req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PinnedHTTPS, req, context=ssl.create_default_context())


_page_opener = urllib.request.build_opener(_PinnedHTTPHandler, _PinnedHTTPSHandler, _PublicOnly)


def _safe_url(url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    return u.scheme in ("http", "https") and bool(u.hostname) and is_public_host(u.hostname)


PAGE_BYTES = 2_000_000


def read_page(url: str) -> dict | None:
    """Fetch a public page and keep its readable text (BeautifulSoup).
    Every connection, redirects included, goes to an address checked as public at connect time."""
    def fetch():
        if not _safe_url(url):
            return None
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; " + UA + ")",
                                                       "Accept": "text/html,text/plain"})
            with _page_opener.open(req, timeout=8) as resp:
                ctype = resp.headers.get("Content-Type", "")
                if "html" in ctype or "text/plain" in ctype:
                    return _clean_html(resp.read(PAGE_BYTES), resp.geturl(), "html" in ctype)
        except Exception:
            pass
        return None
    return _cached("page:" + url, fetch)


def _clean_html(raw: bytes, url: str, is_html: bool) -> dict:
    import re

    if not is_html:
        return {"url": url, "title": "", "content": raw.decode(errors="replace")}
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup.find_all(["script", "style", "noscript", "footer", "header", "nav", "menu", "aside", "svg", "form"]):
        tag.decompose()
    title = (soup.title.string or "").strip() if soup.title else ""
    text = re.sub(r"[ \t]{2,}", " ", soup.get_text(separator="\n", strip=True))
    return {"url": url, "title": title, "content": text}


def format_result(r: dict) -> str:
    return f"({clean(r.get('title', ''))} - {clean(r.get('url', ''))}) {clean(r.get('snippet', ''))}"


def breach_lookup(domain: str) -> list[dict] | None:
    """Have I Been Pwned breach list for a domain (free, no key).
    These are breaches of the site at this domain, i.e. the company itself. None = lookup failed."""
    try:
        data = _get_json("https://haveibeenpwned.com/api/v3/breaches?domain=" + urllib.parse.quote(domain), {})
    except urllib.error.HTTPError as e:
        return [] if e.code == 404 else None
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    return [{"title": str(b.get("Title") or ""), "date": str(b.get("BreachDate") or ""),
             "count": b.get("PwnCount") if isinstance(b.get("PwnCount"), int) else 0,
             "data": [str(x) for x in (b.get("DataClasses") or []) if isinstance(x, str)]}
            for b in data if isinstance(b, dict)]


def format_breaches(breaches: list[dict]) -> str:
    if not breaches:
        return "Have I Been Pwned: no breaches listed for this domain."
    return "\n".join(f"Have I Been Pwned: {clean(b['title'])} breach on {clean(b['date'])} (the site's user accounts), "
                     f"{int(b['count']):,} accounts, exposed: {clean(', '.join(b['data'][:6]))}" for b in breaches)
