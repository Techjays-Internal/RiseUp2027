"""Run Forkcast in-process and talk to it through its contract, like the web app does.

`forkcast_server(model)` starts the real FastAPI app with uvicorn on a free loopback port and a
temporary database. `create_user` gets a server-issued user id (`POST /api/users`).
`LiveSession` opens `/ws/live`, sends the `hello` first, and records every server message with
its arrival time; `Turn` is what happened between one user message and the end of the reply.
User ids and the access token are credentials: they go in headers and the hello, never in a URL,
a log line or a report.
"""

import asyncio
import base64
import contextlib
import dataclasses
import json
import logging
import os
import re
import tempfile
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import uvicorn
from websockets.asyncio.client import connect

log = logging.getLogger("evals")

SILENCE_100MS = base64.b64encode(b"\x00\x00" * 1600).decode()  # PCM16 mono 16 kHz


def load_env() -> None:
    """Load the Gemini key from a dotenv file in the working directory (or above)."""
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))


def gemini_key() -> str | None:
    load_env()
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None


def user_slug(text: str) -> str:
    """A string that matches the user-id pattern ^[a-z0-9][a-z0-9-]{0,31}$ (only used as the
    stand-in id for backends that do not issue ids; see create_user)."""
    slug = re.sub(r"[^a-z0-9-]+", "-", text.lower()).strip("-")
    return (slug or "eval")[:32].rstrip("-")


@dataclass
class Server:
    base: str  # http://127.0.0.1:port
    store: object | None
    model: str
    token: str | None = None  # FORKCAST_ACCESS_TOKEN, when one is configured
    # Whether this backend sends `ready` (unknown until the first session; Week 1 never did).
    sends_ready: bool | None = None

    @property
    def origin(self) -> str:
        return self.base

    @property
    def ws_url(self) -> str:
        return self.base.replace("http://", "ws://") + "/ws/live"

    def headers(self, user: str | None = None) -> dict:
        h = {}
        if self.token:
            h["X-Forkcast-Token"] = self.token
        if user:
            h["X-Forkcast-User"] = user
        return h


def _settings(model: str, db_path: str):
    from forkcast.config import Settings, load_settings

    settings = load_settings()
    names = {f.name for f in dataclasses.fields(Settings)}
    overrides = {"live_model": model, "db_path": db_path, "log_transcripts": False}
    return dataclasses.replace(settings, **{k: v for k, v in overrides.items() if k in names})


async def _warm_nutrition_cache(store) -> int:
    """Fill the nutrition cache with the matches the recorded FDC searches give, so live runs
    spend fewer FoodData Central requests (the production cache is warm in steady state too)."""
    from evals.paths import FDC_FIXTURES, read_json
    from forkcast.nutrition import NutritionClient

    searches = read_json(FDC_FIXTURES)["searches"]
    warmed = 0
    for query, entry in searches.items():
        foods = entry["foods"]

        def answer(_req, foods=foods):
            return httpx.Response(200, json={"foods": foods})

        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
            try:
                res = await NutritionClient("EVAL", store, http=http).lookup(query, 100, 100)
            except Exception as e:  # an incompatible store or client: run without a warm cache
                log.info("could not warm the nutrition cache: %s", e)
                return warmed
            warmed += res.get("source") == "fooddata_central"
    return warmed


@contextlib.asynccontextmanager
async def forkcast_server(model: str, warm_cache: bool = True) -> AsyncIterator[Server]:
    from forkcast.server import create_app
    from forkcast.store import Store

    with tempfile.TemporaryDirectory(prefix="forkcast-eval-") as tmp:
        db_path = str(Path(tmp) / "forkcast.db")
        settings = _settings(model, db_path)
        store = Store(db_path)  # shared with the app, so the cache can be warmed; closed below
        app = create_app(settings, store=store)
        if warm_cache:
            await _warm_nutrition_cache(store)

        config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on")
        config.timeout_graceful_shutdown = 5
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve(), name="forkcast-eval-server")
        try:
            async with asyncio.timeout(20):
                while not server.started:
                    if task.done():
                        task.result()  # raises the startup error
                        raise RuntimeError("the Forkcast server stopped during startup")
                    await asyncio.sleep(0.05)
            port = server.servers[0].sockets[0].getsockname()[1]
            token = getattr(settings, "access_token", None)
            yield Server(base=f"http://127.0.0.1:{port}", store=store, model=model, token=token)
        finally:
            server.should_exit = True
            with contextlib.suppress(Exception):
                await asyncio.wait_for(task, timeout=15)
            close = getattr(store, "close", None) or store.conn.close
            close()


async def create_user(server: Server, name: str) -> str:
    """A new user, issued by the server (`POST /api/users`), as the web app creates one.

    A backend that does not issue ids (Week 1: no /api/users, and it ignores the id) gets a
    stand-in made from the name, so the harness still runs against it."""
    async with httpx.AsyncClient(timeout=10) as http:
        resp = await http.post(server.base + "/api/users", json={"name": name}, headers=server.headers())
    if resp.status_code in (404, 405):
        return user_slug(f"eval-{name}")
    resp.raise_for_status()
    return resp.json()["id"]


@dataclass
class Turn:
    user: str | None  # None for the opening (the agent speaks first) or a camera run
    sent_at: float
    events: list[tuple[float, dict]] = field(default_factory=list)
    completed: bool = False
    timed_out: bool = False
    repeats_dropped: int = 0

    def of(self, kind: str) -> list[dict]:
        return [m for _, m in self.events if m.get("type") == kind]

    @property
    def tool_calls(self) -> list[dict]:
        return self.of("tool_call")

    @property
    def tool_results(self) -> list[dict]:
        return self.of("tool")

    @property
    def tool_names(self) -> list[str]:
        return [m.get("name") for m in self.tool_calls]

    @property
    def errors(self) -> list[str]:
        return [m.get("message", "") for m in self.of("error")]

    def _has_partials(self) -> bool:
        return any(m.get("role") == "agent" and not m.get("final") for m in self.of("transcript"))

    def timeline(self) -> list[tuple[str, object]]:
        """What happened, in order: ("say", text), ("call", tool_call msg), ("result", tool msg).

        Partial agent transcripts are deltas, so they give the timing of what was said; when a
        backend sends only finals, the finals are used instead. Sometimes the whole utterance
        so far arrives again as one more partial just before its final (seen with tool calls);
        the web app never shows it (a final replaces the partials) and it was spoken once, so
        such a repeat is dropped (and counted in `repeats_dropped`)."""
        partials = self._has_partials()
        out: list[tuple[str, object]] = []
        said = ""  # partials since the last final
        self.repeats_dropped = 0
        for _, m in self.events:
            kind = m.get("type")
            if kind == "tool_call":
                out.append(("call", m))
            elif kind == "tool":
                out.append(("result", m))
            elif kind == "transcript" and m.get("role") == "agent":
                text = str(m.get("text", ""))
                if not partials:
                    out.append(("say", " " + text))
                elif m.get("final"):
                    said = ""
                elif len(text.strip()) >= 20 and text.strip() in said:
                    self.repeats_dropped += 1
                else:
                    said += text
                    out.append(("say", text))
        return out

    @property
    def agent_text(self) -> str:
        finals = [
            m.get("text", "") for m in self.of("transcript") if m.get("role") == "agent" and m.get("final")
        ]
        if finals:
            return " ".join(t.strip() for t in finals if t.strip())
        return "".join(str(x) for k, x in self.timeline() if k == "say").strip()

    def segments(self) -> list[str]:
        """The agent's words split at tool calls: one entry per spoken reply."""
        out, cur = [], ""
        for kind, x in self.timeline():
            if kind == "call":
                out.append(cur)
                cur = ""
            elif kind == "say":
                cur += str(x)
        out.append(cur)
        return [s.strip() for s in out if s.strip()]

    def first(self, kind: str, name: str | None = None) -> float | None:
        for t, m in self.events:
            if m.get("type") == kind and (name is None or m.get("name") == name):
                return round(t - self.sent_at, 2)
        return None

    def to_dict(self) -> dict:
        return {
            "user": self.user,
            "agent": self.agent_text,
            "segments": self.segments(),
            "tool_calls": [{"name": m.get("name"), "args": m.get("args")} for m in self.tool_calls],
            "tool_results": [
                {"name": m.get("name"), "response": m.get("response")} for m in self.tool_results
            ],
            "errors": self.errors,
            "completed": self.completed,
            "timed_out": self.timed_out,
            "first_audio_s": self.first("audio"),
            "audio_chunks": len(self.of("audio")),
            "repeats_dropped": self.repeats_dropped,
        }


class LiveSession:
    """One WebSocket connection to /ws/live, recording every server message."""

    def __init__(self, server: Server, user: str, resume: bool = False):
        self.server = server
        self.user = user
        self.resume = resume
        self.events: list[tuple[float, dict]] = []
        self.ready: dict | None = None
        self.closed: str | None = None
        self._new = asyncio.Event()
        self._ws = None
        self._reader: asyncio.Task | None = None

    async def __aenter__(self) -> "LiveSession":
        self._ws = await connect(
            self.server.ws_url, origin=self.server.origin, max_size=None, open_timeout=15
        )
        # The hello must be the first message (within 5 s); it carries the id and the token.
        await self.send(
            {"type": "hello", "user": self.user, "token": self.server.token, "resume": self.resume}
        )
        self._reader = asyncio.create_task(self._read(), name="eval-reader")
        return self

    async def __aexit__(self, *exc) -> None:
        with contextlib.suppress(Exception):
            await self._ws.close()
        if self._reader:
            self._reader.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._reader

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if msg.get("type") == "ready" and self.ready is None:
                    self.ready = msg
                self.events.append((time.monotonic(), msg))
                self._new.set()
        except Exception as e:
            self.closed = f"{type(e).__name__}: {e}"
        else:
            self.closed = "closed"
        finally:
            self._new.set()

    async def send(self, msg: dict) -> None:
        await self._ws.send(json.dumps(msg))

    async def wait_for_message(self, max_s: float) -> None:
        self._new.clear()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._new.wait(), max_s)

    async def wait_ready(self, max_s: float = 10) -> bool:
        """Wait for the `ready` message; older backends never send one, so after the first
        session without it only wait briefly."""
        if self.server.sends_ready is False:
            max_s = min(max_s, 1.0)
        deadline = time.monotonic() + max_s
        while self.ready is None and self.closed is None and time.monotonic() < deadline:
            await self.wait_for_message(deadline - time.monotonic())
        if self.server.sends_ready is None:
            self.server.sends_ready = self.ready is not None
        return self.ready is not None

    async def collect(
        self,
        turn: Turn,
        start: int,
        max_s: float = 60,
        quiet: float = 2.5,
        idle: float | None = None,
    ) -> Turn:
        """Collect messages from index `start` until the agent's reply is over.

        Over means: a turn_complete after the last tool result, no tool call still waiting for
        its result, and `quiet` seconds without a message. With `idle`, give up early when
        nothing at all arrives for that long (the agent chose not to speak)."""
        deadline = time.monotonic() + max_s
        while True:
            turn.events = [e for e in self.events[start:] if e[1].get("type") != "ready"]
            now = time.monotonic()
            last_t = turn.events[-1][0] if turn.events else turn.sent_at
            calls = len(turn.tool_calls)
            results = len(turn.tool_results)
            last_result = max(
                (i for i, (_, m) in enumerate(turn.events) if m.get("type") == "tool"), default=-1
            )
            done_after = any(
                m.get("type") in ("turn_complete", "interrupted") and i > last_result
                for i, (_, m) in enumerate(turn.events)
            )
            if done_after and calls <= results and now - last_t >= quiet:
                turn.completed = True
                return turn
            if self.closed is not None and now - last_t >= 0.5:
                return turn
            if turn.errors and now - last_t >= quiet:
                return turn
            if idle is not None and not turn.events and now - turn.sent_at >= idle:
                return turn
            if now >= deadline:
                turn.timed_out = True
                return turn
            await self.wait_for_message(min(0.5, max(0.05, deadline - now)))

    async def say(self, text: str, **kw) -> Turn:
        start = len(self.events)
        turn = Turn(user=text, sent_at=time.monotonic())
        await self.send({"type": "text", "text": text})
        return await self.collect(turn, start, **kw)

    async def opening(self, idle: float | None = None, **kw) -> Turn:
        """Whatever the agent says on its own right after connecting, before the first scripted
        line. A backend that sent `ready` always speaks first, so wait longer for it to start."""
        if idle is None:
            idle = 20 if self.ready is not None else 6
        turn = Turn(user=None, sent_at=time.monotonic())
        return await self.collect(turn, 0, idle=idle, **kw)
