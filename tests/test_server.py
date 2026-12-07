import asyncio
import re
import sqlite3
import threading
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import forkcast.server as server_module
from forkcast.agent import session_start_cue
from forkcast.clock import FakeClock
from forkcast.config import Settings
from forkcast.server import MAX_WS_MESSAGE_BYTES, create_app, user_ref
from forkcast.store import Store

# Only server-issued ids are accepted, and only for users that exist.
U = "u-000000000000000000000001"
ASHA = "u-0000000000000000000000a5"
SAM = "u-00000000000000000000005a"
ZOE = "u-0000000000000000000000ee"  # well-formed, but never issued
BASE_USERS = sorted([U, ASHA, SAM])
TOKEN = "s3cret-token"
ORIGIN = {"origin": "http://testserver"}
NOW = datetime(2026, 12, 5, 13, 0, tzinfo=UTC)


def as_user(user=U, **extra) -> dict:
    return {"X-Forkcast-User": user, **extra}


def hello(user=U, token=None, resume=False) -> dict:
    return {"type": "hello", "user": user, "token": token, "resume": resume}


@pytest.fixture
def store():
    s = Store(":memory:")
    for user in BASE_USERS:
        s.create_user(user, None)
    s.add_meal(
        U,
        datetime(2026, 12, 5, 12, 40, tzinfo=UTC),
        datetime(2026, 12, 5, 12, 41, tzinfo=UTC),
        "lunch",
        "live",
        [{"food": "chicken biryani", "grams": 300, "kcal_low": 460, "kcal_high": 620}],
    )
    yield s
    s.close()


def settings(key="k", token=None, **kw):
    return Settings(
        gemini_api_key=key,
        allowed_hosts=("localhost", "127.0.0.1", "testserver"),
        access_token=token,
        **kw,
    )


@pytest.fixture
def make_client(store):
    def make(key="k", token=None, observer_factory=None):
        app = create_app(
            settings(key, token), clock=FakeClock(NOW), store=store, observer_factory=observer_factory
        )
        return TestClient(app)

    return make


@pytest.fixture
def client(make_client):
    return make_client()


class FakeBridge:
    """Stands in for live.run_bridge: records how the server set the session up."""

    def __init__(self, script=None):
        self.calls = []
        self.script = script

    async def __call__(self, ws_receive, ws_send, runner, user_id, session_id, run_config, **kwargs):
        self.calls.append({"runner": runner, "user_id": user_id, "session_id": session_id, **kwargs})
        if kwargs.get("ready"):
            await ws_send(kwargs["ready"])
        if self.script:
            with suppress(WebSocketDisconnect):  # like run_bridge: the browser left, the session ends
                await self.script(ws_receive, ws_send, runner)
        return 1000  # like run_bridge after a normal end


@pytest.fixture
def bridge(monkeypatch):
    fake = FakeBridge()
    monkeypatch.setattr(server_module, "run_bridge", fake)
    return fake


@contextmanager
def live(client, first: dict | str | None, headers=ORIGIN):
    """Open /ws/live and send `first` (the hello) unless it is None."""
    with client.websocket_connect("/ws/live", headers=headers) as ws:
        if isinstance(first, dict):
            ws.send_json(first)
        elif isinstance(first, str):
            ws.send_text(first)
        yield ws


def close_code(ws) -> int:
    with pytest.raises(WebSocketDisconnect) as exc:
        ws.receive_json()
    return exc.value.code


def close_code_soon(ws, seconds=5.0) -> int | None:
    """close_code, or None (instead of hanging) when the server leaves the socket open."""
    codes = []
    reader = threading.Thread(target=lambda: codes.append(close_code(ws)), daemon=True)
    reader.start()
    reader.join(seconds)
    return codes[0] if codes else None


# --- hosts and origins ---------------------------------------------------------


def test_untrusted_host_is_rejected(client):
    resp = client.get("/api/today", headers=as_user(host="evil.example"))
    assert resp.status_code == 400


@pytest.mark.parametrize(
    "headers", [{"origin": "http://evil.example"}, {"origin": "http://testserver:3000"}, {}]
)
def test_ws_rejects_a_foreign_or_missing_origin(client, bridge, headers):
    with pytest.raises(WebSocketDisconnect) as exc, live(client, None, headers=headers) as ws:
        ws.receive_json()
    assert exc.value.code == 1008
    assert bridge.calls == []


def test_unsafe_rest_calls_from_another_origin_are_refused(client, store):
    evil = {"origin": "http://evil.example"}
    assert client.post("/api/water", json={"ml": 250}, headers=as_user(**evil)).status_code == 403
    assert client.delete("/api/data", headers=as_user(**evil)).status_code == 403
    assert client.post("/api/users", json={"name": "Asha"}, headers=evil).status_code == 403
    assert store.today_summary(U, NOW.date())["water_ml"] == 0
    assert client.post("/api/water", json={"ml": 250}, headers=as_user(**ORIGIN)).status_code == 200


# --- users ---------------------------------------------------------------------------


def rest_calls(client, headers):
    return [
        client.get("/api/today", headers=headers),
        client.get("/api/profile", headers=headers),
        client.post("/api/water", json={"ml": 250}, headers=headers),
        client.delete("/api/memories/1", headers=headers),
        client.delete("/api/data", headers=headers),
    ]


@pytest.mark.parametrize("user", [None, "", "Asha", "-asha", "asha!", "a" * 33, "asha sen"])
def test_rest_needs_a_valid_user_header(client, user):
    headers = {} if user is None else as_user(user)
    for resp in rest_calls(client, headers):
        assert resp.status_code == 400, resp.request.url


def test_the_user_no_longer_rides_in_the_url(client):
    # URLs end up in access logs, and a user id is a bearer secret.
    assert client.get("/api/today", params={"user": U}).status_code == 400


@pytest.mark.parametrize("user", ["demo-user", "asha", "u-123", "U-000000000000000000000001"])
def test_ids_the_server_did_not_issue_are_refused(client, user):
    # A self-chosen or guessable id would let anyone read someone else's log.
    assert client.get("/api/today", headers=as_user(user)).status_code == 400


def test_unknown_users_are_refused(client):
    assert client.get("/api/today", headers=as_user(ZOE)).status_code == 404
    assert client.post("/api/water", json={"ml": 250}, headers=as_user(ZOE)).status_code == 404


def test_create_user_returns_a_random_bearer_id(client, store):
    first = client.post("/api/users", json={"name": "  Asha Sen  "})
    second = client.post("/api/users", json={"name": "Asha Sen"})
    assert first.status_code == 200
    body = first.json()
    assert body["name"] == "Asha Sen"
    assert re.fullmatch(r"u-[0-9a-f]{24}", body["id"])
    assert second.json()["id"] != body["id"]  # same name, different user: the id is not derived from it
    assert store.get_profile(body["id"])["name"] == "Asha Sen"
    assert body["id"] in store.known_users()
    # the new id works everywhere a user id does
    assert client.get("/api/profile", headers=as_user(body["id"])).json()["name"] == "Asha Sen"


@pytest.mark.parametrize("body", [{}, {"name": ""}, {"name": "   "}, {"name": "x" * 61}, {"name": 7}])
def test_create_user_needs_a_name(client, store, body):
    assert client.post("/api/users", json=body).status_code == 422
    assert store.known_users() == BASE_USERS


def test_a_sixty_character_name_is_fine(client):
    assert client.post("/api/users", json={"name": "x" * 60}).json()["name"] == "x" * 60


# --- access token ------------------------------------------------------------------


def test_without_a_token_configured_no_token_is_needed(client):
    assert client.get("/api/today", headers=as_user()).status_code == 200


@pytest.mark.parametrize("token", [None, "wrong", ""])
def test_rest_needs_the_access_token_when_one_is_set(make_client, token):
    client = make_client(token=TOKEN)
    headers = as_user() if token is None else as_user(**{"X-Forkcast-Token": token})
    for resp in [
        *rest_calls(client, headers),
        client.post("/api/users", json={"name": "Asha"}, headers=headers),
    ]:
        assert resp.status_code == 401, resp.request.url


def test_rest_with_the_right_token(make_client):
    client = make_client(token=TOKEN)
    for resp in rest_calls(client, as_user(**{"X-Forkcast-Token": TOKEN}))[:3]:
        assert resp.status_code == 200
    ok = client.post("/api/users", json={"name": "Asha"}, headers={"X-Forkcast-Token": TOKEN})
    assert ok.status_code == 200


def test_the_page_static_files_and_health_load_without_a_token(make_client):
    # The browser cannot send headers when it loads the page.
    client = make_client(token=TOKEN)
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("token", [None, "wrong", "", 12345])
def test_ws_needs_the_access_token_in_the_hello_when_one_is_set(make_client, bridge, token):
    client = make_client(token=TOKEN)
    with live(client, hello(token=token)) as ws:
        assert close_code(ws) == 1008
    assert bridge.calls == []


def test_ws_with_the_right_token(make_client, bridge):
    client = make_client(token=TOKEN)
    with live(client, hello(token=TOKEN)) as ws:
        assert ws.receive_json()["type"] == "ready"


# --- REST ------------------------------------------------------------------------------


def test_index_served(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Forkcast" in resp.text


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok", "model": "gemini-4-live"}


def test_today_endpoint(client):
    resp = client.get("/api/today", headers=as_user())
    assert resp.status_code == 200
    body = resp.json()
    assert body["date"] == "2026-12-05"
    assert body["kcal_low"] == 460
    assert body["water_ml"] == 0
    assert body["water_goal_ml"] == 2000
    meal = body["meals"][0]
    assert {"id", "label", "eaten_at", "kcal_low", "kcal_high", "confidence", "items"} <= set(meal)
    assert meal["items"][0]["food"] == "chicken biryani"


def test_today_is_per_user(client):
    body = client.get("/api/today", headers=as_user(SAM)).json()
    assert body["meals"] == []
    assert body["kcal_low"] == 0


def test_profile_endpoint(client, store):
    store.update_profile(U, name="Asha", allergies="peanuts")
    memory_id = store.add_memory(U, "preference", "Takes chai with no sugar.", NOW)
    assert client.get("/api/profile", headers=as_user()).json() == {
        "user": U,
        "name": "Asha",
        "water_goal_ml": 2000,
        "wake_time": "07:00",
        "sleep_time": "23:00",
        "diet": None,
        "allergies": "peanuts",
        "memories": [
            {
                "id": memory_id,
                "kind": "preference",
                "text": "Takes chai with no sugar.",
                "created_at": NOW.isoformat(),
            }
        ],
    }


def test_post_water_returns_todays_total(client, store):
    first = client.post("/api/water", json={"ml": 250}, headers=as_user())
    second = client.post("/api/water", json={"ml": 500}, headers=as_user())
    assert first.status_code == 200
    assert second.json()["water_ml"] == 750
    assert isinstance(second.json()["id"], int) and second.json()["id"] != first.json()["id"]
    assert store.today_summary(U, NOW.date())["water_ml"] == 750


@pytest.mark.parametrize("body", [{"ml": 49}, {"ml": 2001}, {"ml": "a glass"}, {}, {"ml": 250.5}])
def test_post_water_refuses_bad_amounts(client, store, body):
    resp = client.post("/api/water", json=body, headers=as_user())
    assert resp.status_code == 422
    assert store.today_summary(U, NOW.date())["water_ml"] == 0


def test_delete_memory(client, store):
    memory_id = store.add_memory(U, "fact", "Likes mangoes.", NOW)
    assert client.delete(f"/api/memories/{memory_id}", headers=as_user(SAM)).status_code == 404
    assert len(store.memories(U)) == 1
    resp = client.delete(f"/api/memories/{memory_id}", headers=as_user())
    assert resp.status_code == 200
    assert resp.json() == {"deleted": True}
    assert store.memories(U) == []
    assert client.delete(f"/api/memories/{memory_id}", headers=as_user()).status_code == 404


def test_a_write_for_a_user_deleted_mid_request_is_a_404(client, store, monkeypatch):
    # The user passed the check, then their data was deleted before the write ran.
    monkeypatch.setattr(store, "has_user", lambda user_id: True)
    store.delete_user_data(U)
    resp = client.post("/api/water", json={"ml": 250}, headers=as_user())
    assert resp.status_code == 404
    assert U not in store.known_users()


@pytest.mark.parametrize("bad_id", [0, -1, 2**63, 10**30])
def test_ids_outside_sqlites_range_are_a_422_not_a_crash(client, store, bad_id):
    assert client.delete(f"/api/memories/{bad_id}", headers=as_user()).status_code == 422
    reply = client.post(f"/api/nudges/{bad_id}/reply", json={"action": "dismiss"}, headers=as_user())
    assert reply.status_code == 422


def test_the_largest_sqlite_id_is_just_not_found(client):
    biggest = 2**63 - 1
    assert client.delete(f"/api/memories/{biggest}", headers=as_user()).status_code == 404
    reply = client.post(f"/api/nudges/{biggest}/reply", json={"action": "dismiss"}, headers=as_user())
    assert reply.status_code == 404


def test_delete_all_my_data(client, store):
    store.update_profile(U, name="Asha")
    dal = [{"food": "dal", "grams": 200, "kcal_low": 1, "kcal_high": 2}]
    store.add_meal(SAM, NOW, NOW, "lunch", "live", dal)
    resp = client.delete("/api/data", headers=as_user())
    assert resp.json() == {"deleted": True}
    assert store.meals_on(U, NOW.date()) == []
    assert U not in store.known_users()
    assert len(store.meals_on(SAM, NOW.date())) == 1


# --- the live session: hello ------------------------------------------------------------


@pytest.mark.parametrize(
    "first",
    [
        hello(user="Asha"),
        hello(user=""),
        {"type": "hello"},
        {"type": "audio", "data": ""},
        "not json",
        "[1, 2]",
    ],
)
def test_ws_needs_a_valid_hello_first(client, bridge, store, first):
    with live(client, first) as ws:
        assert close_code(ws) == 1008
    assert bridge.calls == []
    assert store.known_users() == BASE_USERS


def test_ws_without_a_hello_in_time_is_closed(client, bridge, monkeypatch, caplog):
    monkeypatch.setattr(server_module, "HELLO_TIMEOUT_S", 0.05)
    with live(client, None) as ws:
        assert close_code(ws) == 1008
    assert bridge.calls == []
    assert "no hello within" in caplog.text


def test_live_without_key_reports_error(make_client, bridge):
    client = make_client(key=None)
    with live(client, hello()) as ws:
        msg = ws.receive_json()
        assert close_code(ws) == 1011  # retrying cannot help: the browser must not reconnect
    assert msg["type"] == "error"
    assert "GEMINI_API_KEY" in msg["message"]
    assert bridge.calls == []


class FailingRunner:
    """Stands in for ADK's Runner when the model can't be reached (bad key, 429, unknown model)."""

    def __init__(self, **kwargs):
        self.agent = kwargs["agent"]

    async def run_live(self, **kwargs):
        raise RuntimeError("401 API key not valid")
        yield  # pragma: no cover

    async def close(self):
        pass


def test_a_failing_model_closes_the_live_socket_with_1011(client, monkeypatch, caplog):
    # ready, then a generic error, then 1011 (not 1000, which the browser reconnects on).
    monkeypatch.setattr(server_module, "Runner", FailingRunner)
    with live(client, hello(ASHA)) as ws:
        assert ws.receive_json()["type"] == "ready"
        error = ws.receive_json()
        assert close_code(ws) == 1011
    assert error["type"] == "error"
    assert "API key" not in error["message"]
    assert "401 API key not valid" in caplog.text


# --- the live session ---------------------------------------------------------------


def test_session_starts_with_ready_and_a_start_cue(client, bridge, store):
    store.update_profile(ASHA, name="Asha")
    with live(client, hello(ASHA)) as ws:
        assert ws.receive_json() == {"type": "ready", "user": ASHA, "name": "Asha", "resumed": False}
        assert close_code(ws) == 1000  # closed once the session is over
    [call] = bridge.calls
    # ADK (and so its logs and traces) only ever sees the fingerprint; the tools get the real id
    assert call["user_id"] == user_ref(ASHA)
    assert call["start_cue"] == session_start_cue(store.get_profile(ASHA), resumed=False)


def test_resumed_session(client, bridge, store):
    with live(client, hello(ASHA, resume=True)) as ws:
        assert ws.receive_json() == {"type": "ready", "user": ASHA, "name": None, "resumed": True}
    assert bridge.calls[0]["start_cue"] == session_start_cue(store.get_profile(ASHA), resumed=True)


def test_the_hello_is_not_passed_on_to_the_model(client, bridge):
    seen = []

    async def read(ws_receive, ws_send, runner):
        seen.append(await ws_receive())

    bridge.script = read
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "text": "hi"})
    assert seen == [{"type": "text", "text": "hi"}]


def test_a_hello_from_an_unknown_user_is_refused(client, bridge, store):
    # Users come only from POST /api/users; a hello never creates one.
    with live(client, hello(ZOE)) as ws:
        assert close_code(ws) == 1008
    assert bridge.calls == []
    assert ZOE not in store.known_users()


def test_each_session_gets_its_own_runner_and_tools_for_its_user(client, bridge, store):
    async def log_a_glass(ws_receive, ws_send, runner):
        [tool] = [t for t in runner.agent.tools if t.name == "log_water"]
        await tool.func(250)

    bridge.script = log_a_glass
    for user in (ASHA, SAM, ASHA):
        with live(client, hello(user)) as ws:
            ws.receive_json()
    runners = [c["runner"] for c in bridge.calls]
    assert len({id(r) for r in runners}) == 3
    assert len({c["session_id"] for c in bridge.calls}) == 3
    assert store.today_summary(ASHA, NOW.date())["water_ml"] == 500
    assert store.today_summary(SAM, NOW.date())["water_ml"] == 250


def test_the_adk_session_is_deleted_when_the_live_session_ends(client, bridge):
    sessions = client.app.state.sessions
    during = []

    async def look(ws_receive, ws_send, runner):
        call = bridge.calls[-1]
        key = {"app_name": "forkcast", "user_id": call["user_id"], "session_id": call["session_id"]}
        during.append(await sessions.get_session(**key))

    bridge.script = look
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
    call = bridge.calls[0]
    assert during[0] is not None  # it existed while the session ran
    key = {"app_name": "forkcast", "user_id": call["user_id"], "session_id": call["session_id"]}
    assert asyncio.run(sessions.get_session(**key)) is None


def test_observer_factory_gets_one_observer_per_session(make_client, bridge):
    made = []

    def factory(user_id, session_id):
        made.append((user_id, session_id))
        return f"observer {len(made)}"

    client = make_client(observer_factory=factory)
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
    assert made == [(ASHA, bridge.calls[0]["session_id"])]
    assert bridge.calls[0]["observer"] == "observer 1"


def test_messages_over_1_mb_close_the_session(client, bridge):
    seen = []

    async def read(ws_receive, ws_send, runner):
        seen.append(await ws_receive())
        seen.append(await ws_receive())  # the one that is too big
        seen.append("not reached")

    bridge.script = read
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "text": "hi"})
        ws.send_text('{"type": "text", "text": "' + "x" * MAX_WS_MESSAGE_BYTES + '"}')
        assert close_code(ws) == 1009
    assert seen == [{"type": "text", "text": "hi"}]


def test_messages_that_are_not_json_objects_are_passed_on_as_empty(client, bridge):
    seen = []

    async def read(ws_receive, ws_send, runner):
        seen.append(await ws_receive())
        seen.append(await ws_receive())

    bridge.script = read
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
        ws.send_text("not json")
        ws.send_text("[1, 2]")
    assert seen == [{}, {}]


def test_logs_show_a_fingerprint_of_the_user_id_never_the_id(client, bridge, caplog):
    # A user id is a bearer secret: anyone who has it can read and delete that user's data.
    caplog.set_level("DEBUG")
    user = client.post("/api/users", json={"name": "Asha"}).json()["id"]
    with live(client, hello(user)) as ws:
        ws.receive_json()
    with live(client, hello("Not-A-Valid-Id")) as ws:
        close_code(ws)
    client.get("/api/today", headers=as_user("Not-A-Valid-Id"))
    assert user not in caplog.text
    assert "Not-A-Valid-Id" not in caplog.text
    assert user_ref(user) in caplog.text
    assert re.fullmatch(r"[0-9a-f]{8}", user_ref(user))
    assert user_ref(user) != user_ref("demo-user")


def test_deleting_my_data_closes_my_open_live_sessions(make_client, bridge):
    # A session left running would keep the user's tools (and nudges) alive after the delete.
    async def wait_for_the_browser(ws_receive, ws_send, runner):
        while True:
            await ws_receive()

    bridge.script = wait_for_the_browser
    # As a context manager the client runs the sockets and the REST call on one event loop.
    with make_client() as client, live(client, hello(ASHA)) as mine, live(client, hello(SAM)) as theirs:
        assert mine.receive_json()["type"] == "ready"
        assert theirs.receive_json()["type"] == "ready"
        assert client.delete("/api/data", headers=as_user(ASHA)).json() == {"deleted": True}
        assert close_code_soon(mine) == 1008
        assert client.app.state.live_sockets.keys() == {SAM}  # someone else's session runs on
    assert client.app.state.live_sockets == {}


# --- lifecycle ------------------------------------------------------------------------


def test_shutdown_closes_the_store_and_the_nutrition_client(tmp_path):
    app = create_app(settings(db_path=str(tmp_path / "forkcast.db")), clock=FakeClock(NOW))
    with TestClient(app) as client:
        user = client.post("/api/users", json={"name": "Asha"}).json()["id"]
        assert client.get("/api/today", headers=as_user(user)).status_code == 200
    assert app.state.nutrition.http.is_closed
    with pytest.raises(sqlite3.ProgrammingError):
        app.state.store.known_users()


def test_shutdown_leaves_a_store_it_was_given_open(store):
    app = create_app(settings(), clock=FakeClock(NOW), store=store)
    with TestClient(app):
        pass
    assert store.known_users() == BASE_USERS


# --- nudges ----------------------------------------------------------------------------


def queue_water_nudge(store, user=U) -> int:
    return store.add_nudge(
        user, "water", "water:2026-12-05:12", "Time for a glass?", ["log_water", "dismiss"], NOW
    )


def test_pending_nudges_are_listed_per_user(client, store):
    nudge_id = queue_water_nudge(store)
    [n] = client.get("/api/nudges", headers=as_user()).json()["nudges"]
    assert (n["id"], n["kind"], n["actions"]) == (nudge_id, "water", ["log_water", "dismiss"])
    assert client.get("/api/nudges", headers=as_user(SAM)).json() == {"nudges": []}


def test_log_water_reply_logs_a_glass_and_answers_the_nudge(client, store):
    nudge_id = queue_water_nudge(store)
    resp = client.post(f"/api/nudges/{nudge_id}/reply", json={"action": "log_water"}, headers=as_user())
    assert resp.json() == {"ok": True}
    assert store.today_summary(U, NOW.date())["water_ml"] == 250
    assert store.pending_nudges(U, NOW) == []


def test_a_reply_must_be_one_of_the_nudges_actions(client, store):
    nudge_id = queue_water_nudge(store)
    resp = client.post(f"/api/nudges/{nudge_id}/reply", json={"action": "fine"}, headers=as_user())
    assert resp.status_code == 400
    assert len(store.pending_nudges(U, NOW)) == 1


def test_someone_elses_nudge_cannot_be_answered(client, store):
    nudge_id = queue_water_nudge(store)
    resp = client.post(f"/api/nudges/{nudge_id}/reply", json={"action": "dismiss"}, headers=as_user(SAM))
    assert resp.status_code == 404
    assert len(store.pending_nudges(U, NOW)) == 1


def test_a_nudge_older_than_three_hours_is_gone(client, store):
    stale = NOW - timedelta(hours=3, minutes=1)
    nudge_id = store.add_nudge(U, "water", "water:2026-12-05:09", "Glass?", ["log_water", "dismiss"], stale)
    assert client.get("/api/nudges", headers=as_user()).json() == {"nudges": []}
    resp = client.post(f"/api/nudges/{nudge_id}/reply", json={"action": "log_water"}, headers=as_user())
    assert resp.status_code == 404
    assert store.today_summary(U, NOW.date())["water_ml"] == 0


def test_the_nudge_scheduler_runs_while_the_app_runs(store):
    app = create_app(settings(), clock=FakeClock(NOW), store=store)
    with TestClient(app):
        task = app.state.nudge_task
        assert not task.done()
    assert task.cancelled() or task.done()


def test_live_sessions_get_the_guardrail_and_telemetry_observer_by_default(store, bridge):
    from forkcast.observer import SessionObserver

    client = TestClient(create_app(settings(), clock=FakeClock(NOW), store=store))
    with live(client, hello()) as ws:
        ws.receive_json()
    assert isinstance(bridge.calls[0]["observer"], SessionObserver)


def test_each_live_session_gets_its_guards_and_a_per_step_trace(make_client, bridge, monkeypatch, tmp_path):
    from types import SimpleNamespace

    from forkcast import trace as trace_module

    monkeypatch.setattr(trace_module, "TRACE_DIR", str(tmp_path))
    made = []

    def factory(user_id, session_id):
        obs = SimpleNamespace(loop_guard=None, budget=None, tracer=None, log_transcripts=None)
        made.append(obs)
        return obs

    client = make_client(observer_factory=factory)
    with live(client, hello(ASHA)) as ws:
        ws.receive_json()
    (obs,) = made
    assert obs.loop_guard is not None and obs.budget is not None
    assert obs.tracer is not None and obs.log_transcripts is False
    session_id = bridge.calls[0]["session_id"]
    assert obs.tracer.run_id == f"live-{session_id}" and ASHA not in obs.tracer.display


def test_the_server_turns_on_optional_trace_export_once_at_startup(store, monkeypatch):
    calls = []
    monkeypatch.setattr(server_module, "configure_export", lambda: calls.append(1))
    app = create_app(settings(), clock=FakeClock(NOW), store=store)
    with TestClient(app):
        pass
    assert calls == [1]
