"""FastAPI app: camera frame ingestion, dashboard state, settings, Swiggy OAuth and order actions."""

import asyncio
import base64
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from . import agent, config, db, vision
from .guards import router as guards_router
from .telegram_bot import bot as telegram_bot
from .commerce import CommerceError, NotAuthenticated, get_commerce, swiggy_commerce

FRAME_DIR = config.DATA_DIR / "frames"
FRAME_DIR.mkdir(exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init()
    db.add_log("info", "system", f"Backend started in {db.get_settings()['mode']} mode")
    task = asyncio.create_task(agent.tracking_loop(config.TRACKING_POLL_SECONDS))
    telegram_bot.start()
    yield
    task.cancel()
    await telegram_bot.stop()


app = FastAPI(title="StockSight", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(guards_router)


def _err(e: Exception) -> HTTPException:
    if isinstance(e, NotAuthenticated):
        return HTTPException(401, str(e))
    if isinstance(e, (ValueError, CommerceError)):
        return HTTPException(400, str(e))
    return HTTPException(502, f"{type(e).__name__}: {e}")


# ---------------------------------------------------------------- state

def _lan_ip() -> str | None:
    """The laptop's Wi-Fi/LAN address, so the dashboard can show the phone URL."""
    import socket

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent for UDP connect
            return s.getsockname()[0]
    except OSError:
        return None


@app.get("/api/state")
async def get_state():
    s = db.get_settings()
    commerce = get_commerce(s["mode"])
    return {
        "settings": s,
        "llm": {"base_url": config.LLM_BASE_URL, "model": config.LLM_MODEL, "key_set": bool(config.LLM_API_KEY),
                "vision_model": config.VISION_MODEL},
        "monitoring": agent.is_monitoring(),
        "lan_ip": _lan_ip(),
        "telegram": telegram_bot.status(),
        "inventory": db.get_state("inventory", {}),
        "streaks": db.get_state("low_streaks", {}),
        "scans": db.recent_scans(10),
        "last_scan": db.get_state("last_scan"),
        "swiggy": await commerce.status(),
        "active_order": db.active_order(),
        "orders": db.recent_orders(8),
        "logs": db.recent_logs(80),
    }


# ---------------------------------------------------------------- monitoring & frames

class MonitoringIn(BaseModel):
    running: bool


@app.post("/api/monitoring")
async def set_monitoring(body: MonitoringIn):
    agent.set_monitoring(body.running)
    return {"monitoring": body.running}


class ScanIn(BaseModel):
    images: list[str]  # data URLs (data:image/jpeg;base64,...)
    source: str = "manual_scan"  # manual_scan (1-N photos taken together) | auto_camera (10s capture)


MAX_IMAGES = 6


@app.post("/api/scans")
async def post_scan(body: ScanIn):
    if not 1 <= len(body.images) <= MAX_IMAGES:
        raise HTTPException(400, f"Send between 1 and {MAX_IMAGES} photos")
    if body.source not in ("manual_scan", "auto_camera"):
        raise HTTPException(400, "Unknown source")
    images = []
    for i, url in enumerate(body.images):
        m = re.match(r"data:(image/[\w.+-]+);base64,(.*)", url, re.S)
        if not m:
            raise HTTPException(400, "Expected base64 image data URLs")
        data = base64.b64decode(m.group(2))
        if len(data) > 8 * 1024 * 1024:
            raise HTTPException(413, "Image too large")
        images.append((data, m.group(1)))
    for old in FRAME_DIR.glob("frame_*.jpg"):
        old.unlink()
    for i, (data, _) in enumerate(images):
        (FRAME_DIR / f"frame_{i}.jpg").write_bytes(data)
    db.set_state("last_scan", {"at": db.now(), "count": len(images), "source": body.source})
    return await agent.handle_scan(images, body.source)


@app.get("/api/frames/{index}")
async def get_frame(index: int):
    path = FRAME_DIR / f"frame_{index}.jpg"
    if not path.exists():
        raise HTTPException(404, "No frame")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/simulate/scan")
async def simulate_scan():
    """Run one scan with the mock counts from the grocery list (no camera needed)."""
    if not agent.is_monitoring():
        raise HTTPException(400, "Start monitoring first")
    s = db.get_settings()
    if s["mode"] == "live":
        raise HTTPException(400, "Simulated scans are only available in simulation mode")
    return agent.process_scan(vision.analyze_mock(s["watchlist"]), "simulated", 0)


# ---------------------------------------------------------------- settings

@app.put("/api/settings")
async def put_settings(patch: dict):
    current = db.get_settings()
    if "mode" in patch and patch["mode"] != current["mode"] and db.active_order():
        raise HTTPException(400, "Finish or cancel the active order before switching mode")
    merged = {**current, **patch}
    if merged.get("mode") == "live" and merged.get("vision_provider") == "mock":
        raise HTTPException(400, "Live mode needs real vision: set Vision provider to LLM first")
    try:
        new = db.update_settings(patch)
    except ValueError as e:
        raise HTTPException(400, str(e))
    changed = {k: v for k, v in new.items() if current.get(k) != v}
    if changed.get("auto_checkout_live") is True:
        db.add_log("warn", "settings", "Live auto-order ENABLED: real Swiggy orders will be placed with Pay on Delivery without a click")
    if changed:
        parts = [f"grocery list ({len(v)} items)" if k == "watchlist" else f"{k}={v}" for k, v in changed.items()]
        db.add_log("info", "settings", "Updated " + ", ".join(parts))
    return new


# ---------------------------------------------------------------- Swiggy MCP

@app.post("/api/swiggy/login")
async def swiggy_login():
    try:
        result = await swiggy_commerce.start_login()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    db.add_log("info", "mcp", "Swiggy OAuth login started" if "auth_url" in result else "Swiggy already authenticated")
    return result


@app.get("/oauth/callback", response_class=HTMLResponse)
async def oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    ok = swiggy_commerce.handle_callback(code, state, error)
    if ok:
        db.add_log("info", "mcp", "Swiggy OAuth code received - finishing login")
    msg = "Swiggy connected. You can close this tab and return to the dashboard." if ok else f"Login failed or expired ({error or 'no pending login'})."
    return f"""<html><body style="font-family:system-ui;background:#0b1020;color:#e6e9f2;display:grid;place-items:center;height:100vh">
<div style="text-align:center"><h2>{msg}</h2><a style="color:#7aa2ff" href="{config.FRONTEND_URL}">Open dashboard</a></div>
<script>setTimeout(()=>window.close(),1500)</script></body></html>"""


@app.post("/api/swiggy/test")
async def swiggy_test():
    try:
        status = await swiggy_commerce.test_connection()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    db.add_log("info", "mcp", f"Connected to {status['server']} - {len(status['tools'])} tools discovered")
    return status


@app.post("/api/swiggy/logout")
async def swiggy_logout():
    swiggy_commerce.logout()
    db.add_log("info", "mcp", "Swiggy tokens removed (logged out)")
    return {"ok": True}


@app.get("/api/swiggy/addresses")
async def swiggy_addresses():
    try:
        return await get_commerce(db.get_settings()["mode"]).list_addresses()
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/swiggy/clear-cart")
async def swiggy_clear_cart():
    try:
        await get_commerce(db.get_settings()["mode"]).clear_cart()
    except Exception as e:  # noqa: BLE001
        raise _err(e)
    db.add_log("info", "mcp", "Instamart cart cleared at your request")
    return {"ok": True}


# ---------------------------------------------------------------- orders

class ConfirmIn(BaseModel):
    payment_method_id: str
    confirm_duplicate: bool = False


class ResolveIn(BaseModel):
    outcome: str


async def _order_action(coro):
    try:
        return await coro
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/orders/{order_id}/confirm")
async def confirm(order_id: int, body: ConfirmIn):
    return await _order_action(agent.confirm_order(order_id, body.payment_method_id, body.confirm_duplicate))


@app.post("/api/orders/{order_id}/cancel")
async def cancel(order_id: int):
    return await _order_action(agent.cancel_order(order_id))


@app.post("/api/orders/{order_id}/retry")
async def retry(order_id: int):
    return await _order_action(agent.clear_cart_and_retry(order_id))


@app.post("/api/orders/{order_id}/hold")
async def hold(order_id: int):
    try:
        return agent.hold_order(order_id)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.post("/api/orders/{order_id}/reconcile")
async def reconcile(order_id: int):
    return await _order_action(agent.reconcile_order(order_id))


@app.post("/api/orders/{order_id}/track")
async def track(order_id: int):
    return await _order_action(agent.track_order(order_id))


@app.post("/api/orders/{order_id}/resolve")
async def resolve(order_id: int, body: ResolveIn):
    try:
        return agent.resolve_manually(order_id, body.outcome)
    except Exception as e:  # noqa: BLE001
        raise _err(e)


@app.get("/health")
async def health():
    return Response("ok")
