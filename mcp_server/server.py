"""Commerce MCP server.

Exposes the store as MCP tools. Tools that have a visual result are bound to an
MCP Apps UI resource (ui://...), so any MCP Apps host (our chat page, or another
MCP Apps client) renders them as interactive cards inside the chat.

Run standalone:  uv run python -m mcp_server.server   (serves http://127.0.0.1:8001/mcp)
In the app it is mounted inside FastAPI at /mcp.
"""

from pathlib import Path
from typing import Annotated, Any, Literal

from mcp.server.apps import Apps, ResourceCsp
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from mcp_server import store

UI_DIR = Path(__file__).resolve().parent / "ui"
IMAGE_CSP = ResourceCsp(resource_domains=["https://m.media-amazon.com"])

PRODUCT_GRID = "ui://commerce/product-grid.html"
COMPARE = "ui://commerce/compare.html"
CART = "ui://commerce/cart.html"
ORDERS = "ui://commerce/orders.html"


def call(fn, *args):
    """Run a store function; turn its ValueError into a ToolError so the message reaches the agent."""
    try:
        return fn(*args)
    except ValueError as e:
        raise ToolError(str(e)) from e


def load_view(name: str) -> str:
    """Inline the shared style and bridge into a view so each resource is one self-contained HTML file."""
    html = (UI_DIR / name).read_text()
    return html.replace("/*STYLE*/", (UI_DIR / "_style.css").read_text()).replace(
        "/*BRIDGE*/", (UI_DIR / "_bridge.js").read_text()
    )


apps = Apps()
for uri, file, title in [
    (PRODUCT_GRID, "product_grid.html", "Product grid"),
    (COMPARE, "compare.html", "Product comparison"),
    (CART, "cart.html", "Shopping cart"),
    (ORDERS, "orders.html", "Order tracker"),
]:
    apps.add_html_resource(uri, load_view(file), title=title, csp=IMAGE_CSP, prefers_border=False)


# ---------- tools with UI cards ----------

@apps.tool(resource_uri=PRODUCT_GRID, visibility=["model"], description=(
    "Search the store catalog. Turn the shopper's intent into keywords (e.g. 'gaming headset', "
    "'bluetooth speaker') plus optional filters. Returns in-stock products only; shown to the shopper as product cards."
))
def search_products(query: Annotated[str, Field(min_length=1, max_length=80)], category: str | None = None,
                    min_price: Annotated[float | None, Field(ge=0)] = None,
                    max_price: Annotated[float | None, Field(gt=0)] = None,
                    limit: Annotated[int, Field(ge=1, le=8)] = 6) -> dict[str, Any]:
    products = store.search(query, category, min_price, max_price, limit)
    if not products:
        # An empty result is not an error, but say so plainly so the agent does not fill the gap.
        return {"products": [], "note": "No products matched. Try a broader keyword or drop a filter."}
    return {"products": products}


@apps.tool(resource_uri=COMPARE, visibility=["model"], description="Compare 2-4 products side by side by their ids. Shown as a comparison table.")
def compare_products(product_ids: Annotated[list[str], Field(min_length=2, max_length=4)]) -> dict[str, Any]:
    products = [p for pid in product_ids[:4] if (p := store.product(pid.strip()))]
    if not products:
        raise ToolError("None of those product ids exist")
    return {"products": products}


@apps.tool(resource_uri=CART, visibility=["model", "app"], description="Add a product to the shopper's cart. Shown as the cart card.")
def add_to_cart(product_id: Annotated[str, Field(min_length=10, max_length=10)],
                quantity: Annotated[int, Field(ge=1, le=10)] = 1) -> dict[str, Any]:
    return call(store.add_to_cart, product_id.strip(), quantity)


@apps.tool(resource_uri=CART, visibility=["model", "app"], description="Remove a product from the cart. Shown as the cart card.")
def remove_from_cart(product_id: Annotated[str, Field(min_length=10, max_length=10)]) -> dict[str, Any]:
    return call(store.remove_from_cart, product_id.strip())


@apps.tool(resource_uri=CART, visibility=["model", "app"], description="Show the shopper's cart with totals.")
def view_cart() -> dict[str, Any]:
    return store.cart()


# Model only: a card cannot place an order by itself; it goes through the agent (and, in Week 2, its confirmation step).
@apps.tool(resource_uri=ORDERS, visibility=["model"], description=(
    "Place an order for everything in the cart, paid by cash on delivery. "
    "Only call this when the shopper has clearly asked to place the order. Shown as an order tracker."
))
def checkout() -> dict[str, Any]:
    return {"order": call(store.checkout)}


@apps.tool(resource_uri=ORDERS, visibility=["model", "app"], description="List the shopper's orders with their status.")
def list_orders() -> dict[str, Any]:
    return {"orders": store.orders()}


@apps.tool(resource_uri=ORDERS, visibility=["model", "app"], description="Track one order by id (e.g. ORD-1001). Shown as an order tracker.")
def get_order_status(order_id: Annotated[str, Field(pattern=r"^(?i:ORD-\d{4})$")]) -> dict[str, Any]:
    order = store.order(order_id)
    if not order:
        raise ToolError(f"No order with id {order_id}. Use list_orders to see the shopper's orders.")
    return {"order": order}


# ---------- text-only tools ----------

mcp = MCPServer(
    "commerce-agent-kit",
    instructions="Store tools for a shopping assistant: catalog search, cart, orders, returns and policies.",
    extensions=[apps],
)


@mcp.tool(description="List the store's product categories.")
def list_categories() -> list[str]:
    return store.categories()


@mcp.tool(description="Full details of one product (features, stock, rating) by id.")
def get_product_details(product_id: Annotated[str, Field(min_length=10, max_length=10)]) -> dict[str, Any]:
    product = store.product(product_id.strip())
    if not product:
        raise ToolError(f"No product with id {product_id}")
    return product


@mcp.tool(description="Check whether the items in an order can be returned, using the return policy and delivery date.")
def check_return_eligibility(order_id: Annotated[str, Field(pattern=r"^(?i:ORD-\d{4})$")]) -> dict[str, Any]:
    return call(store.return_eligibility, order_id)


@mcp.tool(description="Read a store policy. topic is one of: returns, shipping, payment.")
def get_store_policy(topic: Literal["returns", "shipping", "payment"]) -> str:
    return store.POLICY[topic]


if __name__ == "__main__":
    import asyncio

    asyncio.run(mcp.run_streamable_http_async(port=8001))
