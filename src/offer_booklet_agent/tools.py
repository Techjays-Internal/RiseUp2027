"""The agent's tools. Shared by the hand-written loop and the Pydantic AI agent.

Tools are plain functions over a RunState so both agents call exactly the same
code, and every call goes through RunState.call(), which writes it to the trace.
"""

import copy
import json
import random
import re
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .config import FETCH_RETRIES, FETCH_TIMEOUT, MAX_COST_USD, MOCK_DATA
from .tracing import Tracer

PRICE_RE = re.compile(r"₹\s*([\d,]+(?:\.\d+)?)")
WAS_SELECTORS = "s, del, .was, .mrp"
NOW_SELECTORS = ".price, .now, .deal-price"
NAME_SELECTORS = "h1, h2, h3, .name, .title"
_sleep = time.sleep  # retry backoff; tests replace it to run fast
# Context guards: a real offers page can be huge, and card text is where injected instructions hide.
MAX_PRODUCTS_PER_PAGE = 60
MAX_CARD_TEXT = 300
MAX_REPEATS = 3  # identical tool calls with nothing changed in between, before the run is stopped


class ToolError(Exception):
    """An error the model should see and can act on (not a crash)."""


class RunStopped(Exception):
    """A harness guard ended the run (loop, budget). Not shown to the model: the run ends cleanly here."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


Confirm = Callable[[str, list[dict]], bool]  # (booklet title, offers) -> approved?


# Week 2: tool arguments are checked against these before a tool runs, for both agents. subAPI passes the
# model's arguments through unchecked, and the raw loop had no validation of its own.
class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FindStoresArgs(_Args):
    location: str = Field(min_length=1)


class FetchStorePageArgs(_Args):
    store_id: str = Field(min_length=1)
    page: int = Field(1, ge=1)


class BookletItem(_Args):
    store_id: str
    sku: str
    offer_label: str | None = Field(None, description="Short label for deals without a price drop, "
                                                      "e.g. 'Buy 1 Get 1 Free'")


class CreateBookletArgs(_Args):
    title: str = Field(min_length=1)
    items: list[BookletItem]


def _describe(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in exc.errors())


def load_directory() -> dict:
    return json.loads((MOCK_DATA / "stores.json").read_text())


def _price(text: str | None) -> float | None:
    if not text:
        return None
    m = PRICE_RE.search(text)
    return float(m.group(1).replace(",", "")) if m else None


def parse_offer_page(html: str) -> dict:
    """Turn a store page into product records. Pure code, no LLM: it only reports
    what the page says. Deciding what counts as a real offer is the agent's job."""
    soup = BeautifulSoup(html, "html.parser")
    products = []
    for card in soup.select("[data-sku]"):
        # Broken HTML (an unclosed tag) can nest the next cards inside this one; read only this card's own text.
        card = copy.copy(card)
        for nested in card.select("[data-sku]"):
            nested.decompose()
        name_el = card.select_one(NAME_SELECTORS)
        was_el = card.select_one(WAS_SELECTORS)
        now_el = card.select_one(NOW_SELECTORS)
        products.append({
            "sku": card["data-sku"],
            "name": name_el.get_text(" ", strip=True) if name_el else None,
            "current_price": _price(now_el.get_text() if now_el else None),
            "previous_price": _price(was_el.get_text() if was_el else None),
            "card_text": " ".join(card.get_text(" ", strip=True).split()),
        })
    for card in soup.select("[data-sku]"):
        card.decompose()
    banners = [" ".join(el.get_text(" ", strip=True).split()) for el in soup.select(".banner")]
    next_link = soup.select_one("a.next")
    return {"products": products, "banners": banners, "next_page": next_link["href"] if next_link else None}


@dataclass
class RunState:
    tracer: Tracer
    directory: dict = field(default_factory=load_directory)
    seen_products: dict[tuple[str, str], dict] = field(default_factory=dict)  # (store_id, sku) -> product
    pages_read: dict[str, dict[int, bool]] = field(default_factory=dict)  # store_id -> {page: has_next_page}
    booklet: dict | None = None
    output_dir: Path | None = None
    # Asked before create_booklet writes anything. None = no one to ask, so the write is refused.
    confirm: Confirm | None = None
    max_cost_usd: float = MAX_COST_USD
    _last_call: dict[str, int] = field(default_factory=dict)  # call key -> value of _changes just after it ran
    _changes: int = 0  # successful tool calls so far (each one can change what the agent knows)
    _repeats: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def call(self, name: str, /, **args):
        """Run a tool by name, trace it, and turn every failure into a result the model can read and act on.
        The model never sees a stack trace; the trace keeps it."""
        if name not in TOOLS:
            result = {"error": f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS)}."}
            self.tracer.tool_call(name, args, result, 0, error=result["error"])
            return result
        key = f"{name}:{json.dumps(args, sort_keys=True, default=str)}"
        if repeat := self._check_repeat(key, name, args):
            self.tracer.tool_call(name, args, repeat, 0, error=repeat["error"])
            return repeat
        fn, schema = TOOLS[name], ARG_MODELS[name]
        start = time.perf_counter()
        try:
            checked = schema.model_validate(args)
            result = fn(self, **checked.model_dump())
            self.tracer.tool_call(name, args, result, (time.perf_counter() - start) * 1000)
            with self._lock:
                self._changes += 1
                self._last_call[key] = self._changes
            return result
        except ValidationError as exc:
            msg = f"Invalid arguments for {name}: {_describe(exc)}. Fix the arguments and call it again."
        except ToolError as exc:
            msg = str(exc)
        except RunStopped:
            raise
        except Exception as exc:  # a bug in a tool must not crash the run or leak internals to the model
            self.tracer.log("tool_exception", tool=name, traceback=traceback.format_exc())
            msg = (f"{name} failed with an internal error ({type(exc).__name__}). Try once more; if it fails "
                   "again, skip it and tell the shopper what could not be checked.")
            result = {"error": msg}  # not recorded for loop detection: the message invites one retry
            self.tracer.tool_call(name, args, result, (time.perf_counter() - start) * 1000, error=msg)
            return result
        with self._lock:
            self._last_call[key] = self._changes
        result = {"error": msg}
        self.tracer.tool_call(name, args, result, (time.perf_counter() - start) * 1000, error=msg)
        return result

    def forget_call_history(self) -> None:
        """On a restart with a clean history the model must be able to call the same tools again."""
        with self._lock:
            self._last_call.clear()
            self._repeats = 0

    def _check_repeat(self, key: str, name: str, args: dict) -> dict | None:
        """Loop detection: the same tool with the same arguments, and no other successful call since it last
        ran, can't give a different answer. Refuse it; after MAX_REPEATS refusals, stop the run."""
        with self._lock:
            if self._last_call.get(key) != self._changes:
                return None
            self._repeats += 1
            repeats = self._repeats
        self.tracer.log("loop_detected", tool=name, args=args, repeats=repeats)
        if repeats >= MAX_REPEATS:
            raise RunStopped("loop", f"the agent repeated identical tool calls {repeats} times "
                                     f"(last: {name} {args})")
        return {"error": f"You already called {name} with exactly these arguments and nothing has changed since, "
                         "so the result would be the same. Use the earlier result and move on; "
                         "do not repeat this call."}

    def check_budget(self) -> None:
        """Called before every model request. Stops the run if the next call would likely take it over the
        cost cap (estimate: the next call costs at least as much as the last one, since history only grows)."""
        totals = self.tracer.totals()
        if totals["cost_usd"] is None:  # no price for this model: the cap can't be enforced (run_start says so)
            return
        costs = [e["cost_usd"] for e in self.tracer.events if e["event"] == "model_call" and e["cost_usd"]]
        projected = totals["cost_usd"] + (costs[-1] if costs else 0)
        if projected > self.max_cost_usd:
            self.tracer.log("budget_exceeded", spent_usd=totals["cost_usd"], projected_usd=round(projected, 6),
                            cap_usd=self.max_cost_usd)
            raise RunStopped("budget", f"cost cap ${self.max_cost_usd:.2f} reached (spent "
                                       f"${totals['cost_usd']:.4f}, next call would take it to about "
                                       f"${projected:.4f})")

    def http_get(self, url: str, what: str) -> httpx.Response:
        """GET with a per-attempt timeout and retries with exponential backoff + jitter on timeouts, connection
        errors, 429 and 5xx. Other 4xx are not retried. Raises ToolError once the attempts run out."""
        attempts = 1 + FETCH_RETRIES
        for attempt in range(1, attempts + 1):
            try:
                resp = httpx.get(url, timeout=FETCH_TIMEOUT, headers={"X-Run-Id": self.tracer.run_id})
                if resp.status_code != 429 and resp.status_code < 500:
                    return resp
                reason = f"HTTP {resp.status_code}"
            except httpx.TimeoutException:
                reason = f"no response within {FETCH_TIMEOUT:g} s"
            except httpx.TransportError as exc:
                reason = f"connection failed ({type(exc).__name__})"
            if attempt == attempts:
                raise ToolError(f"{what} is unreachable ({reason}, {attempts} attempts). "
                                "Skip this store and mention it in the summary.")
            wait = 0.5 * 2 ** (attempt - 1) + random.uniform(0, 0.25)
            self.tracer.log("tool_retry", what=what, attempt=attempt, reason=reason, wait_s=round(wait, 2))
            _sleep(wait)


def find_stores(state: RunState, location: str) -> dict:
    query = location.lower()
    locations = state.directory["locations"]
    matched = [key for key, loc in locations.items()
               if key in query or any(alias in query for alias in loc["aliases"])]
    if not matched:
        return {"stores": [], "message": "No stores found for this location.",
                "known_locations": [loc["display"] for loc in locations.values()]}
    stores = [
        {"store_id": s["id"], "name": s["name"], "location": locations[s["location"]]["display"],
         "categories": s["categories"], "has_offers_page": s["offers_url"] is not None}
        for s in state.directory["stores"] if s["location"] in matched
    ]
    return {"stores": stores}


def fetch_store_page(state: RunState, store_id: str, page: int = 1) -> dict:
    store = next((s for s in state.directory["stores"] if s["id"] == store_id), None)
    if store is None:
        raise ToolError(f"Unknown store_id '{store_id}'. Use a store_id returned by find_stores.")
    if store["offers_url"] is None:
        raise ToolError(f"{store['name']} has no online offers page. Skip this store.")
    if page < 1:
        raise ToolError("page must be 1 or more.")
    from .mock_server import base_url  # the mock sites, served over local HTTP

    url = f"{base_url()}/{re.sub(r'-\d+\.html$', f'-{page}.html', store['offers_url'])}"
    try:
        resp = state.http_get(url, f"{store['name']} website")
    except ToolError:
        if page > 1:  # tried and failed: don't let the unread-page check in create_booklet wait for it
            state.pages_read.setdefault(store_id, {})[page] = False
        raise
    if resp.status_code == 404 and page > 1:
        state.pages_read.setdefault(store_id, {})[page] = False
    if resp.status_code == 404:
        if page == 1:
            raise ToolError(f"{store['name']} offers page was not found (HTTP 404). Skip this store.")
        raise ToolError(f"{store['name']} has no page {page}. You have all its pages.")
    if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
        raise ToolError(f"{store['name']} returned something that isn't an offers page "
                        f"(HTTP {resp.status_code}, {resp.headers.get('content-type')}). Skip this store.")
    parsed = parse_offer_page(resp.text)
    extra = len(parsed["products"]) - MAX_PRODUCTS_PER_PAGE
    parsed["products"] = parsed["products"][:MAX_PRODUCTS_PER_PAGE]
    for p in parsed["products"]:
        if len(p["card_text"]) > MAX_CARD_TEXT:
            p["card_text"] = p["card_text"][:MAX_CARD_TEXT] + " …[truncated]"
        if p["current_price"] is None:
            p["warning"] = "price not readable on the page; do not include this product"
        state.seen_products[(store_id, p["sku"])] = p
    state.pages_read.setdefault(store_id, {})[page] = parsed["next_page"] is not None
    result = {"store_id": store_id, "store_name": store["name"], "page": page,
              "has_next_page": parsed["next_page"] is not None, "banners": parsed["banners"],
              "products": parsed["products"]}
    if not parsed["products"]:
        result["note"] = "This page lists no products. Treat the store as having no current offers."
    elif extra > 0:
        result["note"] = f"{extra} more products on this page were left out to keep the context small."
    return result


def create_booklet(state: RunState, title: str, items: list[dict]) -> dict:
    """Build the booklet from the products the agent selected. Prices come from the
    fetched pages, never from the model, so the booklet cannot show invented prices."""
    from .booklet import render_booklet  # local import: Playwright is only needed here

    if not items:
        raise ToolError("items is empty. Only create a booklet when there is at least one offer.")
    # Seen in the week 2 evals (two_locations): page 1 said has_next_page, page 2 was never fetched and its
    # offers were missing from the booklet.
    unread = [f"{sid} page {page + 1}" for sid, pages in state.pages_read.items()
              for page, has_next in pages.items() if has_next and page + 1 not in pages]
    if unread:
        raise ToolError(f"Not every page has been read: {', '.join(unread)} (has_next_page was true). "
                        "Fetch those pages, then call create_booklet again with every offer.")
    unknown = [f"{i.get('store_id')}/{i.get('sku')}" for i in items
               if (i.get("store_id"), i.get("sku")) not in state.seen_products]
    if unknown:
        raise ToolError(f"These items were not seen on any fetched page: {', '.join(unknown)}. "
                        "Only include products returned by fetch_store_page.")
    unpriced = [f"{i['store_id']}/{i['sku']}" for i in items
                if state.seen_products[(i["store_id"], i["sku"])]["current_price"] is None]
    if unpriced:
        raise ToolError(f"These items have no readable price, so they can't go in the booklet: "
                        f"{', '.join(unpriced)}. Remove them and call create_booklet again.")
    stores = {s["id"]: s["name"] for s in state.directory["stores"]}
    offers, seen = [], set()
    for i in items:
        key = (i["store_id"], i["sku"])
        if key in seen:
            continue
        seen.add(key)
        p = state.seen_products[key]
        discount = None
        if p["previous_price"] and p["current_price"] and p["current_price"] < p["previous_price"]:
            discount = round((1 - p["current_price"] / p["previous_price"]) * 100)
        offers.append({**p, "store_id": i["store_id"], "store_name": stores[i["store_id"]],
                       "discount_pct": discount, "offer_label": (i.get("offer_label") or "").strip() or None})
    approved = state.confirm(title, offers) if state.confirm else False
    state.tracer.log("confirmation", action="create_booklet", approved=approved, offers=len(offers),
                     asked=state.confirm is not None)
    if not approved:
        raise ToolError("The shopper did not approve writing the booklet, so nothing was written. Do not call "
                        "create_booklet again. Finish with a summary of the offers you found.")
    paths = render_booklet(title, offers, state.output_dir)
    state.booklet = {"title": title, "offers": offers, **paths}
    return {"created": True, "offer_count": len(offers), **paths}


def stub_page_result(result: dict) -> dict | None:
    """Context trimming: once the booklet exists, a page's products are never needed again (the final summary
    only names stores and counts). Returns the short stand-in, or None if there's nothing to trim."""
    if not isinstance(result, dict) or "products" not in result:
        return None
    return {"store_id": result.get("store_id"), "store_name": result.get("store_name"), "page": result.get("page"),
            "products": len(result["products"]),
            "trimmed": "page content removed from context after the booklet was created"}


TOOLS = {"find_stores": find_stores, "fetch_store_page": fetch_store_page, "create_booklet": create_booklet}
ARG_MODELS = {"find_stores": FindStoresArgs, "fetch_store_page": FetchStorePageArgs,
              "create_booklet": CreateBookletArgs}

# Hand-written JSON schemas for the raw loop (the framework generates these itself).
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "find_stores",
        "description": "Find stores in or near a location. Returns store ids, names, categories and whether "
                       "each store has an online offers page. If nothing matches, returns the known locations.",
        "parameters": {"type": "object", "properties": {
            "location": {"type": "string", "description": "Area or landmark, e.g. 'Kakkanad'"}},
            "required": ["location"]}}},
    {"type": "function", "function": {
        "name": "fetch_store_page",
        "description": "Fetch one page of a store's offers website and return its products (name, current "
                       "price, previous/struck price, full card text), page banners and has_next_page.",
        "parameters": {"type": "object", "properties": {
            "store_id": {"type": "string"},
            "page": {"type": "integer", "minimum": 1, "default": 1}},
            "required": ["store_id"]}}},
    {"type": "function", "function": {
        "name": "create_booklet",
        "description": "Create the offers booklet (HTML + PDF) from the products you judged to be real, current "
                       "offers. Call once, with every offer. Prices are filled in from the fetched pages.",
        "parameters": {"type": "object", "properties": {
            "title": {"type": "string", "description": "Booklet title, e.g. 'Offers near Kakkanad'"},
            "items": {"type": "array", "items": {"type": "object", "properties": {
                "store_id": {"type": "string"},
                "sku": {"type": "string"},
                "offer_label": {"type": "string",
                                "description": "Short label for deals without a price drop, e.g. 'Buy 1 Get 1 Free'"}},
                "required": ["store_id", "sku"]}}},
            "required": ["title", "items"]}}},
]
