"""Deep research on the company.

The loop:  plan queries -> search -> read the pages -> critique the coverage and search again (early stop) ->
extract.  A Verity finding must quote its source, so the last step extracts VERBATIM passages (not a summary),
and code keeps a passage
only if it really is on the page and the page is about this company. LLM output never becomes evidence by
itself; only page text does.

This step only reads public pages. Active probes are separate (sources/active.py) and need the owner's yes.
"""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from verity import prompts
from verity.agent.evidence import norm
from verity.sources import research

MAX_ROUNDS = 3        # 3 rounds keep a live run near a minute
MAX_PAGES = 8         # pages read in total
PAGE_CHARS = 20_000   # text kept per page for extraction
MAX_PER_PAGE = 3      # passages kept per page
BUDGET_S = 75         # whole research step; the owner is waiting on screen
TOPICS = {"breach", "incident", "leak", "certification", "security_practice", "vendor"}


@dataclass
class Passage:
    url: str
    title: str
    topic: str
    quote: str


@dataclass
class Research:
    passages: list[Passage] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    pages_read: list[str] = field(default_factory=list)
    dropped_results: int = 0   # search results not about the company
    dropped_quotes: int = 0    # extracted passages that were not on the page word for word
    error: str | None = None


def _json_call(system: str, user: str) -> dict:
    """One JSON-only model call. Any failure returns {} and the caller falls back."""
    from openai import OpenAI
    try:
        client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                        api_key=os.getenv("OPENAI_API_KEY", "local-dev"), max_retries=1, timeout=120)
        r = client.chat.completions.create(model=os.getenv("VERITY_MODEL", "claude"),
                                           messages=[{"role": "system", "content": system},
                                                     {"role": "user", "content": user}])
        text = r.choices[0].message.content or ""
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0)) if m else {}
    except Exception:
        return {}


def _default_queries(c: dict) -> list[str]:
    n, d = c["name"], c["domain"]
    return [f'"{n}" data breach', f'"{n}" security incident OR hacked', f"{d} security trust compliance",
            f'"{n}" SOC 2 OR ISO 27001', f"{d} privacy policy subprocessors"]


def plan(c: dict) -> list[str]:
    out = _json_call(prompts.text("researcher", "plan.md"), json.dumps({"company": c["name"], "domain": c["domain"]}))
    qs = [q.strip() for q in out.get("queries", []) if isinstance(q, str) and q.strip()][:6]
    return qs or _default_queries(c)


def critique(c: dict, used: list[str], titles: list[str]) -> tuple[bool, list[str]]:
    out = _json_call(prompts.text("researcher", "critique.md"),
                     json.dumps({"company": c["name"], "domain": c["domain"], "queries_used": used, "pages_found": titles}))
    qs = [q.strip() for q in out.get("queries", []) if isinstance(q, str) and q.strip() and q not in used][:3]
    return bool(out.get("done", not qs)), qs


def extract(c: dict, page: dict) -> tuple[list[Passage], int]:
    out = _json_call(prompts.text("researcher", "extract.md"),
                     json.dumps({"company": c["name"], "domain": c["domain"], "url": page["url"],
                                 "title": page["title"], "page": page["content"][:PAGE_CHARS]}))
    body, kept, dropped = norm(page["content"]), [], 0
    for p in out.get("passages", []) if isinstance(out.get("passages"), list) else []:
        q, topic = str(p.get("quote", "")).strip(), str(p.get("topic", ""))
        if len(q) < 20 or topic not in TOPICS:
            continue
        if norm(q) not in body:      # the model may not paraphrase: keep only text that is on the page
            dropped += 1
            continue
        kept.append(Passage(page["url"], page["title"], topic, q))
        if len(kept) == MAX_PER_PAGE:
            break
    return kept, dropped


def run(company: dict, is_relevant, progress=lambda text: None) -> Research:
    """is_relevant(result) -> bool decides if a search result is about this company (Verity's about_company)."""
    out, seen, t0 = Research(), set(), time.monotonic()
    progress("Planning the searches")
    queries = plan(company)
    pool = ThreadPoolExecutor(max_workers=6)
    try:
        for rnd in range(1, MAX_ROUNDS + 1):
            out.queries += queries
            progress(f"Searching the web, round {rnd}: {len(queries)} searches")
            got = list(pool.map(research.search, queries))
            if rnd == 1 and all(g is None for g in got):
                return Research(error="every search provider failed", queries=out.queries)
            results = [r for rs in got for r in (rs or [])]
            fresh = []
            for r in results:
                url = str(r.get("url", ""))
                if not url.startswith(("https://", "http://")) or url in seen:
                    continue
                seen.add(url)
                if is_relevant(r):
                    fresh.append(url)
                else:
                    out.dropped_results += 1
            # Half the reading budget at most for the company's own site, so outside sources (news, breach
            # trackers) are read too: they are what can show a reported breach.
            dom = company["domain"].lower()
            own = lambda u: (urlsplit(u).hostname or "").lower().removeprefix("www.") == dom
            room = MAX_PAGES - len(out.pages_read)
            own_room = max(0, MAX_PAGES // 2 - sum(map(own, out.pages_read)))
            outside = [u for u in fresh if not own(u)]
            fresh = ([u for u in fresh if own(u)][:own_room] + outside)[:room]
            for url in fresh:
                progress(f"Reading {url.split('//', 1)[-1][:70]}")
            pages = [p for p in pool.map(research.read_page, fresh) if p and p.get("content")]
            for page in pages:
                out.pages_read.append(page["url"])
            for kept, dropped in pool.map(lambda p: extract(company, p), pages):
                out.passages += kept
                out.dropped_quotes += dropped
            if rnd == MAX_ROUNDS or len(out.pages_read) >= MAX_PAGES or time.monotonic() - t0 > BUDGET_S * 0.6:
                break  # a new round costs ~20-30 s; don't start one late
            progress("Checking what is still missing")
            done, queries = critique(company, out.queries, out.pages_read)
            if done or not queries:
                break
    finally:
        pool.shutdown(wait=False)
    return out


def format_passage(p: Passage) -> str:
    return f"({research.clean(p.title)} - {research.clean(p.url)}) [{p.topic}] {research.clean(p.quote)}"
