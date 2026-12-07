"""Telegram channel for the fridge agent.

Send the bot fridge photos (one or an album) with an optional caption such as
"also add 2 bread and a litre of milk". The agent scans the photos, adds the extra
items, builds the Instamart cart and replies with the cart, address and total plus
Confirm / Cancel buttons. Tapping Confirm places the order (Pay on Delivery) and the
bot replies with the Swiggy order number and tracking updates.

Uses the Telegram Bot API with long polling (no public URL needed).
"""

import asyncio
import html
from datetime import datetime, timezone

import httpx

from . import agent, config, db, vision
from .core.inventory import merge_request, parse_request_rules

API = "https://api.telegram.org"
ALBUM_WAIT_SECONDS = 2.5
WATCH_INTERVAL = 2.0

HELP = (
    "👁 <b>StockSight</b> · camera-driven restocking\n\n"
    "Send me 1–6 photos of your open fridge (as one album). Add a caption for anything extra, e.g.\n"
    "<i>also add 2 bread and 1 litre milk</i>\n\n"
    "I'll count your grocery-list items, add the extras, build the Swiggy Instamart cart and send it here. "
    "Tap <b>Confirm</b> to place it (Pay on Delivery).\n\n"
    "You can also send just text (\"order 6 eggs and curd\").\n"
    "/status – inventory and current order"
)


def _esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


class TelegramBot:
    def __init__(self) -> None:
        self.token = config.TELEGRAM_BOT_TOKEN
        self.allowed = set(config.TELEGRAM_ALLOWED_CHAT_IDS)
        self.username: str | None = None
        self.last_error: str | None = None
        self.connected = False
        self._client: httpx.AsyncClient | None = None
        self._tasks: list[asyncio.Task] = []
        self._albums: dict[str, dict] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------ lifecycle

    @property
    def enabled(self) -> bool:
        return bool(self.token)

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "connected": self.connected,
            "username": self.username,
            "allowed_chats": len(self.allowed),
            "last_error": self.last_error,
        }

    def start(self) -> None:
        if not self.enabled:
            return
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(40.0, connect=10.0))
        self._tasks = [asyncio.create_task(self._poll_loop()), asyncio.create_task(self._watch_loop())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        if self._client:
            await self._client.aclose()

    # ------------------------------------------------------------------ Bot API helpers

    async def _api(self, method: str, **params):
        """Telegram call. Retried only when the request certainly did not take effect: connection failures
        before sending, and 429 'Too Many Requests' (Telegram says how long to wait). Never on read timeouts,
        so a message is not sent twice."""
        for attempt in range(1, 4):
            try:
                r = await self._client.post(f"{API}/bot{self.token}/{method}", json=params)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if attempt == 3:
                    raise
                await asyncio.sleep(attempt)
                continue
            data = r.json()
            if data.get("ok"):
                return data["result"]
            retry_after = (data.get("parameters") or {}).get("retry_after")
            if data.get("error_code") == 429 and retry_after and attempt < 3:
                await asyncio.sleep(min(float(retry_after), 30))
                continue
            raise RuntimeError(f"Telegram {method} failed: {data.get('description')}")

    async def send(self, chat_id: int, text: str, buttons: list[list[tuple[str, str]]] | None = None) -> None:
        params = {"chat_id": chat_id, "text": text[:4000], "parse_mode": "HTML", "disable_web_page_preview": True}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
        try:
            await self._api("sendMessage", **params)
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)[:200]
            db.add_log("warn", "telegram", f"Could not send message: {e}")

    async def broadcast(self, text: str, buttons=None) -> None:
        for chat_id in self.allowed:
            await self.send(chat_id, text, buttons)

    async def _download(self, file_id: str) -> tuple[bytes, str]:
        f = await self._api("getFile", file_id=file_id)
        r = await self._client.get(f"{API}/file/bot{self.token}/{f['file_path']}")
        r.raise_for_status()
        path = f["file_path"].lower()
        mime = "image/png" if path.endswith(".png") else "image/webp" if path.endswith(".webp") else "image/jpeg"
        return r.content, mime

    # ------------------------------------------------------------------ polling

    async def _poll_loop(self) -> None:
        offset = None
        while True:
            try:
                if not self.username:
                    me = await self._api("getMe")
                    self.username = me.get("username")
                    db.add_log("info", "telegram", f"Telegram bot @{self.username} connected")
                updates = await self._api("getUpdates", timeout=25, offset=offset,
                                          allowed_updates=["message", "callback_query"])
                self.connected, self.last_error = True, None
                for u in updates:
                    offset = u["update_id"] + 1
                    try:
                        await self._handle_update(u)
                    except Exception as e:  # noqa: BLE001
                        db.add_log("error", "telegram", f"Update handling failed: {type(e).__name__}: {e}")
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.connected = False
                if self.last_error != str(e)[:200]:
                    db.add_log("error", "telegram", f"Polling error: {e}")
                self.last_error = str(e)[:200]
                await asyncio.sleep(5)

    async def _handle_update(self, u: dict) -> None:
        if "callback_query" in u:
            return await self._handle_callback(u["callback_query"])
        msg = u.get("message")
        if not msg:
            return
        chat_id = msg["chat"]["id"]
        if chat_id not in self.allowed:
            await self.send(chat_id, f"⛔ This chat isn't authorised.\nYour chat id is <code>{chat_id}</code> — add "
                                     f"<code>TELEGRAM_ALLOWED_CHAT_IDS={chat_id}</code> to .env and restart the backend.")
            db.add_log("warn", "telegram", f"Ignored message from unauthorised chat {chat_id}")
            return
        text = (msg.get("caption") or msg.get("text") or "").strip()
        file_id = None
        if msg.get("photo"):
            file_id = msg["photo"][-1]["file_id"]  # largest size
        elif (msg.get("document") or {}).get("mime_type", "").startswith("image/"):
            file_id = msg["document"]["file_id"]

        if not file_id:
            if text.startswith("/start") or text.startswith("/help"):
                return await self.send(chat_id, HELP)
            if text.startswith("/status"):
                return await self.send(chat_id, self._status_text())
            if text.startswith("/"):
                return await self.send(chat_id, "Unknown command. /help")
            return asyncio.create_task(self._process(chat_id, [], text))

        group = msg.get("media_group_id")
        if not group:
            return asyncio.create_task(self._process(chat_id, [file_id], text))
        album = self._albums.setdefault(group, {"chat": chat_id, "files": [], "caption": "", "task": None})
        album["files"].append(file_id)
        if text:
            album["caption"] = text
        if album["task"]:
            album["task"].cancel()
        album["task"] = asyncio.create_task(self._flush_album(group))

    async def _flush_album(self, group: str) -> None:
        await asyncio.sleep(ALBUM_WAIT_SECONDS)
        album = self._albums.pop(group, None)
        if album:
            await self._process(album["chat"], album["files"][:6], album["caption"])

    # ------------------------------------------------------------------ the request

    async def _process(self, chat_id: int, file_ids: list[str], text: str) -> None:
        try:
            await self._process_inner(chat_id, file_ids, text)
        except Exception as e:  # noqa: BLE001 - runs in a background task; never fail silently
            db.add_log("error", "telegram", f"Request failed: {type(e).__name__}: {e}")
            await self.send(chat_id, f"⚠️ Something went wrong handling that request: {_esc(type(e).__name__)}. Check the dashboard logs.")

    async def _process_inner(self, chat_id: int, file_ids: list[str], text: str) -> None:
        async with self._lock:
            active = db.active_order()
            if active:
                if active["status"] == "placed":
                    return await self.send(chat_id, f"Order #{active['id']} is on its way. I'll take a new request once it's "
                                                    "delivered (or mark it delivered on the dashboard).")
                return await self.send(chat_id, f"Order #{active['id']} is still <b>{_esc(active['status'])}</b>. "
                                                "Confirm or cancel it first, then send the photos again.")
            s = db.get_settings()
            lines: list[dict] = []
            summary = ""
            if file_ids:
                await self.send(chat_id, f"📷 Got {len(file_ids)} photo{'s' if len(file_ids) > 1 else ''} — analysing…")
                try:
                    images = [await self._download(f) for f in file_ids]
                except Exception as e:  # noqa: BLE001
                    return await self.send(chat_id, f"Couldn't download the photos: {_esc(e)}")
                self._save_frames(images)
                try:
                    result = await agent.analyze_images(images)
                except RuntimeError as e:
                    return await self.send(chat_id, f"⚠️ Scan failed: {_esc(e)}")
                scan = agent.process_scan(result, "telegram", len(images), auto_order=False)
                lines = scan["lines"]
                summary = self._scan_text(result, s)

            extras = []
            if text:
                try:
                    extras = await vision.parse_extra_items(text, s["watchlist"])
                except Exception as e:  # noqa: BLE001
                    db.add_log("warn", "telegram", f"LLM couldn't parse extras ({e}); using simple parser")
                    extras = parse_request_rules(text, s["watchlist"])
            lines = self._merge_extras(lines, extras, s["watchlist"])
            if extras:
                summary += "\n➕ <b>Extra items</b>: " + ", ".join(
                    f"{_esc(e['name'])} ×{e['quantity']}{' units' if e.get('count_type') == 'units' else ''}" for e in extras)

            if not lines and not file_ids:
                db.add_log("info", "telegram", f"No items found in message: {text[:80]!r}")
                return await self.send(chat_id, "🤔 I couldn't find any items in that message. Try something like "
                                                "<i>2 coca cola</i> or <i>add 6 eggs and 1 litre milk</i>, or send a fridge photo.")
            if not lines:
                return await self.send(chat_id, (summary + "\n\n" if summary else "") + "✅ Everything is stocked — nothing to order.")
            await self.send(chat_id, summary + "\n\n🛒 Building your Instamart cart…")
            db.add_log("info", "telegram", f"Telegram request: {len(file_ids)} photo(s), {len(extras)} extra item(s)")
            order_id = await agent.start_replenishment(lines, origin={"channel": "telegram", "chat_id": chat_id})
            if order_id is None:
                await self.send(chat_id, "Another order became active meanwhile — not creating a second one.")
            # the watcher sends the cart with Confirm / Cancel buttons

    def _save_frames(self, images) -> None:
        frames = config.DATA_DIR / "frames"
        frames.mkdir(exist_ok=True)
        for old in frames.glob("frame_*.jpg"):
            old.unlink()
        for i, (data, _) in enumerate(images):
            (frames / f"frame_{i}.jpg").write_bytes(data)
        db.set_state("last_scan", {"at": db.now(), "count": len(images), "source": "telegram"})

    @staticmethod
    def _merge_extras(lines: list[dict], extras: list[dict], watchlist: list[dict]) -> list[dict]:
        """Same merge rules as the agent's add_request tool (app/core/inventory.merge_request)."""
        needs = {l["item"]["id"]: {**l, "extra": bool(l.get("extra")), "status": "pending"} for l in lines}
        for e in extras:
            merge_request(needs, watchlist, e)
        return [{"item": n["item"], "detected": n["detected"], "need_units": n["need_units"], "extra": n["extra"]}
                for n in needs.values()]

    @staticmethod
    def _scan_text(result: dict, s: dict) -> str:
        watch = {w["id"]: w for w in s["watchlist"]}
        rows = []
        for it in result["items"]:
            w = watch.get(it["id"])
            if not w:
                continue
            if not it.get("valid"):
                rows.append(f"• {_esc(w['name'])}: ? (unsure, ignored)")
            else:
                flag = " 🔻 low" if it.get("low") else ""
                rows.append(f"• {_esc(w['name'])}: {it['quantity']}/{w['target']}{flag}")
        text = f"🔍 <b>Scan</b> (visibility: {_esc(result['image_visibility'])})\n" + "\n".join(rows)
        others = result.get("other_products") or []
        if others:
            text += "\nAlso seen: " + ", ".join(f"{_esc(o['name'])} ×{o['quantity']}" for o in others[:8])
        return text

    def _status_text(self) -> str:
        s = db.get_settings()
        inv = db.get_state("inventory", {})
        rows = [f"• {_esc(w['name'])}: {inv.get(w['id'], {}).get('count', '—')}/{w['target']}" for w in s["watchlist"]]
        o = db.active_order()
        order = f"Order #{o['id']}: {_esc(o['status'])}" if o else "No active order"
        return f"📦 <b>Inventory</b> ({_esc(s['mode'])} mode)\n" + "\n".join(rows) + f"\n\n{order}"

    # ------------------------------------------------------------------ order notifications

    async def _watch_loop(self) -> None:
        sent: dict = db.get_state("tg_notified")
        if sent is None:  # first run: don't replay history
            sent = {str(o["id"]): self._key(o) for o in db.recent_orders(20)}
            db.set_state("tg_notified", sent)
        while True:
            await asyncio.sleep(WATCH_INTERVAL)
            try:
                for o in reversed(db.recent_orders(5)):
                    k = self._key(o)
                    if sent.get(str(o["id"])) == k:
                        continue
                    sent[str(o["id"])] = k
                    db.set_state("tg_notified", sent)
                    msg = self._order_message(o)
                    if msg:
                        await self.broadcast(*msg)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                db.add_log("error", "telegram", f"Notification error: {e}")

    @staticmethod
    def _key(o: dict) -> str:
        d = o["data"]
        return "|".join(str(x) for x in (o["status"], (d.get("cart") or {}).get("total"),
                                          d.get("auto_place_at"), (d.get("tracking") or {}).get("status_text")))

    @staticmethod
    def _total_tag(o: dict) -> str:
        total = (o["data"].get("cart") or {}).get("total")
        return f"{total:g}" if isinstance(total, (int, float)) else "na"

    def _order_message(self, o: dict):
        d, oid, st = o["data"], o["id"], o["status"]
        mode = "🔴 LIVE — real Swiggy order" if o["mode"] == "live" else "🧪 Simulation — nothing is purchased"
        if st == "awaiting_confirmation":
            body = self._cart_text(o)
            if d.get("auto_place_at"):
                secs = max(0, int((datetime.fromisoformat(d["auto_place_at"]) - datetime.now(timezone.utc)).total_seconds()))
                return (f"{body}\n\n⏱ Auto-placing with Pay on Delivery in ~{secs}s.\n{mode}",
                        [[("✋ Hold", f"h:{oid}"), ("❌ Cancel", f"x:{oid}")]])
            cod = next((m for m in d.get("payment_methods", []) if m["group"] == "Cash" and m["supported"]), None)
            if not cod:
                return (f"{body}\n\nPay on Delivery isn't available for this cart — confirm on the dashboard.\n{mode}",
                        [[("❌ Cancel", f"x:{oid}")]])
            return (f"{body}\n\nPayment: <b>{_esc(cod['label'])}</b>\n{mode}\nConfirm to place this order?",
                    [[(f"✅ Confirm {d['cart']['total_display']}", f"c:{oid}:{self._total_tag(o)}"), ("❌ Cancel", f"x:{oid}")]])
        if st == "blocked_max_value":
            return (f"{self._cart_text(o)}\n\n⛔ Total is above your max order value (₹{d.get('max_order_value')}). Not placing it.",
                    [[("❌ Cancel order", f"x:{oid}")]])
        if st == "prepare_failed":
            hint = "\nChoose a delivery address on the dashboard (Swiggy card), then tap Retry." if d.get("error_kind") == "address_needed" else ""
            return (f"⚠️ Order #{oid}: couldn't build the cart.\n{_esc(d.get('error'))}{hint}",
                    [[("🔁 Retry", f"r:{oid}"), ("❌ Cancel", f"x:{oid}")]])
        if st == "placing":
            return (f"⏳ Order #{oid}: placing on Swiggy…", None)
        if st == "placed":
            t = (d.get("tracking") or {}).get("status_text")
            if t:
                return (f"🚚 Order #{oid} ({_esc(d.get('swiggy_order_id'))}): <b>{_esc(t)}</b>", None)
            return (f"✅ <b>Order placed!</b>\nSwiggy order number: <code>{_esc(d.get('swiggy_order_id'))}</code>\n"
                    f"Total: {_esc((d.get('cart') or {}).get('total_display'))} · {_esc((d.get('payment_method') or {}).get('label'))}\n"
                    f"Deliver to: {_esc((d.get('address') or {}).get('label'))}\n"
                    "To cancel, call Swiggy customer care: 080-67466729", None)
        if st == "delivered":
            return (f"📦 Order #{oid} ({_esc(d.get('swiggy_order_id'))}) delivered.", None)
        if st == "unknown":
            return (f"⚠️ Order #{oid}: checkout outcome is unclear. I did <b>not</b> retry.\n{_esc(d.get('error'))}",
                    [[("🔎 Check Swiggy", f"k:{oid}")]])
        if st == "duplicate_suspected":
            return (f"⚠️ Order #{oid}: Swiggy thinks this may be a duplicate order.\n{_esc(d.get('error'))}",
                    [[("Place anyway", f"d:{oid}:{self._total_tag(o)}"), ("❌ Cancel", f"x:{oid}")]])
        if st == "failed":
            return (f"❌ Order #{oid} was not placed. {_esc(d.get('error'))}", None)
        if st == "cancelled":
            return (f"Order #{oid} cancelled.", None)
        return None

    @staticmethod
    def _cart_text(o: dict) -> str:
        d = o["data"]
        rows = []
        for l in d.get("lines", []):
            why = "requested" if l.get("extra") or l.get("detected") is None else f"{l['detected']}→{l['item']['target']}"
            if l.get("status") == "ok":
                p = l["product"]
                price = f" · ₹{p['unit_price'] * l['packs']:g}" if p.get("unit_price") else ""
                rows.append(f"• {l['packs']} × {_esc(p['name'])} ({_esc(p['size'])}){price}  <i>[{_esc(l['item']['name'])} {why}]</i>")
                sel = p.get("selection") or {}
                if sel.get("by") == "llm" and sel.get("reason"):
                    rows.append(f"   🤖 <i>{_esc(sel['reason'][:140])}</i>")
            else:
                rows.append(f"• <s>{_esc(l['item']['name'])}</s> — {_esc(l.get('note'))}")
        cart = d.get("cart") or {}
        bill = "\n".join(f"{_esc(b['label'])}: {_esc(b['value'])}" for b in cart.get("bill_lines", []))
        addr = d.get("address") or {}
        return (f"🛒 <b>Order #{o['id']}</b>\n" + "\n".join(rows) + (f"\n\n{bill}" if bill else "")
                + f"\n<b>To pay: {_esc(cart.get('total_display'))}</b>"
                + f"\n📍 {_esc(addr.get('label'))} {_esc((addr.get('line') or '')[:60])}")

    # ------------------------------------------------------------------ buttons

    async def _handle_callback(self, cq: dict) -> None:
        chat_id = cq["message"]["chat"]["id"]
        try:
            await self._api("answerCallbackQuery", callback_query_id=cq["id"])
        except Exception:  # noqa: BLE001
            pass
        if chat_id not in self.allowed:
            return
        try:  # remove the buttons so a message can't be tapped twice
            await self._api("editMessageReplyMarkup", chat_id=chat_id, message_id=cq["message"]["message_id"],
                            reply_markup={"inline_keyboard": []})
        except Exception:  # noqa: BLE001
            pass
        parts = (cq.get("data") or "").split(":")
        action, oid = parts[0], int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        order = db.get_order(oid) if oid else None
        if not order:
            return await self.send(chat_id, "That order no longer exists.")
        try:
            if action in ("c", "d"):
                if len(parts) < 3 or parts[2] != self._total_tag(order):
                    return await self.send(chat_id, "This cart changed since that message — use the latest one.")
                cod = next((m for m in order["data"].get("payment_methods", []) if m["group"] == "Cash" and m["supported"]), None)
                if not cod:
                    return await self.send(chat_id, "Pay on Delivery isn't available for this cart.")
                db.add_log("info", "telegram", f"Order #{oid}: confirmed in Telegram (Pay on Delivery)")
                r = await agent.confirm_order(oid, cod["id"], confirm_duplicate=(action == "d"))
                if r.get("changed"):
                    await self.send(chat_id, "The cart changed on Swiggy before placing — sending the updated cart.")
            elif action == "x":
                await agent.cancel_order(oid)
            elif action == "h":
                agent.hold_order(oid)
                await self.send(chat_id, f"Order #{oid} held — confirm it on the dashboard when ready.")
            elif action == "r":
                await agent.clear_cart_and_retry(oid)
            elif action == "k":
                await agent.reconcile_order(oid)
        except Exception as e:  # noqa: BLE001
            await self.send(chat_id, f"⚠️ {_esc(e)}")


bot = TelegramBot()
