"""The agent's tools. Shared by the hand-written loop and the Pydantic AI agent.

Tools are plain functions over a RunState so both agents call exactly the same
code, and every call goes through RunState.call(), which writes it to the trace.
"""

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from bs4 import BeautifulSoup

from .config import MOCK_DATA
from .tracing import Tracer

PRICE_RE = re.compile(r"₹\s*([\d,]+(?:\.\d+)?)")
WAS_SELECTORS = "s, del, .was, .mrp"
NOW_SELECTORS = ".price, .now, .deal-price"
NAME_SELECTORS = "h1, h2, h3, .name, .title"


class ToolError(Exception):
    """An error the model should see and can act on (not a crash)."""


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
    booklet: dict | None = None
    output_dir: Path | None = None

    def call(self, name: str, **args):
        """Run a tool by name, trace it, and turn ToolErrors into a result the model can read."""
        fn = TOOLS[name]
        start = time.perf_counter()
        try:
            result = fn(self, **args)
            self.tracer.tool_call(name, args, result, (time.perf_counter() - start) * 1000)
            return result
        except ToolError as exc:
            result = {"error": str(exc)}
            self.tracer.tool_call(name, args, result, (time.perf_counter() - start) * 1000, error=str(exc))
            return result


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
    first = MOCK_DATA / store["offers_url"]
    path = first.with_name(re.sub(r"-\d+\.html$", f"-{page}.html", first.name))
    if not path.exists():
        if page == 1:
            raise ToolError(f"{store['name']} website is unreachable (HTTP 503). Skip this store.")
        raise ToolError(f"{store['name']} has no page {page}.")
    parsed = parse_offer_page(path.read_text())
    for p in parsed["products"]:
        state.seen_products[(store_id, p["sku"])] = p
    return {"store_id": store_id, "store_name": store["name"], "page": page,
            "has_next_page": parsed["next_page"] is not None, "banners": parsed["banners"],
            "products": parsed["products"]}


def create_booklet(state: RunState, title: str, items: list[dict]) -> dict:
    """Build the booklet from the products the agent selected. Prices come from the
    fetched pages, never from the model, so the booklet cannot show invented prices."""
    from .booklet import render_booklet  # local import: Playwright is only needed here

    if not items:
        raise ToolError("items is empty. Only create a booklet when there is at least one offer.")
    unknown = [f"{i.get('store_id')}/{i.get('sku')}" for i in items
               if (i.get("store_id"), i.get("sku")) not in state.seen_products]
    if unknown:
        raise ToolError(f"These items were not seen on any fetched page: {', '.join(unknown)}. "
                        "Only include products returned by fetch_store_page.")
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
    paths = render_booklet(title, offers, state.output_dir)
    state.booklet = {"title": title, "offers": offers, **paths}
    return {"created": True, "offer_count": len(offers), **paths}


TOOLS = {"find_stores": find_stores, "fetch_store_page": fetch_store_page, "create_booklet": create_booklet}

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
