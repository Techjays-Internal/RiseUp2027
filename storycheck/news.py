"""Fetch, store and search news articles. Plain code, no model.

live:     feeds are fetched now, article pages are fetched when first read
snapshot: everything comes from a saved JSON file, nothing touches the network
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .outlets import OUTLETS

UA = "Mozilla/5.0 (compatible; story-check/0.1)"
FEED_TIMEOUT_S = 15
PAGE_TIMEOUT_S = 15
MAX_TEXT_CHARS = 6000          # stored per article
MIN_FULL_TEXT_CHARS = 600      # below this the page gave us no real article body

STOP = set("the a an and or of in on at to for from by with as is are was were be been it its this that "
           "over after before into about new news says say said will has have had not but than then "
           "what who how why when where which their his her they them you your our".split())

WIRE_RE = re.compile(r"\((Reuters|AP|AFP|PTI|ANI|Bloomberg)\)|^(Reuters|AFP|PTI)")


def _get(url: str, timeout: int) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(3_000_000)


def clean_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style|noscript|figure|figcaption|svg)[^>]*>.*?</\1>", " ", s or "")
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _tag(el) -> str:
    return el.tag.split("}")[-1].lower()


def parse_feed(xml_bytes: bytes) -> list[dict]:
    """RSS, RDF and Atom. Returns title, summary, url, published per item."""
    root = ET.fromstring(xml_bytes)
    out = []
    for el in root.iter():
        if _tag(el) not in ("item", "entry"):
            continue
        f = {"title": "", "summary": "", "url": "", "published": "", "body": ""}
        for c in el:
            t, text = _tag(c), (c.text or "").strip()
            if t == "title":
                f["title"] = clean_html(text)
            elif t in ("description", "summary"):
                f["summary"] = clean_html(text)
            elif t in ("encoded", "content"):
                f["body"] = clean_html(text)
            elif t == "link":
                f["url"] = f["url"] or text or c.attrib.get("href", "")
            elif t in ("pubdate", "published", "updated", "date"):
                f["published"] = f["published"] or text
        if f["title"] and f["url"]:
            out.append(f)
    return out


def parse_time(s):
    """A stated time as UTC, or None when there is none or it cannot be read. Never a guess."""
    if not s or not isinstance(s, str) or s == "unknown":
        return None
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def iso(d) -> str:
    return d.strftime("%Y-%m-%dT%H:%MZ") if d else "unknown"


MODIFIED_META = ("article:modified_time", "og:updated_time", "datemodified", "last-modified")


def page_times(page: str) -> tuple[str, list]:
    """What the page itself states: (time last modified, live-blog entries).

    Modified time comes from a meta tag or from JSON-LD dateModified. Live-blog entries come only
    from JSON-LD LiveBlogPosting, each with its own time and text. Anything not stated is
    "unknown" or an empty list."""
    modified, entries = None, []
    for tag in re.findall(r"(?is)<meta\b[^>]*>", page):
        attrs = {k.lower(): v for k, v in re.findall(r"([\w:-]+)\s*=\s*[\"']([^\"']*)[\"']", tag)}
        key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        if key in MODIFIED_META:
            modified = modified or parse_time(attrs.get("content", ""))

    def walk(o):
        nonlocal modified
        if isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, dict):
            modified = modified or parse_time(o.get("dateModified"))
            if "LiveBlogPosting" in str(o.get("@type", "")):
                for u in o.get("liveBlogUpdate") or []:
                    when = parse_time(u.get("datePublished")) if isinstance(u, dict) else None
                    body = clean_html(str(u.get("articleBody") or "")) if isinstance(u, dict) else ""
                    if when and body:
                        entries.append({"time": iso(when), "text": body})
            for x in o.values():
                walk(x)

    for block in re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page):
        try:
            walk(json.loads(block))
        except ValueError:
            continue
    return iso(modified), entries


def extract_article_text(page: str) -> str:
    """Paragraph text of an article page. Deliberately simple: <p> blocks of real length."""
    page = re.sub(r"(?is)<(script|style|noscript|header|footer|nav|aside|form)[^>]*>.*?</\1>", " ", page)
    paras = [clean_html(p) for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", page)]
    paras = [p for p in paras if len(p) >= 60]
    return "\n".join(paras)[:MAX_TEXT_CHARS]


def detect_wire(text: str) -> str | None:
    """A wire credit in the dateline, e.g. "LONDON (Reuters) -". Photo credits do not count."""
    m = WIRE_RE.search(text[:500])
    return (m.group(1) or m.group(2)) if m else None


def terms(query: str) -> list[str]:
    # Long words are cut to 6 letters so "evacuation" finds "evacuated". Crude on purpose.
    return [w[:6] for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) >= 3 and w not in STOP]


class Corpus:
    def __init__(self, articles: dict[str, dict], offline: bool, failures: list | None = None):
        self.articles = articles
        self.offline = offline
        self.failures = failures or []   # feeds that could not be fetched, reported not hidden

    # ---- build / load / save ----
    @classmethod
    def live(cls, outlets: dict | None = None) -> "Corpus":
        outlets = outlets or OUTLETS
        jobs = [(key, url) for key, o in outlets.items() for url in o["feeds"]]
        articles, failures = {}, []

        def one(job):
            key, url = job
            try:
                return key, parse_feed(_get(url, FEED_TIMEOUT_S)), None
            except Exception as e:  # a dead feed must not stop the run
                return key, [], f"{type(e).__name__}: {e}"

        with ThreadPoolExecutor(max_workers=8) as pool:
            for key, items, err in pool.map(one, jobs):
                if err:
                    failures.append({"outlet": key, "error": err[:120]})
                o = outlets[key]
                for it in items[:60]:
                    aid = f"{key}-{hashlib.sha1(it['url'].encode()).hexdigest()[:5]}"
                    body = it["body"] if len(it["body"]) >= MIN_FULL_TEXT_CHARS else None
                    articles[aid] = {"id": aid, "outlet": key, "outlet_name": o["name"],
                                     "country": o["country"], "region": o["region"],
                                     "title": it["title"], "summary": it["summary"][:500],
                                     "url": it["url"], "published": it["published"],
                                     "text": body[:MAX_TEXT_CHARS] if body else None, "full_text": bool(body)}
        return cls(articles, offline=False, failures=failures)

    @classmethod
    def load(cls, path: Path) -> "Corpus":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls({a["id"]: a for a in data["articles"]}, offline=True, failures=data.get("failures", []))

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps({"articles": list(self.articles.values()),
                                          "failures": self.failures}, ensure_ascii=False, indent=1),
                              encoding="utf-8")

    def only(self, outlet_keys: list[str]) -> "Corpus":
        keep = {k: a for k, a in self.articles.items() if a["outlet"] in outlet_keys}
        return Corpus(keep, self.offline, self.failures)

    # ---- tools ----
    def search(self, query: str, per_outlet: int = 2, limit: int = 10) -> list[dict]:
        q = terms(query)
        if not q:
            return []
        need = min(len(q), 2)
        scored = []
        for a in self.articles.values():
            title, rest = a["title"].lower(), (a["summary"] or "").lower()
            hit = [t for t in q if t in title or t in rest]
            if len(hit) < need:
                continue
            score = sum(3 if t in title else 1 for t in hit)
            scored.append((score, a["id"]))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out, per = [], {}
        for _, aid in scored:
            a = self.articles[aid]
            if per.get(a["outlet"], 0) >= per_outlet:
                continue
            per[a["outlet"]] = per.get(a["outlet"], 0) + 1
            out.append(a)
            if len(out) >= limit:
                break
        return out

    def read(self, aid: str) -> dict | None:
        """Article with its text. In live mode the page is fetched on first read."""
        a = self.articles.get(aid)
        if a is None:
            return None
        if a.get("text") is None and not self.offline:
            try:
                page = _get(a["url"], PAGE_TIMEOUT_S).decode("utf-8", "replace")
                text = extract_article_text(page)
                a["modified"], a["entries"] = page_times(page)
            except Exception:
                text = ""
            a["full_text"] = len(text) >= MIN_FULL_TEXT_CHARS
            a["text"] = text if a["full_text"] else (a["summary"] or a["title"])
        if a.get("text") is None:
            a["text"], a["full_text"] = (a["summary"] or a["title"]), False
        a["wire"] = detect_wire(a["text"])
        # Times the page did not state stay "unknown". Saved articles were stored as text only.
        a.setdefault("modified", "unknown")
        a.setdefault("entries", [])
        return a
