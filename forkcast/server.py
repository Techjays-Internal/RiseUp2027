"""FastAPI app: the web app, the REST API and the live WebSocket.

Who is calling (secrets never ride in URLs, which end up in access logs):
- REST: the user id in the X-Forkcast-User header and, when FORKCAST_ACCESS_TOKEN is set,
  the token in X-Forkcast-Token. `/`, `/static/*` and `/api/health` need neither.
- WebSocket /ws/live: the first message is {"type": "hello", "user", "token", "resume"}.
A user id is a bearer secret issued by POST /api/users (see forkcast.ids): only issued ids of
users that exist are accepted, and logs show user_ref(user_id), never the id itself. Only
POST /api/users creates a user.

/ws/live close codes: 1000 a normal end; 1008 a refused hello, or the user deleted their data
(DELETE /api/data ends their open sessions); 1009 a message over 1 MB; 1011 the model failed
or is not configured, so reconnecting will not help.
"""

import asyncio
import hmac
import json
import logging
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi import Path as PathParam
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from pydantic import BaseModel, Field, StringConstraints
from starlette.datastructures import Headers
from starlette.websockets import WebSocketState

from forkcast.agent import build_agent, session_start_cue
from forkcast.budget import BudgetMeter, RunBudget
from forkcast.clock import Clock, SystemClock
from forkcast.config import Settings
from forkcast.ids import new_user_id, user_ref, valid_user_id
from forkcast.live import CLOSE_FAILED, BridgeObserver, make_run_config, run_bridge
from forkcast.nudges import NudgeScheduler
from forkcast.nutrition import NutritionClient
from forkcast.observer import default_observer_factory
from forkcast.otel import configure_export
from forkcast.store import NAME_MAX_CHARS, WATER_ML_MAX, WATER_ML_MIN, Store, UnknownUser
from forkcast.tools import LoopGuard, make_tools
from forkcast.trace import Tracer

log = logging.getLogger(__name__)
WEB_DIR = Path(__file__).parent / "web"
APP_NAME = "forkcast"
USER_HEADER = "X-Forkcast-User"
TOKEN_HEADER = "X-Forkcast-Token"  # noqa: S105  (a header name, not a secret)
OPEN_API_PATHS = {"/api/health"}  # reachable without the access token, like / and /static
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_WS_MESSAGE_BYTES = 1024 * 1024  # also uvicorn's ws_max_size (see __main__)
HELLO_TIMEOUT_S = 5.0
NUDGE_GLASS_ML = 250  # what the "log a glass" nudge action logs
_DEFAULT = object()  # create_app's observer_factory default: guardrails + telemetry

ObserverFactory = Callable[[str, str], BridgeObserver | None]


def token_ok(supplied, expected: str) -> bool:
    return isinstance(supplied, str) and hmac.compare_digest(supplied.encode(), expected.encode())


def origin_allowed(origin: str | None, host: str | None) -> bool:
    # Only the page this server served (same scheme-less host:port as the Host header, which
    # TrustedHostMiddleware has already checked) may drive it and spend the Gemini key.
    if not origin or not host:
        return False
    parsed = urlparse(origin)
    return parsed.scheme in ("http", "https") and parsed.netloc == host


def require_user(request: Request, x_forkcast_user: Annotated[str | None, Header()] = None) -> str:
    """FastAPI dependency: the caller's user id from the X-Forkcast-User header.

    400 unless it is a server-issued id; 404 unless that user exists.
    """
    if not valid_user_id(x_forkcast_user):
        raise HTTPException(400, f"Send a valid user id in the {USER_HEADER} header.")
    if not request.app.state.store.has_user(x_forkcast_user):
        raise HTTPException(404, "Unknown user.")
    return x_forkcast_user  # type: ignore[return-value]


UserId = Annotated[str, Depends(require_user)]
# A row id in a path: SQLite integers are signed 64-bit, and a bigger one would be a 500.
RowId = Annotated[int, PathParam(ge=1, le=2**63 - 1)]


class ApiGuard:
    """ASGI middleware for /api/*: the access token (when set) and, for calls that change
    something, the Origin a browser sends. New /api routes are covered automatically."""

    def __init__(self, app, access_token: str | None):
        self.app = app
        self.access_token = access_token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/api/"):
            headers = Headers(scope=scope)
            refusal = None
            if (
                self.access_token
                and scope["path"] not in OPEN_API_PATHS
                and not token_ok(headers.get(TOKEN_HEADER), self.access_token)
            ):
                refusal = JSONResponse({"detail": "Missing or wrong access token."}, status_code=401)
            elif (
                scope["method"] not in SAFE_METHODS
                and headers.get("origin") is not None
                and not origin_allowed(headers.get("origin"), headers.get("host"))
            ):
                refusal = JSONResponse({"detail": "Cross-origin request refused."}, status_code=403)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)


class NewUser(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_CHARS)]


class WaterIn(BaseModel):
    ml: int = Field(ge=WATER_ML_MIN, le=WATER_ML_MAX)


class NudgeReply(BaseModel):
    action: Annotated[str, StringConstraints(min_length=1, max_length=40)]


def hello_user(msg: dict, access_token: str | None) -> tuple[str | None, str]:
    """The user id from a valid hello, else None and why (never the id itself)."""
    if msg.get("type") != "hello":
        return None, "the first message was not a hello"
    if not valid_user_id(msg.get("user")):
        return None, "the hello had no valid user id"
    if access_token and not token_ok(msg.get("token"), access_token):
        return None, "the hello had a missing or wrong access token"
    return msg["user"], ""


def json_receiver(ws: WebSocket):
    """ws_receive for the bridge: one JSON object per message, at most 1 MB.

    A message that is not a JSON object comes back as {} (the bridge drops it). A bigger
    one closes the socket with 1009.
    """

    async def receive() -> dict:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code") or 1000)
        data = message.get("text")
        if data is None:
            data = message.get("bytes") or b""
        if len(data) > MAX_WS_MESSAGE_BYTES:
            log.warning("closing live connection: a %d-byte message is over the limit", len(data))
            await ws.close(code=1009)
            raise WebSocketDisconnect(1009)
        try:
            msg = json.loads(data)
        except ValueError:
            return {}
        return msg if isinstance(msg, dict) else {}

    return receive


def create_app(
    settings: Settings,
    clock: Clock | None = None,
    store: Store | None = None,
    observer_factory: ObserverFactory | None = _DEFAULT,  # type: ignore[assignment]
) -> FastAPI:
    """The Forkcast app.

    store: pass one to share it (the caller closes it); otherwise the app opens
        settings.db_path and closes it on shutdown.
    observer_factory: called as observer_factory(user_id, session_id) for each live session;
        what it returns is passed to run_bridge as the session's BridgeObserver. By default
        each session gets forkcast.observer.SessionObserver (guardrails + telemetry); pass
        None for no observer.
    """
    clock = clock or SystemClock()
    owns_store = store is None
    store = store or Store(settings.db_path)
    nutrition = NutritionClient(settings.fdc_api_key, store, clock=clock)
    sessions = InMemorySessionService()
    scheduler = NudgeScheduler(store, clock)
    if observer_factory is _DEFAULT:
        observer_factory = default_observer_factory(clock=clock, store=store, scheduler=scheduler)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        configure_export()  # optional Langfuse export of ADK's spans; off unless asked for
        app.state.nudge_task = asyncio.create_task(scheduler.run(), name="forkcast-nudges")
        try:
            yield
        finally:
            app.state.nudge_task.cancel()
            with suppress(asyncio.CancelledError):
                await app.state.nudge_task
            await nutrition.aclose()
            if owns_store:
                store.close()

    app = FastAPI(title="Forkcast", lifespan=lifespan)
    # For the integrator's endpoints and background tasks.
    app.state.settings = settings
    app.state.clock = clock
    app.state.store = store
    app.state.nutrition = nutrition
    app.state.sessions = sessions
    app.state.scheduler = scheduler
    # user id -> that user's open live WebSockets, so deleting their data can end them
    live_sockets: dict[str, set[WebSocket]] = {}
    app.state.live_sockets = live_sockets
    app.add_middleware(ApiGuard, access_token=settings.access_token)
    # Block DNS rebinding: only answer to known host names. Added last, so it runs first.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.get("/")
    async def index():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "model": settings.live_model}

    @app.exception_handler(UnknownUser)
    async def unknown_user(_request: Request, _exc: UnknownUser):
        # The user passed require_user, then their data was deleted before the write ran.
        return JSONResponse({"detail": "Unknown user."}, status_code=404)

    @app.post("/api/users")
    async def create_user(body: NewUser):
        # A random id, not one derived from the name: it is the user's bearer credential.
        user_id = new_user_id()
        profile = store.create_user(user_id, body.name)
        log.info("new user %s", user_ref(user_id))
        return {"id": user_id, "name": profile["name"]}

    @app.get("/api/today")
    async def today(user: UserId):
        return store.today_summary(user, clock.now().date())

    @app.get("/api/profile")
    async def profile(user: UserId):
        return {"user": user, **store.get_profile(user), "memories": store.memories(user)}

    @app.post("/api/water")
    async def add_water(body: WaterIn, user: UserId):
        now = clock.now()
        water_id = store.add_water(user, now, body.ml)
        return {"id": water_id, "water_ml": store.today_summary(user, now.date())["water_ml"]}

    @app.delete("/api/memories/{memory_id}")
    async def delete_memory(memory_id: RowId, user: UserId):
        if not store.delete_memory(user, memory_id):
            raise HTTPException(404, "No such memory.")
        return {"deleted": True}

    @app.delete("/api/data")
    async def delete_data(user: UserId):
        store.delete_user_data(user)
        log.info("deleted every row for user %s", user_ref(user))
        # End the user's live sessions too: their tools would only be refused from now on.
        for ws in live_sockets.pop(user, set()):
            with suppress(Exception):  # that browser may be gone already
                await ws.close(code=1008)
        return {"deleted": True}

    @app.get("/api/nudges")
    async def nudges(user: UserId):
        return {"nudges": store.pending_nudges(user, clock.now())}

    @app.post("/api/nudges/{nudge_id}/reply")
    async def reply_to_nudge(nudge_id: RowId, body: NudgeReply, user: UserId):
        now = clock.now()
        # An expired nudge is gone: answering it would log water for a moment long past.
        nudge = next((n for n in store.pending_nudges(user, now) if n["id"] == nudge_id), None)
        if nudge is None:
            raise HTTPException(404, "No such nudge.")
        if body.action not in nudge["actions"]:
            raise HTTPException(400, "That is not one of this nudge's actions.")
        if body.action == "log_water":
            store.add_water(user, now, NUDGE_GLASS_ML)
        store.answer_nudge(user, nudge_id, body.action, now)
        return {"ok": True}

    @app.websocket("/ws/live")
    async def live(ws: WebSocket):
        if not origin_allowed(ws.headers.get("origin"), ws.headers.get("host")):
            log.warning("rejected live connection from origin %r", ws.headers.get("origin"))
            await ws.close(code=1008)
            return
        await ws.accept()
        receive = json_receiver(ws)
        try:
            first = await asyncio.wait_for(receive(), HELLO_TIMEOUT_S)
        except TimeoutError:
            log.warning("closing live connection: no hello within %g s", HELLO_TIMEOUT_S)
            await ws.close(code=1008)
            return
        except WebSocketDisconnect:
            return
        user_id, why = hello_user(first, settings.access_token)
        if user_id is None:
            log.warning("closing live connection: %s", why)
            await ws.close(code=1008)
            return
        if not store.has_user(user_id):
            log.warning("closing live connection: unknown user %s", user_ref(user_id))
            await ws.close(code=1008)
            return
        # No await since has_user: a DELETE /api/data from now on finds this socket.
        live_sockets.setdefault(user_id, set()).add(ws)
        try:
            await live_session(ws, receive, user_id, resumed=first.get("resume") is True)
        finally:
            mine = live_sockets.get(user_id, set())
            mine.discard(ws)
            if not mine:
                live_sockets.pop(user_id, None)

    async def live_session(ws: WebSocket, receive, user_id: str, resumed: bool) -> None:
        """The live session of a user who sent a valid hello."""
        if not settings.gemini_api_key:
            await ws.send_json(
                {
                    "type": "error",
                    "message": "GEMINI_API_KEY is not set. Add it to the .env file and restart.",
                }
            )
            await ws.close(code=CLOSE_FAILED)  # reconnecting cannot help
            return

        profile = store.get_profile(user_id)
        loop_guard = LoopGuard()
        budget = BudgetMeter(RunBudget.from_env(), clock)
        tools = make_tools(store, nutrition, clock, user_id, loop_guard=loop_guard, budget=budget)
        agent = build_agent(tools, settings, store, clock, user_id)
        runner = Runner(app_name=APP_NAME, agent=agent, session_service=sessions)
        # ADK keys its session by the fingerprint, so its logs and traces never hold the real id;
        # the tools above are bound to the real one.
        adk_user = user_ref(user_id)
        session = await sessions.create_session(
            app_name=APP_NAME, user_id=adk_user, session_id=uuid.uuid4().hex
        )
        observer = observer_factory(user_id, session.id) if observer_factory else None
        if observer is not None and hasattr(observer, "loop_guard"):
            observer.loop_guard = loop_guard  # it knows where turns begin
            observer.budget = budget
            # A per-step trace for every live session, named by session, never by user; words
            # and tool arguments go in only with FORKCAST_LOG_TRANSCRIPTS=1.
            observer.tracer = Tracer(
                None, run_id=f"live-{session.id}", clock=clock, keep_text=settings.log_transcripts
            )
            observer.log_transcripts = settings.log_transcripts
        log.info("live session %s started for user %s%s", session.id, adk_user, " (resumed)" * resumed)
        close_code = CLOSE_FAILED  # unless run_bridge says the session ended normally
        try:
            close_code = await run_bridge(
                receive,
                ws.send_json,
                runner,
                adk_user,
                session.id,
                make_run_config(),
                log_transcripts=settings.log_transcripts,
                start_cue=session_start_cue(profile, resumed, store.memories(user_id)),
                ready={"type": "ready", "user": user_id, "name": profile["name"], "resumed": resumed},
                observer=observer,
            )
        finally:
            await sessions.delete_session(app_name=APP_NAME, user_id=adk_user, session_id=session.id)
            try:
                await runner.close()
            except Exception:
                log.exception("closing the runner for live session %s failed", session.id)
            log.info("live session %s ended", session.id)
            if (
                ws.application_state == WebSocketState.CONNECTED
                and ws.client_state == WebSocketState.CONNECTED
            ):
                with suppress(Exception):  # the browser may be gone already
                    await ws.close(code=close_code)

    return app
