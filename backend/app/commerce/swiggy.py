"""Live Swiggy Instamart commerce over the official MCP server (https://mcp.swiggy.com/im).

OAuth 2.1 + PKCE with dynamic client registration is handled by the MCP Python SDK.
The browser login is driven from the dashboard: /api/swiggy/login returns the Swiggy
authorize URL and /oauth/callback hands the code back to the waiting SDK flow.
"""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthClientMetadata, OAuthToken

from .. import config, db
from ..core.catalog import CallbackCatalog
from ..core.planner import plan_for_order
from .base import AddressNeeded, CartNotEmpty, CommerceError, NotAuthenticated, money

REQUIRED_TOOLS = {"get_addresses", "search_products", "update_cart", "get_cart", "get_payment_options", "checkout", "get_orders"}


class FileTokenStorage(TokenStorage):
    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text()) if self.path.exists() else {}
        except json.JSONDecodeError:
            return {}

    def _save(self, data: dict) -> None:
        self.path.write_text(json.dumps(data, indent=2))
        self.path.chmod(0o600)

    def has_tokens(self) -> bool:
        return bool(self._load().get("tokens"))

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()

    async def get_tokens(self):
        t = self._load().get("tokens")
        return OAuthToken.model_validate(t) if t else None

    async def set_tokens(self, tokens):
        d = self._load()
        d["tokens"] = tokens.model_dump(mode="json")
        self._save(d)

    async def get_client_info(self):
        c = self._load().get("client")
        return OAuthClientInformationFull.model_validate(c) if c else None

    async def set_client_info(self, client_info):
        d = self._load()
        d["client"] = client_info.model_dump(mode="json")
        self._save(d)


# Safe to repeat: reads, and update_cart / clear_cart which replace state rather than add to it.
IDEMPOTENT_TOOLS = {"get_addresses", "search_products", "get_cart", "get_payment_options", "get_orders",
                    "track_order", "get_delivery_status", "update_cart", "clear_cart"}


def _log(level: str, source: str, message: str) -> None:
    db.add_log(level, source, message)


def _root_exc(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _first(d: dict, *keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return default


def _find_values(obj, key_names: set[str]) -> list:
    """Recursively collect values for any key in key_names (case-insensitive)."""
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in key_names and isinstance(v, (str, int)):
                found.append(str(v))
            found.extend(_find_values(v, key_names))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_find_values(item, key_names))
    return found


def _find_dict_with(obj, key: str, value: str):
    if isinstance(obj, dict):
        if str(obj.get(key)) == value:
            return obj
        for v in obj.values():
            hit = _find_dict_with(v, key, value)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for item in obj:
            hit = _find_dict_with(item, key, value)
            if hit is not None:
                return hit
    return None


ORDER_ID_KEYS = {"orderid", "order_id", "ordergroupid", "order_group_id"}


class SwiggyCommerce:
    name = "live"

    def __init__(self) -> None:
        self.storage = FileTokenStorage(config.DATA_DIR / "swiggy_oauth.json")
        self._lock = asyncio.Lock()
        self.tools: list[dict] = []
        self.server_info: str | None = None
        self.last_error: str | None = None
        self.connected = False
        # login state
        self._login_mode = False
        self._login_task: asyncio.Task | None = None
        self._auth_url: asyncio.Future | None = None
        self._code: asyncio.Future | None = None

    # ---------------- OAuth ----------------

    async def _redirect_handler(self, auth_url: str) -> None:
        if not self._login_mode:
            raise NotAuthenticated("Swiggy login required - click 'Connect Swiggy' on the dashboard")
        if self._auth_url and not self._auth_url.done():
            self._auth_url.set_result(auth_url)

    async def _callback_handler(self) -> AuthorizationCodeResult:
        if not self._login_mode or self._code is None:
            raise NotAuthenticated("Swiggy login required")
        code, state = await asyncio.wait_for(self._code, timeout=300)
        return AuthorizationCodeResult(code=code, state=state)

    def _provider(self) -> OAuthClientProvider:
        return OAuthClientProvider(
            server_url=config.SWIGGY_MCP_URL,
            client_metadata=OAuthClientMetadata(
                client_name="Smart Fridge AI Agent (local POC)",
                redirect_uris=[config.OAUTH_REDIRECT_URI],
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"],
                token_endpoint_auth_method="none",
                scope="mcp:tools",
            ),
            storage=self.storage,
            redirect_handler=self._redirect_handler,
            callback_handler=self._callback_handler,
        )

    async def start_login(self) -> dict:
        if self._login_task and not self._login_task.done() and self._auth_url and self._auth_url.done():
            return {"auth_url": self._auth_url.result()}
        loop = asyncio.get_running_loop()
        self._auth_url = loop.create_future()
        self._code = loop.create_future()
        self._login_task = asyncio.create_task(self._run_login())
        done, _ = await asyncio.wait({self._auth_url, self._login_task}, timeout=30, return_when=asyncio.FIRST_COMPLETED)
        if self._auth_url in done:
            return {"auth_url": self._auth_url.result()}
        if self._login_task in done:
            exc = self._login_task.exception()
            if exc:
                raise CommerceError(f"Swiggy login failed: {_root_exc(exc)}")
            return {"authenticated": True}
        raise CommerceError("Timed out starting Swiggy login")

    async def _run_login(self) -> None:
        self._login_mode = True
        try:
            async with self._lock:
                async with self._session():
                    pass
        except BaseException as e:  # noqa: BLE001 - surface any failure in status
            self.last_error = f"Login failed: {_root_exc(e)}"
            raise
        finally:
            self._login_mode = False

    def handle_callback(self, code: str | None, state: str | None, error: str | None) -> bool:
        if not self._code or self._code.done():
            return False
        if error or not code:
            self._code.set_exception(NotAuthenticated(f"Swiggy login error: {error or 'no code returned'}"))
            return False
        self._code.set_result((code, state))
        return True

    def logout(self) -> None:
        self.storage.clear()
        self.tools, self.connected, self.server_info = [], False, None

    # ---------------- session plumbing ----------------

    @asynccontextmanager
    async def _session(self):
        async with create_mcp_http_client(auth=self._provider()) as http:
            async with streamable_http_client(config.SWIGGY_MCP_URL, http_client=http) as (read, write):
                async with ClientSession(read, write) as session:
                    init = await session.initialize()
                    self.server_info = f"{init.server_info.name} {init.server_info.version}"
                    tools = (await session.list_tools()).tools  # dynamic tool discovery
                    self.tools = [
                        {"name": t.name, "description": (t.description or "").strip().split("\n")[0][:160]} for t in tools
                    ]
                    missing = REQUIRED_TOOLS - {t["name"] for t in self.tools}
                    if missing:
                        raise CommerceError(f"Swiggy MCP is missing required tools: {sorted(missing)}")
                    self.connected, self.last_error = True, None
                    yield session

    async def _run(self, op):
        """Run op(session) in one MCP session. Raises CommerceError/NotAuthenticated or the root error."""
        if not self.storage.has_tokens():
            raise NotAuthenticated("Swiggy is not connected - click 'Connect Swiggy' on the dashboard")
        async with self._lock:
            try:
                async with self._session() as s:
                    return await op(s)
            except asyncio.CancelledError:
                raise
            except BaseException as e:  # noqa: BLE001
                root = _root_exc(e)
                self.last_error = str(root)[:300]
                if not isinstance(root, CommerceError):
                    self.connected = False
                raise root from None

    async def _call(self, s: ClientSession, name: str, args: dict) -> tuple[bool, dict, str]:
        """One MCP tool call with a timeout. Idempotent tools are retried with exponential backoff;
        checkout is NEVER retried (an unclear checkout is reconciled with get_orders instead)."""
        if name not in {t["name"] for t in self.tools}:
            raise CommerceError(f"Swiggy MCP tool '{name}' is not available")
        attempts = 1 + config.TOOL_RETRIES if name in IDEMPOTENT_TOOLS else 1
        timeout = config.MCP_CHECKOUT_TIMEOUT_SECONDS if name == "checkout" else config.MCP_TIMEOUT_SECONDS
        for attempt in range(1, attempts + 1):
            try:
                res = await asyncio.wait_for(s.call_tool(name, args), timeout=timeout)
                break
            except asyncio.TimeoutError:
                if attempt == attempts:
                    raise CommerceError(f"Swiggy {name} timed out after {timeout:g}s ({attempts} attempt(s))") from None
            except Exception as e:  # noqa: BLE001 - transport errors on idempotent reads are retried
                if attempt == attempts:
                    raise
                _log("warn", "mcp", f"{name} failed ({type(e).__name__}); retry {attempt}/{attempts - 1}")
            await asyncio.sleep(0.5 * 2 ** (attempt - 1))
        text = "\n".join(c.text for c in res.content if getattr(c, "text", None))
        data = res.structured_content
        if data is None:
            try:
                data = json.loads(text)
            except (json.JSONDecodeError, TypeError):
                data = {}
        return bool(res.is_error), data or {}, text

    # ---------------- status ----------------

    async def status(self) -> dict:
        return {
            "mode": "live",
            "authenticated": self.storage.has_tokens(),
            "connected": self.connected,
            "server": self.server_info,
            "endpoint": config.SWIGGY_MCP_URL,
            "tools": self.tools,
            "login_in_progress": bool(self._login_task and not self._login_task.done()),
            "last_error": self.last_error,
        }

    async def test_connection(self) -> dict:
        await self._run(lambda s: asyncio.sleep(0))
        return await self.status()

    # ---------------- addresses ----------------

    @staticmethod
    def _norm_address(a: dict) -> dict:
        tag = _first(a, "addressTag", "addressCategory", default="Address")
        return {"id": a.get("id"), "label": str(tag), "line": a.get("addressLine", "")}

    async def _all_addresses(self, s) -> tuple[list[dict], dict]:
        """All saved addresses (get_addresses is paginated, 10 per page) + Swiggy's resolution hint."""
        addresses, resolution, page = [], {}, 1
        while page <= 10:
            err, data, text = await self._call(s, "get_addresses", {"page": page})
            if err:
                raise CommerceError(f"get_addresses failed: {text[:300]}")
            if page == 1:
                resolution = data.get("resolution") or {}
            addresses.extend(data.get("addresses") or [])
            if not (data.get("pagination") or {}).get("hasMore"):
                break
            page += 1
        return addresses, resolution

    async def list_addresses(self) -> dict:
        async def op(s):
            addresses, resolution = await self._all_addresses(s)
            return {
                "addresses": [self._norm_address(a) for a in addresses],
                "default_id": resolution.get("defaultAddressId"),
                "needs_choice": bool(resolution.get("needsUserClarification")),
            }

        return await self._run(op)

    # ---------------- cart ----------------

    @staticmethod
    def _norm_cart(raw: dict) -> dict:
        items = []
        for it in raw.get("items") or []:
            price = _first(it, "finalPrice", "totalPrice", "offerPrice", "price", "mrp")
            if isinstance(price, dict):
                price = _first(price, "offerPrice", "finalPrice", "value", "mrp")
            name = _first(it, "displayName", "name", "itemName", "title", "productName", default="Item")
            qty_desc = _first(it, "quantityDescription", "weight", "packSize")
            items.append({
                "name": f"{name} ({qty_desc})" if qty_desc else str(name),
                "quantity": _first(it, "quantity", "qty", "count", default=1),
                "price": money(price),
            })
        bill = raw.get("billBreakdown") or {}
        lines = [
            {"label": str(_first(li, "label", "title", "name", default="")), "value": str(_first(li, "value", "amount", default=""))}
            for li in bill.get("lineItems") or []
            if isinstance(li, dict)
        ]
        to_pay = (bill.get("toPay") or {}).get("value") or raw.get("cartTotalAmount")
        return {"items": items, "bill_lines": lines, "total": money(to_pay), "total_display": str(to_pay or "-")}

    @staticmethod
    def _norm_payment_methods(raw: dict) -> list[dict]:
        methods = []
        for m in raw.get("allMethods") or []:
            if not isinstance(m, dict):
                continue
            label = str(_first(m, "displayName", "name", "label", "title", "id", default="Method"))
            mid = str(_first(m, "id", "methodId", "code", default=label))
            group_raw = str(_first(m, "group", "type", "category", "paymentGroup", default=label))
            gl = (group_raw + " " + label + " " + mid).lower()
            if "cash" in gl or "cod" in gl:
                group, supported, note = "Cash", True, ""
            elif "swiggy" in gl and ("money" in gl or "pay" in gl):
                group, supported, note = "SwiggyPay", True, ""
            else:
                group, supported, note = "UPI", False, "UPI needs the in-app payment step; not supported in this POC"
            methods.append({"id": mid, "label": label, "group": group, "supported": supported, "note": note})
        if not any(m["group"] == "Cash" for m in methods):
            methods.insert(0, {
                "id": "cash", "label": "Cash on Delivery", "group": "Cash", "supported": True,
                "note": "Swiggy confirms COD availability at checkout",
            })
        return methods

    async def prepare_cart(self, lines: list[dict], settings: dict) -> dict:
        async def op(s):
            addresses, resolution = await self._all_addresses(s)
            address_id = settings.get("swiggy_address_id")
            if address_id and not any(a.get("id") == address_id for a in addresses):
                raise AddressNeeded("The saved delivery address no longer exists on Swiggy - choose another one")
            if not address_id:
                # Never guess: Swiggy's "default" is a ranked suggestion and it flags when the user must choose.
                if resolution.get("needsUserClarification") or not resolution.get("defaultAddressId"):
                    raise AddressNeeded(
                        "Choose a delivery address first (Swiggy MCP → Choose address). "
                        "Swiggy could not tell which of your saved addresses to use."
                    )
                address_id = resolution["defaultAddressId"]
            addr = next((a for a in addresses if a.get("id") == address_id), None)
            address = self._norm_address(addr) if addr else {"id": address_id, "label": "Selected address", "line": ""}

            _, cart_raw, _ = await self._call(s, "get_cart", {})
            existing = self._norm_cart(cart_raw)["items"]

            async def search_fn(query: str) -> dict:
                err, data, text = await self._call(s, "search_products", {"query": query, "addressId": address_id})
                if err:
                    raise CommerceError(f"search failed: {text[:150]}")
                return data

            # The restock agent (tools: search_products / add_to_cart / mark_unavailable) picks every product.
            out, cart_items, agent_info = await plan_for_order(lines, CallbackCatalog(search_fn), settings, log=_log)

            if not cart_items:
                raise CommerceError("None of the needed items are available: " + "; ".join(l["note"] for l in out))

            # Protect the user's own cart: update_cart replaces the full item list.
            ours = [l["product"]["name"].lower() for l in out if l["status"] == "ok"]
            foreign = [i for i in existing if not any(i["name"].lower().startswith(n[:20]) for n in ours)]
            if foreign:
                raise CartNotEmpty(
                    "Your Instamart cart already has other items ("
                    + ", ".join(i["name"] for i in foreign[:3])
                    + "). Clear the cart to let the agent build the replenishment order."
                )

            err, _, text = await self._call(s, "update_cart", {"selectedAddressId": address_id, "items": cart_items})
            if err:
                if "serviceable" in text.lower():
                    raise AddressNeeded(f"Swiggy can't deliver to '{address['label']}' right now - choose a different address. ({text[:200]})")
                raise CommerceError(f"update_cart failed: {text[:300]}")
            _, cart_raw, _ = await self._call(s, "get_cart", {})
            _, pay_raw, _ = await self._call(s, "get_payment_options", {})
            return {
                "address": address,
                "lines": out,
                "cart": self._norm_cart(cart_raw),
                "payment_methods": self._norm_payment_methods(pay_raw),
                "agent": agent_info,
            }

        return await self._run(op)

    async def get_cart(self) -> dict:
        async def op(s):
            _, raw, _ = await self._call(s, "get_cart", {})
            return self._norm_cart(raw)

        return await self._run(op)

    async def clear_cart(self) -> None:
        async def op(s):
            err, _, text = await self._call(s, "clear_cart", {})
            if err:
                raise CommerceError(f"clear_cart failed: {text[:300]}")

        await self._run(op)

    # ---------------- orders ----------------

    async def active_order_ids(self) -> list[str]:
        async def op(s):
            err, data, text = await self._call(s, "get_orders", {"activeOnly": True, "count": 10})
            if err:
                raise CommerceError(f"get_orders failed: {text[:300]}")
            return sorted(set(_find_values(data, ORDER_ID_KEYS)))

        return await self._run(op)

    async def checkout(self, address_id: str, payment_group: str, confirm_duplicate: bool, settings: dict) -> dict:
        sent = {"value": False}

        async def op(s):
            args = {"addressId": address_id, "paymentMethod": payment_group}
            if confirm_duplicate:
                args["confirmDuplicate"] = True
            if "checkout" not in {t["name"] for t in self.tools}:
                raise CommerceError("Swiggy MCP tool 'checkout' is not available")
            sent["value"] = True
            return await self._call(s, "checkout", args)

        try:
            is_error, data, text = await self._run(op)
        except Exception as e:  # noqa: BLE001
            if sent["value"]:
                # The request may have reached Swiggy - outcome unknown. Never retry automatically.
                return {"outcome": "ambiguous", "order_id": None, "message": f"Checkout outcome unknown: {e}"}
            raise CommerceError(f"Checkout not sent: {e}") from e

        if is_error:
            if "confirmduplicate" in text.lower():
                return {"outcome": "duplicate", "order_id": None, "message": text[:600]}
            return {"outcome": "ambiguous", "order_id": None, "message": text[:600]}
        status = " ".join(_find_values(data, {"status"})).upper()
        ids = _find_values(data, ORDER_ID_KEYS)
        if "PENDING_PAYMENT" in status:
            return {"outcome": "ambiguous", "order_id": ids[0] if ids else None,
                    "message": "Swiggy is waiting for an online payment; complete or cancel it in the Swiggy app"}
        if ids:
            return {"outcome": "success", "order_id": ids[0], "message": text[:400]}
        return {"outcome": "ambiguous", "order_id": None, "message": f"Checkout returned no order id: {text[:400]}"}

    async def track(self, order: dict) -> dict:
        oid = order["data"].get("swiggy_order_id")
        address_id = (order["data"].get("address") or {}).get("id")

        async def op(s):
            _, orders, _ = await self._call(s, "get_orders", {"count": 10})
            entry = None
            for key in ("orderId", "order_id", "orderGroupId"):
                entry = _find_dict_with(orders, key, oid)
                if entry:
                    break
            lat = (_find_values(entry, {"lat", "latitude"}) or [None])[0] if entry else None
            lng = (_find_values(entry, {"lng", "longitude", "lon"}) or [None])[0] if entry else None
            text, data = "", {}
            if lat and lng and "track_order" in {t["name"] for t in self.tools}:
                _, data, text = await self._call(s, "track_order", {"orderId": oid, "lat": float(lat), "lng": float(lng)})
            elif address_id and "get_delivery_status" in {t["name"] for t in self.tools}:
                _, data, text = await self._call(s, "get_delivery_status", {"orderId": oid, "addressId": address_id})
            statuses = _find_values(data, {"status", "orderstatus", "currentstatus", "statustext"}) or (
                _find_values(entry, {"status", "orderstatus"}) if entry else []
            )
            status = statuses[0] if statuses else "Status unavailable"
            delivered = "DELIVERED" in status.upper() and "UNDELIVERED" not in status.upper()
            return {"status_text": status, "delivered": delivered, "details": text[:600]}

        return await self._run(op)
