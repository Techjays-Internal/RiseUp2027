import asyncio
import base64

import pytest
from fastapi import WebSocketDisconnect
from google.adk.events import Event
from google.genai import types

from forkcast.agent import camera_cue
from forkcast.live import (
    BridgeObserver,
    MicMeter,
    event_to_messages,
    make_run_config,
    run_bridge,
    to_live_request,
)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def test_audio_message_becomes_pcm_blob():
    kind, blob = to_live_request({"type": "audio", "data": b64(b"\x01\x02\x03\x04")})
    assert kind == "realtime"
    assert blob.mime_type == "audio/pcm;rate=16000"
    assert blob.data == b"\x01\x02\x03\x04"


def test_image_message_becomes_jpeg_blob():
    kind, blob = to_live_request({"type": "image", "data": b64(b"\xff\xd8jpeg")})
    assert kind == "realtime"
    assert blob.mime_type == "image/jpeg"
    assert blob.data == b"\xff\xd8jpeg"


def test_text_message_becomes_user_content():
    kind, content = to_live_request({"type": "text", "text": "what did I eat today?"})
    assert kind == "content"
    assert content.role == "user"
    assert content.parts[0].text == "what did I eat today?"


def test_unknown_message_type_raises():
    with pytest.raises(ValueError):
        to_live_request({"type": "video_file", "data": ""})


@pytest.mark.parametrize("on", [True, False])
def test_camera_message_becomes_a_cue_for_the_model(on):
    kind, content = to_live_request({"type": "camera", "on": on})
    assert kind == "content"
    assert content.role == "user"
    assert content.parts[0].text == camera_cue(on)


@pytest.mark.parametrize(
    "msg", [{"type": "camera"}, {"type": "camera", "on": "yes"}, {"type": "camera", "on": 1}]
)
def test_camera_message_without_a_bool_raises(msg):
    with pytest.raises(ValueError):
        to_live_request(msg)


def test_event_with_audio_and_transcript():
    event = Event(
        author="forkcast",
        content=types.Content(
            role="model",
            parts=[types.Part(inline_data=types.Blob(mime_type="audio/pcm;rate=24000", data=b"\x00\x01"))],
        ),
        output_transcription=types.Transcription(text="That looks like biryani", finished=False),
    )
    msgs = event_to_messages(event)
    assert {"type": "audio", "data": b64(b"\x00\x01")} in msgs
    assert {"type": "transcript", "role": "agent", "text": "That looks like biryani", "final": False} in msgs


def test_event_with_user_transcript():
    event = Event(author="user", input_transcription=types.Transcription(text="yes please", finished=True))
    assert event_to_messages(event) == [
        {"type": "transcript", "role": "user", "text": "yes please", "final": True}
    ]


def test_event_with_function_call_and_response():
    call = Event(
        author="forkcast",
        content=types.Content(
            role="model",
            parts=[
                types.Part(function_call=types.FunctionCall(name="lookup_nutrition", args={"food": "rice"}))
            ],
        ),
    )
    resp = Event(
        author="forkcast",
        content=types.Content(
            role="user",
            parts=[
                types.Part(function_response=types.FunctionResponse(name="log_meal", response={"meal_id": 1}))
            ],
        ),
    )
    assert event_to_messages(call) == [
        {"type": "tool_call", "name": "lookup_nutrition", "args": {"food": "rice"}}
    ]
    assert event_to_messages(resp) == [{"type": "tool", "name": "log_meal", "response": {"meal_id": 1}}]


def test_model_error_reaches_the_browser_as_a_generic_message():
    event = Event(author="forkcast", error_code="1011", error_message="Internal: backend shard 7 failed")
    [msg] = event_to_messages(event)
    assert msg["type"] == "error"
    assert msg["message"]
    assert "shard" not in msg["message"]


def test_event_flags():
    assert event_to_messages(Event(author="forkcast", interrupted=True)) == [{"type": "interrupted"}]
    assert event_to_messages(Event(author="forkcast", turn_complete=True)) == [{"type": "turn_complete"}]


def test_thought_text_is_not_sent():
    event = Event(
        author="forkcast",
        content=types.Content(role="model", parts=[types.Part(text="planning my answer", thought=True)]),
    )
    assert event_to_messages(event) == []


def test_run_config_turns_on_proactive_video():
    rc = make_run_config()
    assert rc.proactivity.proactive_audio is True
    assert rc.proactivity.proactive_video is True
    assert rc.response_modalities == ["AUDIO"]
    assert rc.input_audio_transcription is not None
    assert rc.output_audio_transcription is not None
    assert rc.session_resumption is not None


def test_run_config_compresses_long_sessions_with_a_sliding_window():
    # without it, a live session ends when the context window fills (fast with the camera on)
    rc = make_run_config()
    assert rc.context_window_compression is not None
    assert rc.context_window_compression.sliding_window is not None


class ForeverRunner:
    """run_live that never yields, like a live session waiting for input."""

    async def run_live(self, **kwargs):
        self.queue = kwargs["live_request_queue"]
        await asyncio.sleep(3600)
        yield None  # pragma: no cover


async def test_bridge_cleans_up_on_disconnect():
    runner = ForeverRunner()

    async def receive():
        await asyncio.sleep(0.01)
        raise WebSocketDisconnect(1001)

    async def send(msg):
        pass

    await asyncio.wait_for(run_bridge(receive, send, runner, "u", "s", make_run_config()), timeout=1.0)
    assert runner.queue.closed


class EchoRunner:
    """Reads one request from the queue and answers with a transcript event."""

    async def run_live(self, **kwargs):
        queue = kwargs["live_request_queue"]
        req = await queue.get()
        self.received = req.blob
        yield Event(
            author="forkcast", output_transcription=types.Transcription(text="I see a banana", finished=True)
        )


async def test_bridge_forwards_audio_and_sends_events():
    runner = EchoRunner()
    sent = []
    first = True

    async def receive():
        nonlocal first
        if first:
            first = False
            return {"type": "audio", "data": b64(b"\x05\x06")}
        await asyncio.sleep(3600)

    async def send(msg):
        sent.append(msg)

    await asyncio.wait_for(run_bridge(receive, send, runner, "u", "s", make_run_config()), timeout=1.0)
    assert runner.received.data == b"\x05\x06"
    assert {"type": "transcript", "role": "agent", "text": "I see a banana", "final": True} in sent


async def test_bad_client_message_does_not_end_session():
    runner = EchoRunner()
    msgs = [{"type": "nonsense"}, {"type": "audio", "data": b64(b"\x07")}]

    async def receive():
        if msgs:
            return msgs.pop(0)
        await asyncio.sleep(3600)

    async def send(msg):
        pass

    await asyncio.wait_for(run_bridge(receive, send, runner, "u", "s", make_run_config()), timeout=1.0)
    assert runner.received.data == b"\x07"


class FailingRunner:
    async def run_live(self, **kwargs):
        raise RuntimeError("model gemini-4-live not found")
        yield  # pragma: no cover


async def test_runner_error_is_reported_to_client_without_details(caplog):
    # The browser gets a user-safe message; the real exception stays in the server log.
    sent = []

    async def receive():
        await asyncio.sleep(3600)

    async def send(msg):
        sent.append(msg)

    await asyncio.wait_for(
        run_bridge(receive, send, FailingRunner(), "u", "s", make_run_config()), timeout=1.0
    )
    assert sent and sent[-1]["type"] == "error"
    assert sent[-1]["message"]
    assert "gemini-4-live" not in sent[-1]["message"]
    assert "gemini-4-live not found" in caplog.text


async def test_a_runner_failure_ends_the_session_with_1011():
    # 1011, not 1000: the browser must not reconnect into the same failure (bad key, 429,
    # unknown model) over and over.
    async def receive():
        await asyncio.sleep(3600)

    code = await asyncio.wait_for(
        run_bridge(receive, ignore, FailingRunner(), "u", "s", make_run_config()), timeout=1.0
    )
    assert code == 1011


async def test_a_model_error_that_ends_the_stream_ends_the_session_with_1011(caplog):
    async def receive():
        await asyncio.sleep(3600)

    code = await asyncio.wait_for(
        run_bridge(receive, ignore, TalkRunner(), "u", "s", make_run_config()), timeout=1.0
    )
    assert code == 1011


async def test_a_clean_end_of_the_model_stream_is_a_normal_close():
    async def receive():
        await asyncio.sleep(3600)

    runner = RecordingRunner(n=0, then_end=True)
    code = await asyncio.wait_for(
        run_bridge(receive, ignore, runner, "u", "s", make_run_config()), timeout=1.0
    )
    assert code == 1000


def pcm(*samples: int, repeat: int = 1) -> bytes:
    import struct

    return struct.pack(f"<{len(samples)}h", *samples) * repeat


def test_mic_meter_counts_seconds_and_speech():
    # 100 ms chunks of PCM16 at 16 kHz are 3200 bytes.
    meter = MicMeter()
    meter.add(pcm(0, repeat=1600))  # silence
    meter.add(pcm(200, -300, repeat=800))  # room noise, under the speech threshold
    meter.add(pcm(9000, -16384, repeat=800))  # someone talking
    assert meter.summary() == "mic: 0.3 s of audio received, 0.1 s at speech level, peak 50%"


def test_mic_meter_with_no_audio():
    assert MicMeter().summary() == "mic: no audio received"


class TalkRunner:
    """A live session where the user speaks and Forkcast answers (partials, then finals)."""

    async def run_live(self, **kwargs):
        T = types.Transcription
        yield Event(author="user", input_transcription=T(text="yes log", finished=False))
        yield Event(author="user", input_transcription=T(text="yes log it", finished=True))
        yield Event(author="forkcast", output_transcription=T(text="Logged", finished=False))
        yield Event(author="forkcast", output_transcription=T(text="Logged it.", finished=True))
        yield Event(author="forkcast", error_code="1011", error_message="model overloaded")


async def run_talk(caplog, **kwargs) -> list[str]:
    caplog.set_level("INFO", logger="forkcast.live")

    async def receive():
        await asyncio.sleep(3600)

    async def send(msg):
        pass

    await asyncio.wait_for(
        run_bridge(receive, send, TalkRunner(), "u", "s", make_run_config(), **kwargs), timeout=1.0
    )
    return [r.getMessage() for r in caplog.records if r.name == "forkcast.live"]


async def test_bridge_logs_that_it_heard_without_the_words(caplog):
    # What someone tells a health companion is personal: by default the log shows that
    # Forkcast heard and answered, not what was said.
    lines = await run_talk(caplog)
    assert "heard: 10 chars" in lines
    assert "said: 10 chars" in lines
    assert len([line for line in lines if line.startswith("heard")]) == 1  # finals only
    assert "yes log it" not in caplog.text
    assert "Logged it." not in caplog.text
    assert any("model overloaded" in line for line in lines)


async def test_bridge_logs_the_words_when_asked(caplog):
    lines = await run_talk(caplog, log_transcripts=True)
    assert "heard: yes log it" in lines
    assert "said: Logged it." in lines
    assert "heard: yes log" not in lines  # partials stay out of the log


async def test_bridge_logs_mic_summary_when_session_ends(caplog):
    caplog.set_level("INFO", logger="forkcast.live")
    msgs = [
        {"type": "audio", "data": b64(pcm(9000, repeat=1600))},
        {"type": "audio", "data": b64(pcm(0, repeat=1600))},
    ]

    async def receive():
        if msgs:
            return msgs.pop(0)
        raise WebSocketDisconnect(1001)

    async def send(msg):
        pass

    await asyncio.wait_for(
        run_bridge(receive, send, ForeverRunner(), "u", "s", make_run_config()), timeout=1.0
    )
    lines = [r.getMessage() for r in caplog.records if r.name == "forkcast.live"]
    assert "mic: 0.2 s of audio received, 0.1 s at speech level, peak 27%" in lines


# --- session start, camera and hooks ------------------------------------------


class RecordingRunner:
    """Reads `n` requests from the queue, yields `events`, then waits like an idle session."""

    def __init__(self, n=1, events=(), then_end=False):
        self.n = n
        self.events = list(events)
        self.requests = []
        self.then_end = then_end

    async def run_live(self, **kwargs):
        queue = kwargs["live_request_queue"]
        for _ in range(self.n):
            self.requests.append(await queue.get())
        for event in self.events:
            yield event
        if not self.then_end:
            await asyncio.sleep(3600)


def scripted(*msgs, then_disconnect=True):
    """A ws_receive that returns `msgs`, then disconnects (or waits forever)."""
    pending = list(msgs)

    async def receive():
        if pending:
            return pending.pop(0)
        if then_disconnect:
            await asyncio.sleep(0.05)
            raise WebSocketDisconnect(1000)
        await asyncio.sleep(3600)

    return receive


async def ignore(msg):
    pass


async def test_start_cue_is_the_first_thing_the_model_gets():
    runner = RecordingRunner(n=2)
    receive = scripted({"type": "text", "text": "hi"})
    await asyncio.wait_for(
        run_bridge(receive, ignore, runner, "u", "s", make_run_config(), start_cue="[app] Say hello."),
        timeout=1.0,
    )
    assert [r.content.parts[0].text for r in runner.requests] == ["[app] Say hello.", "hi"]
    assert runner.requests[0].content.role == "user"


async def test_ready_is_sent_before_anything_else():
    hello = Event(author="forkcast", output_transcription=types.Transcription(text="Hi!", finished=True))
    runner = RecordingRunner(n=1, events=[hello])
    sent = []

    async def send(msg):
        sent.append(msg)

    ready = {"type": "ready", "user": "asha", "name": "Asha", "resumed": False}
    code = await asyncio.wait_for(
        run_bridge(
            scripted(), send, runner, "asha", "s", make_run_config(), start_cue="[app] Hi.", ready=ready
        ),
        timeout=1.0,
    )
    assert sent[0] == ready
    assert {"type": "transcript", "role": "agent", "text": "Hi!", "final": True} in sent[1:]
    assert code == 1000  # the browser left: a normal end


async def test_camera_on_and_off_reach_the_model_as_cues(caplog):
    caplog.set_level("INFO", logger="forkcast.live")
    runner = RecordingRunner(n=2)
    receive = scripted({"type": "camera", "on": True}, {"type": "camera", "on": False})
    await asyncio.wait_for(run_bridge(receive, ignore, runner, "u", "s", make_run_config()), timeout=1.0)
    assert [r.content.parts[0].text for r in runner.requests] == [camera_cue(True), camera_cue(False)]
    lines = [r.getMessage() for r in caplog.records if r.name == "forkcast.live"]
    assert "camera on" in lines
    assert "camera off" in lines


class Recorder(BridgeObserver):
    def __init__(self):
        self.calls = []

    async def on_start(self, control):
        self.calls.append(("start",))
        control.send_to_model("[app] from the observer")
        await control.send_to_client({"type": "note"})

    async def on_client_message(self, msg):
        self.calls.append(("client", msg["type"]))

    async def on_server_message(self, msg):
        self.calls.append(("server", msg["type"]))

    async def on_end(self, mic):
        self.calls.append(("end", mic.summary()))


async def test_observer_sees_every_message_and_can_talk_to_both_sides():
    call = Event(
        author="forkcast",
        content=types.Content(
            role="model",
            parts=[types.Part(function_call=types.FunctionCall(name="log_water", args={"ml": 250}))],
        ),
    )
    result = Event(
        author="forkcast",
        content=types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(name="log_water", response={"water_ml": 250})
                )
            ],
        ),
    )
    runner = RecordingRunner(n=1, events=[call, result])
    observer = Recorder()
    sent = []

    async def send(msg):
        sent.append(msg)

    receive = scripted({"type": "audio", "data": b64(pcm(9000, repeat=1600))}, {"type": "bogus"})
    await asyncio.wait_for(
        run_bridge(
            receive, send, runner, "u", "s", make_run_config(), ready={"type": "ready"}, observer=observer
        ),
        timeout=1.0,
    )
    # the observer's cue went to the model, its message to the browser
    assert runner.requests[0].content.parts[0].text == "[app] from the observer"
    assert {"type": "note"} in sent
    assert observer.calls[0] == ("start",)
    assert ("client", "audio") in observer.calls
    assert ("client", "bogus") not in observer.calls  # bad messages are dropped first
    server = [c[1] for c in observer.calls if c[0] == "server"]
    assert server == ["ready", "tool_call", "tool"]
    assert server == [m["type"] for m in sent if m["type"] != "note"]
    assert observer.calls[-1] == ("end", "mic: 0.1 s of audio received, 0.1 s at speech level, peak 27%")


async def test_a_failing_observer_does_not_end_the_session(caplog):
    class Broken(BridgeObserver):
        async def on_server_message(self, msg):
            raise RuntimeError("telemetry is down")

    sent = []

    async def send(msg):
        sent.append(msg)

    receive = scripted({"type": "audio", "data": b64(b"\x05\x06")}, then_disconnect=False)
    await asyncio.wait_for(
        run_bridge(receive, send, EchoRunner(), "u", "s", make_run_config(), observer=Broken()),
        timeout=1.0,
    )
    assert sent == [{"type": "transcript", "role": "agent", "text": "I see a banana", "final": True}]
    assert "telemetry is down" in caplog.text


async def test_an_observer_can_end_the_session_with_a_close_code():
    from forkcast.live import CLOSE_LIMIT

    class Ender(BridgeObserver):
        async def on_start(self, control):
            control.end(CLOSE_LIMIT)

    async def receive():
        await asyncio.sleep(3600)

    async def send(msg):
        pass

    code = await asyncio.wait_for(
        run_bridge(receive, send, ForeverRunner(), "u", "s", make_run_config(), observer=Ender()), timeout=1.0
    )
    assert code == CLOSE_LIMIT == 4001


def test_live_token_usage_is_passed_on_as_a_usage_message():
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=5200, candidates_token_count=90, thoughts_token_count=10, total_token_count=5300
    )
    msgs = event_to_messages(Event(author="forkcast", usage_metadata=usage))
    assert msgs == [{"type": "usage", "prompt": 5200, "output": 100, "total": 5300}]


def test_live_usage_carries_the_tokens_of_each_modality_when_the_api_reports_them():
    # Week 3: the camera's cost is measured from these, not only estimated per minute
    m = types.ModalityTokenCount
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=5200,
        candidates_token_count=90,
        total_token_count=5290,
        prompt_tokens_details=[
            m(modality="TEXT", token_count=4000),
            m(modality="AUDIO", token_count=1000),
            m(modality="VIDEO", token_count=200),
        ],
        candidates_tokens_details=[m(modality="AUDIO", token_count=80), m(modality="TEXT", token_count=10)],
    )
    (msg,) = event_to_messages(Event(author="forkcast", usage_metadata=usage))
    assert msg["by_modality"] == {
        "in": {"text": 4000, "audio": 1000, "video": 200},
        "out": {"audio": 80, "text": 10},
    }
