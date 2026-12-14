"""The fridge agent: inventory monitoring engine + replenishment order lifecycle.

Order states
  preparing -> awaiting_confirmation -> placing -> placed -> delivered
            -> blocked_max_value (cart total above the configured cap; user can only cancel)
            -> prepare_failed    (retry / cancel)
  placing   -> unknown            (ambiguous checkout: reconcile with get_orders + get_cart, never auto-retry)
            -> duplicate_suspected (Swiggy flagged a probable duplicate; user may explicitly place anyway)
  any pre-checkout state -> cancelled ; unknown -> failed after reconciliation
"""

import asyncio
from datetime import datetime, timedelta, timezone

from . import db, vision
from .core.inventory import HIDDEN_NOTE, hidden_shortage
from .commerce import AddressNeeded, CartNotEmpty, CommerceError, NotAuthenticated, cart_signature, get_commerce

_vision_busy = False
_tasks: set[asyncio.Task] = set()


def log(level: str, source: str, message: str) -> None:
    db.add_log(level, source, message)


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


# ====================================================================== monitoring

def is_monitoring() -> bool:
    return bool(db.get_state("monitoring", False))


def set_monitoring(running: bool) -> None:
    db.set_state("monitoring", running)
    if not running:
        db.set_state("low_streaks", {})
    log("info", "monitor", "Monitoring started" if running else "Monitoring stopped (low-stock streak reset)")


async def analyze_images(images: list[tuple[bytes, str]]) -> dict:
    """Run the configured vision provider on one scan. Raises RuntimeError with a user-facing reason."""
    global _vision_busy
    s = db.get_settings()
    if _vision_busy:
        raise RuntimeError("busy with the previous scan")
    if s["vision_provider"] == "mock" and s["mode"] == "live":
        log("warn", "vision", "Scan rejected: mock vision can't be used in live mode (fake counts must never build a real order)")
        raise RuntimeError("Mock vision is not allowed in live mode - set Vision provider to LLM")
    _vision_busy = True
    try:
        if s["vision_provider"] == "mock":
            return vision.analyze_mock(s["watchlist"])
        log("info", "vision", f"Analysing {len(images)} photo(s) with {vision.config.VISION_MODEL}")
        result = await vision.analyze_llm(images, s["watchlist"])
        if ", after " in result.get("provider", ""):
            log("warn", "vision", f"Used fallback vision model: {result['provider']}")
        return result
    except RuntimeError as e:
        log("error", "vision", f"Scan failed: {str(e)[:250]}")
        raise
    except Exception as e:  # noqa: BLE001
        log("error", "vision", f"Vision model call failed: {type(e).__name__}: {str(e)[:200]}")
        raise RuntimeError(f"vision model error: {str(e)[:200]}") from e
    finally:
        _vision_busy = False


async def handle_scan(images: list[tuple[bytes, str]], source: str) -> dict:
    """Analyse one scan (1..N photos of the fridge taken together)."""
    if not is_monitoring():
        return {"processed": False, "reason": "monitoring_off"}
    try:
        result = await analyze_images(images)
    except RuntimeError as e:
        reason = "busy" if "busy" in str(e) else "vision_error"
        return {"processed": False, "reason": reason, "error": str(e)}
    return process_scan(result, source, len(images))


def process_scan(result: dict, source: str, image_count: int, auto_order: bool = True) -> dict:
    s = db.get_settings()
    watch = {w["id"]: w for w in s["watchlist"]}
    required = s["consecutive_required"]
    inventory = db.get_state("inventory", {})
    streaks = db.get_state("low_streaks", {})
    scan_ok = result["image_visibility"] != "poor"
    manual = source in ("manual_scan", "telegram") and s["manual_scan_confirms"]
    confirmed, summary = [], []

    for det in result["items"]:
        w = watch.get(det["id"])
        if not w:
            continue
        hidden = scan_ok and hidden_shortage(det, w)
        valid = scan_ok and det["quantity"] is not None and det["confidence"] >= s["min_confidence"] and not hidden
        det["valid"] = valid
        det["low"] = low = valid and det["quantity"] <= w["threshold"]
        if not valid:
            summary.append(f"{w['name']}: " + (f"{det['quantity']} seen, {HIDDEN_NOTE}" if hidden else "ignored"))
            continue
        inventory[w["id"]] = {"count": det["quantity"], "updated_at": db.now()}
        streak = streaks.get(w["id"], 0)
        streak = (required if manual else min(streak + 1, required)) if low else 0
        streaks[w["id"]] = streak
        det["streak"] = streak
        summary.append(f"{w['name']}: {det['quantity']}/{w['target']}" + (f" LOW {streak}/{required}" if low else ""))
        if low and streak >= required:
            confirmed.append({"item": w, "detected": det["quantity"], "need_units": w["target"] - det["quantity"]})

    db.set_state("inventory", inventory)
    db.set_state("low_streaks", streaks)
    db.add_scan(source, image_count, result)
    if not scan_ok:
        log("warn", "vision", f"Scan ignored: poor image visibility ({result.get('notes', '')[:120]})")
    else:
        log("info", "inventory", f"Scan ({image_count} photo{'s' if image_count != 1 else ''}, {source}): " + "; ".join(summary))

    if confirmed and auto_order:
        active = db.active_order()
        if active:
            log("info", "agent", f"Shortage confirmed, but order #{active['id']} is already {active['status']} - not creating another")
        else:
            _spawn(start_replenishment(confirmed))
    return {"processed": True, "result": result, "confirmed": [c["item"]["name"] for c in confirmed],
            "lines": confirmed, "summary": summary, "scan_ok": scan_ok}


# ====================================================================== replenishment

def _line_text(l: dict) -> str:
    if l.get("extra") or l.get("detected") is None:
        return f"{l['item']['name']} x{l['need_units']} (requested)"
    return f"{l['item']['name']} {l['detected']}->{l['item']['target']} (need {l['need_units']})"


async def start_replenishment(lines: list[dict], origin: dict | None = None, priority: str | None = None) -> int | None:
    s = db.get_settings()
    data = {"lines": lines}
    if origin:
        data["origin"] = origin
    if priority:
        data["priority"] = priority  # from the user's message ('cheapest', 'best rated', 'urgent'), this order only
    order_id = db.create_order_if_none_active(mode=s["mode"], status="preparing", data=data)
    if order_id is None:
        log("info", "agent", "Replenishment skipped: another order is already active (duplicate prevention)")
        return None
    streaks = db.get_state("low_streaks", {})
    for l in lines:
        if not l.get("extra"):
            streaks[l["item"]["id"]] = 0
    db.set_state("low_streaks", streaks)
    via = f" via {origin['channel']}" if origin else ""
    log("info", "agent", f"Replenishment #{order_id} [{s['mode']}{via}]: " + ", ".join(_line_text(l) for l in lines))
    await prepare_order(order_id)
    return order_id


async def prepare_order(order_id: int) -> dict:
    order = db.get_order(order_id)
    s = db.get_settings()
    commerce = get_commerce(order["mode"])
    db.update_order(order_id, status="preparing", error=None)
    try:
        log("info", "mcp", f"Order #{order_id}: get_addresses -> restock agent (search_products / add_to_cart) -> update_cart -> get_cart -> get_payment_options")
        priority = order["data"].get("priority") or s.get("product_priority", "balanced")
        log("info", "agent", f"Order #{order_id}: choosing products by {priority.replace('_', ' ')}")
        preview = await commerce.prepare_cart(order["data"]["lines"], {**s, "product_priority": priority})
    except (CartNotEmpty, NotAuthenticated, CommerceError) as e:
        log("error", "mcp", f"Order #{order_id} cart preparation failed: {e}")
        return db.update_order(order_id, status="prepare_failed", error=str(e),
                               error_kind="cart_not_empty" if isinstance(e, CartNotEmpty)
                               else "address_needed" if isinstance(e, AddressNeeded) else "error")
    except Exception as e:  # noqa: BLE001
        log("error", "mcp", f"Order #{order_id} cart preparation error: {type(e).__name__}: {e}")
        return db.update_order(order_id, status="prepare_failed", error=f"{type(e).__name__}: {e}", error_kind="error")

    total = preview["cart"]["total"]
    over = total is None or total > s["max_order_value"]
    status = "blocked_max_value" if over else "awaiting_confirmation"
    order = db.update_order(order_id, status=status, **preview, max_order_value=s["max_order_value"], error=None)
    for l in preview["lines"]:
        if l["status"] == "ok":
            log("info", "mcp", f"Order #{order_id}: {l['packs']} x {l['product']['name']} ({l['product']['size']})" + (f" - {l['note']}" if l["note"] else ""))
        else:
            log("warn", "mcp", f"Order #{order_id}: {l['item']['name']} skipped - {l['note']}")
    log("info", "mcp", f"Order #{order_id}: cart total {preview['cart']['total_display']}")
    ag = preview.get("agent") or {}
    if ag:
        t = ag["trace"]["totals"]
        log("info", "agent", f"Order #{order_id}: {ag['engine']} agent - {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
                             f"{t['input_tokens'] + t['output_tokens']} tokens, {t['wall_ms']} ms")
    if over:
        log("warn", "agent", f"Order #{order_id} blocked: total {preview['cart']['total_display']} exceeds max order value ₹{s['max_order_value']:g}")
        return order
    auto_on = s["auto_checkout_live"] if order["mode"] == "live" else s["auto_checkout_simulation"]
    if (order["data"].get("origin") or {}).get("channel") == "telegram":
        log("info", "agent", f"Order #{order_id}: cart sent to Telegram - waiting for your Confirm there")
        return order
    if auto_on:
        cod = next((m for m in preview["payment_methods"] if m["group"] == "Cash" and m["supported"]), None)
        if not cod:
            log("warn", "agent", f"Order #{order_id}: auto-order needs Pay on Delivery, which Swiggy didn't offer - waiting for you")
            return order
        delay = s["auto_checkout_delay_seconds"]
        place_at = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat(timespec="seconds")
        order = db.update_order(order_id, auto_place_at=place_at, auto_method_id=cod["id"])
        log("info", "agent", f"Order #{order_id}: auto-placing with {cod['label']} in {delay}s (cancel or hold on the dashboard to stop it)")
        _spawn(_auto_place(order_id, delay))
        return order
    log("info", "agent", f"Order #{order_id} awaiting your confirmation on the dashboard")
    return order


async def _auto_place(order_id: int, delay: int) -> None:
    await asyncio.sleep(delay)
    order = db.get_order(order_id)
    s = db.get_settings()
    enabled = s["auto_checkout_live"] if order["mode"] == "live" else s["auto_checkout_simulation"]
    if order["status"] != "awaiting_confirmation" or not order["data"].get("auto_place_at") or not enabled:
        return  # cancelled, held, already placed, or auto-order switched off meanwhile
    try:
        result = await confirm_order(order_id, order["data"]["auto_method_id"], auto=True)
    except Exception as e:  # noqa: BLE001
        db.update_order(order_id, auto_place_at=None, error=f"Auto-order stopped: {e}")
        log("error", "agent", f"Order #{order_id}: auto-order stopped - {e}. Waiting for you.")
        return
    if result.get("changed") or result.get("blocked"):
        db.update_order(order_id, auto_place_at=None)
        log("warn", "agent", f"Order #{order_id}: cart changed or exceeded the limit before auto-placing - waiting for you")


def hold_order(order_id: int) -> dict:
    order = db.get_order(order_id)
    if order["status"] != "awaiting_confirmation" or not order["data"].get("auto_place_at"):
        raise ValueError("Nothing to hold")
    log("info", "agent", f"Order #{order_id}: auto-order held - waiting for your manual confirmation")
    return db.update_order(order_id, auto_place_at=None)


async def confirm_order(order_id: int, payment_method_id: str, confirm_duplicate: bool = False, auto: bool = False) -> dict:
    order = db.get_order(order_id)
    if not order:
        raise ValueError("Order not found")
    expected = ("duplicate_suspected",) if confirm_duplicate else ("awaiting_confirmation",)
    if order["status"] not in expected:
        raise ValueError(f"Order #{order_id} is {order['status']}; it cannot be confirmed now")
    method = next((m for m in order["data"].get("payment_methods", []) if m["id"] == payment_method_id), None)
    if not method:
        raise ValueError("Choose one of the listed payment methods")
    if not method["supported"]:
        raise ValueError(f"{method['label']} is not supported in this POC")

    s = db.get_settings()
    if auto:
        if order["mode"] == "live" and not s["auto_checkout_live"]:
            raise ValueError("Auto-order for live mode is switched off")
        if order["mode"] == "live" and method["group"] != "Cash":
            raise ValueError("Live auto-order only uses Pay on Delivery")
    commerce = get_commerce(order["mode"])

    # Re-check the live cart: if anything changed since review, show it again and require a new confirmation.
    fresh = await commerce.get_cart()
    if cart_signature(fresh) != cart_signature(order["data"]["cart"]):
        db.update_order(order_id, status="awaiting_confirmation", cart=fresh)
        log("warn", "agent", f"Order #{order_id}: cart changed since review ({fresh['total_display']}) - please review and confirm again")
        return {"changed": True, "order": db.get_order(order_id)}
    if fresh["total"] is None or fresh["total"] > s["max_order_value"]:
        db.update_order(order_id, status="blocked_max_value", cart=fresh)
        log("warn", "agent", f"Order #{order_id} blocked: total exceeds max order value")
        return {"blocked": True, "order": db.get_order(order_id)}

    pre_ids = await commerce.active_order_ids()

    # Atomic state change - a double click or a second tab cannot place a second order.
    if not db.transition(order_id, expected, "placing"):
        raise ValueError("Order is already being placed")
    db.update_order(order_id, payment_method=method, pre_checkout_order_ids=pre_ids, auto_place_at=None,
                    confirmed_at=db.now(), confirm_duplicate=confirm_duplicate)
    log("info", "mcp", f"Order #{order_id}: {'auto-order (standing Pay-on-Delivery instruction)' if auto else 'user confirmed'} - checkout(paymentMethod={method['group']}"
        + (", confirmDuplicate=true" if confirm_duplicate else "") + ")")

    try:
        result = await commerce.checkout(order["data"]["address"]["id"], method["group"], confirm_duplicate, s)
    except CommerceError as e:
        log("error", "mcp", f"Order #{order_id}: checkout not sent - {e}")
        return {"order": db.update_order(order_id, status=expected[0], error=str(e))}

    if result["outcome"] == "success":
        log("info", "agent", f"Order #{order_id} placed on Swiggy Instamart - order id {result['order_id']}")
        return {"order": db.update_order(order_id, status="placed", swiggy_order_id=result["order_id"],
                                         placed_at=db.now(), error=None, checkout_message=result["message"])}
    if result["outcome"] == "duplicate":
        log("warn", "mcp", f"Order #{order_id}: Swiggy flagged a probable duplicate - needs your explicit decision")
        return {"order": db.update_order(order_id, status="duplicate_suspected", error=result["message"])}

    log("error", "mcp", f"Order #{order_id}: checkout outcome unclear - {result['message'][:200]}. Not retrying; reconciling.")
    db.update_order(order_id, status="unknown", error=result["message"])
    return {"order": await reconcile_order(order_id)}


async def reconcile_order(order_id: int) -> dict:
    """Read-only check after an ambiguous checkout: did an order get created? Never re-sends checkout."""
    order = db.get_order(order_id)
    if order["status"] != "unknown":
        return order
    commerce = get_commerce(order["mode"])
    try:
        ids = await commerce.active_order_ids()
        new = [i for i in ids if i not in set(order["data"].get("pre_checkout_order_ids") or [])]
        if new:
            log("info", "agent", f"Order #{order_id}: reconciliation found new Swiggy order {new[0]} - marked placed")
            return db.update_order(order_id, status="placed", swiggy_order_id=new[0], placed_at=db.now())
        cart = await commerce.get_cart()
    except Exception as e:  # noqa: BLE001
        log("error", "agent", f"Order #{order_id}: reconciliation failed ({e}); still unknown - check the Swiggy app")
        return db.update_order(order_id, reconcile_error=str(e))
    if cart["items"]:
        log("warn", "agent", f"Order #{order_id}: no new order and cart still has items - checkout did not go through")
        return db.update_order(order_id, status="failed", reconciled_at=db.now())
    log("warn", "agent", f"Order #{order_id}: no active order found but cart is empty - still unknown; check the Swiggy app")
    return db.update_order(order_id, reconciled_at=db.now())


async def track_order(order_id: int) -> dict:
    order = db.get_order(order_id)
    if order["status"] != "placed":
        return order
    try:
        t = await get_commerce(order["mode"]).track(order)
    except Exception as e:  # noqa: BLE001
        log("warn", "tracking", f"Order #{order_id}: tracking failed - {e}")
        return db.update_order(order_id, tracking_error=str(e)[:200])
    prev = (order["data"].get("tracking") or {}).get("status_text")
    order = db.update_order(order_id, tracking=t | {"checked_at": db.now()}, tracking_error=None)
    if t["status_text"] != prev:
        log("info", "tracking", f"Order #{order_id}: {t['status_text']}")
    if t["delivered"]:
        order = db.update_order(order_id, status="delivered", delivered_at=db.now())
        db.set_state("low_streaks", {})
        log("info", "agent", f"Order #{order_id} delivered - monitoring continues")
    return order


async def cancel_order(order_id: int) -> dict:
    order = db.get_order(order_id)
    allowed = ("prepare_failed", "awaiting_confirmation", "blocked_max_value", "duplicate_suspected")
    if not db.transition(order_id, allowed, "cancelled"):
        raise ValueError(f"Order #{order_id} is {order['status']} and cannot be cancelled here"
                         + (" - placed orders can only be cancelled via Swiggy customer care (080-67466729)" if order["status"] == "placed" else ""))
    log("info", "agent", f"Order #{order_id} cancelled before checkout")
    if order["status"] != "prepare_failed" or order["data"].get("error_kind") != "cart_not_empty":
        try:
            await get_commerce(order["mode"]).clear_cart()
            log("info", "mcp", "Cart cleared")
        except Exception as e:  # noqa: BLE001
            log("warn", "mcp", f"Could not clear cart: {e}")
    return db.get_order(order_id)


async def clear_cart_and_retry(order_id: int) -> dict:
    order = db.get_order(order_id)
    if order["status"] != "prepare_failed":
        raise ValueError("Only a failed preparation can be retried")
    if order["data"].get("error_kind") == "cart_not_empty":
        await get_commerce(order["mode"]).clear_cart()
        log("info", "mcp", "Cart cleared at your request")
    return await prepare_order(order_id)


def resolve_manually(order_id: int, outcome: str) -> dict:
    order = db.get_order(order_id)
    rules = {"placed": ("unknown",), "failed": ("unknown",), "delivered": ("placed", "unknown")}
    if outcome not in rules or not db.transition(order_id, rules[outcome], outcome):
        raise ValueError(f"Cannot mark order #{order_id} ({order['status']}) as {outcome}")
    log("info", "agent", f"Order #{order_id} manually marked {outcome}")
    if outcome == "delivered":
        db.set_state("low_streaks", {})
    return db.get_order(order_id)


async def tracking_loop(interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        order = db.active_order()
        if order and order["status"] == "placed":
            await track_order(order["id"])
