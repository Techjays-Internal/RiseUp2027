"""Bridge between the browser WebSocket and an ADK live session.

Browser -> server:  {"type": "audio", "data": b64 PCM16 16 kHz}
                    {"type": "image", "data": b64 JPEG}
                    {"type": "text",  "text": str}
                    {"type": "camera", "on": bool}   (told to the model as a short cue)
Server -> browser:  {"type": "ready", "user": str, "name": str | None, "resumed": bool}
                    {"type": "audio", "data": b64 PCM16 24 kHz}
                    {"type": "transcript", "role": "user"|"agent", "text": str, "final": bool}
                    {"type": "tool_call", "name": str, "args": dict}
                    {"type": "tool", "name": str, "response": dict}
                    {"type": "turn_complete"} | {"type": "interrupted"}
                    {"type": "error", "message": str}   (generic; details go to the server log)
run_bridge returns the close code for the WebSocket: 1000 after a normal end, 1011 when the
model failed (it raised, or reported an error and stopped), so the browser does not reconnect
into the same failure.
Camera frames pass straight through to Gemini and are never stored or logged.
The server console shows when Forkcast heard and answered (text length only, unless
transcript logging is turned on) and how much mic audio arrived, so a silent or wrong
microphone is easy to spot.

Hooks: pass a BridgeObserver to run_bridge to watch every message both ways (tool calls
and results included) and to talk to the model or the browser, e.g. for guardrails and
telemetry.
"""

import asyncio
import base64
import contextlib
import logging
import sys
from array import array
from collections.abc import Awaitable, Callable

from fastapi import WebSocketDisconnect
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.genai import types

from forkcast.agent import camera_cue
from forkcast.trace import modality_tokens, tokens_from_usage

log = logging.getLogger(__name__)

AUDIO_IN_MIME = "audio/pcm;rate=16000"
BYTES_PER_SECOND = 32000  # PCM16 mono at 16 kHz
SPEECH_PEAK = 1000  # about -30 dBFS; quieter than this is room noise, not someone talking
# What the browser sees when something breaks; the real error is logged on the server.
MODEL_ERROR_MESSAGE = "Sorry, Forkcast hit a problem. Please try again."
SESSION_ERROR_MESSAGE = "Sorry, the live session stopped. Please try again."
CLOSE_NORMAL = 1000
CLOSE_FAILED = 1011  # the browser does not reconnect on this one
CLOSE_LIMIT = 4001  # the session reached its time or cost cap; the browser does not reconnect


class MicMeter:
    """How much mic audio a session received, and how much was loud enough to be speech."""

    def __init__(self) -> None:
        self.bytes = 0
        self.speech_bytes = 0
        self.peak = 0

    def add(self, data: bytes) -> None:
        samples = array("h", data[: len(data) // 2 * 2])
        if sys.byteorder == "big":
            samples.byteswap()
        peak = max((abs(s) for s in samples), default=0)
        self.bytes += len(data)
        self.peak = max(self.peak, peak)
        if peak >= SPEECH_PEAK:
            self.speech_bytes += len(data)

    def summary(self) -> str:
        if not self.bytes:
            return "mic: no audio received"
        return (
            f"mic: {self.bytes / BYTES_PER_SECOND:.1f} s of audio received, "
            f"{self.speech_bytes / BYTES_PER_SECOND:.1f} s at speech level, "
            f"peak {round(self.peak * 100 / 32767)}%"
        )


class BridgeControl:
    """What an observer can do during a session."""

    def __init__(self, queue: LiveRequestQueue, ws_send: Callable[[dict], Awaitable[None]]):
        self._queue = queue
        self._ws_send = ws_send
        self.ended = asyncio.Event()
        self.close_code = CLOSE_NORMAL

    def end(self, code: int = CLOSE_NORMAL) -> None:
        """End the session cleanly; the WebSocket closes with `code`."""
        self.close_code = code
        self.ended.set()

    def send_to_model(self, text: str) -> None:
        """Send the model a text cue (e.g. a correction); it answers as if the user spoke."""
        self._queue.send_content(_text_content(text))

    async def send_to_client(self, msg: dict) -> None:
        """Send the browser a message directly (observers are not told about it)."""
        await self._ws_send(msg)


class BridgeObserver:
    """Hook points for guardrails, telemetry and the like. Subclass and override what you need.

    Every method is awaited inline, so keep them quick. An exception is logged and never
    ends the session.
    """

    async def on_start(self, control: BridgeControl) -> None:
        """Once, before anything is sent. Keep `control` to talk to the model or browser."""

    async def on_client_message(self, msg: dict) -> None:
        """Each valid message from the browser (audio, image, text, camera), before it goes on."""

    async def on_server_message(self, msg: dict) -> None:
        """Each message to the browser, before it is sent: ready, audio, transcript,
        tool_call {name, args}, tool {name, response}, turn_complete, interrupted, error."""

    async def on_end(self, mic: MicMeter) -> None:
        """Once, after the session has ended, with the session's mic meter."""


async def _notify(observer: BridgeObserver | None, method: str, *args) -> None:
    if observer is None:
        return
    try:
        await getattr(observer, method)(*args)
    except Exception:
        log.exception("bridge observer %s failed", method)


def _text_content(text: str) -> types.Content:
    return types.Content(role="user", parts=[types.Part(text=text)])


def _log_message(m: dict, words: bool) -> None:
    if m["type"] == "transcript" and m["final"]:
        verb = "heard" if m["role"] == "user" else "said"
        if words:
            log.info("%s: %s", verb, m["text"])
        else:
            log.info("%s: %d chars", verb, len(m["text"]))


def to_live_request(msg: dict) -> tuple[str, types.Blob | types.Content]:
    kind = msg.get("type")
    if kind == "audio":
        return "realtime", types.Blob(mime_type=AUDIO_IN_MIME, data=base64.b64decode(msg["data"]))
    if kind == "image":
        return "realtime", types.Blob(mime_type="image/jpeg", data=base64.b64decode(msg["data"]))
    if kind == "text":
        return "content", _text_content(str(msg["text"]))
    if kind == "camera":
        on = msg.get("on")
        if not isinstance(on, bool):
            raise ValueError(f"camera message needs on: true or false, got {on!r}")
        return "content", _text_content(camera_cue(on))
    raise ValueError(f"unknown message type: {kind!r}")


def event_to_messages(event) -> list[dict]:
    msgs: list[dict] = []
    if event.content and event.content.parts:
        for part in event.content.parts:
            if part.inline_data and (part.inline_data.mime_type or "").startswith("audio/"):
                msgs.append(
                    {"type": "audio", "data": base64.b64encode(part.inline_data.data or b"").decode()}
                )
            elif part.function_call:
                msgs.append(
                    {
                        "type": "tool_call",
                        "name": part.function_call.name,
                        "args": dict(part.function_call.args or {}),
                    }
                )
            elif part.function_response:
                msgs.append(
                    {
                        "type": "tool",
                        "name": part.function_response.name,
                        "response": dict(part.function_response.response or {}),
                    }
                )
    if event.input_transcription and event.input_transcription.text:
        msgs.append(
            {
                "type": "transcript",
                "role": "user",
                "text": event.input_transcription.text,
                "final": bool(event.input_transcription.finished),
            }
        )
    if event.output_transcription and event.output_transcription.text:
        msgs.append(
            {
                "type": "transcript",
                "role": "agent",
                "text": event.output_transcription.text,
                "final": bool(event.output_transcription.finished),
            }
        )
    if event.usage_metadata and (usage := tokens_from_usage(event.usage_metadata)):
        # the live API's token count for the turn (ADK remaps it); the observer puts it in the trace
        by = modality_tokens(event.usage_metadata)
        msgs.append({"type": "usage", **usage, **({"by_modality": by} if by else {})})
    if event.interrupted:
        msgs.append({"type": "interrupted"})
    if event.turn_complete:
        msgs.append({"type": "turn_complete"})
    if event.error_message:
        msgs.append({"type": "error", "message": MODEL_ERROR_MESSAGE})
    return msgs


def make_run_config() -> RunConfig:
    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=["AUDIO"],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        proactivity=types.ProactivityConfig(proactive_audio=True, proactive_video=True),
        session_resumption=types.SessionResumptionConfig(),
        # A sliding window at the server's default trigger, so a long session (fast with the
        # camera on) drops its oldest turns instead of ending when the context window fills.
        context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
    )


async def run_bridge(
    ws_receive: Callable[[], Awaitable[dict]],
    ws_send: Callable[[dict], Awaitable[None]],
    runner,
    user_id: str,
    session_id: str,
    run_config: RunConfig,
    log_transcripts: bool = False,
    *,
    start_cue: str | None = None,
    ready: dict | None = None,
    observer: BridgeObserver | None = None,
) -> int:
    """Run one live session until the browser leaves or the model connection ends.

    start_cue: text sent to the model first, so it speaks before the user does.
    ready: message sent to the browser before anything else.
    observer: hook points (see BridgeObserver).

    Returns the code to close the WebSocket with: CLOSE_FAILED (1011) when the model failed
    (the error message has been sent), otherwise CLOSE_NORMAL (1000).
    """
    queue = LiveRequestQueue()
    mic = MicMeter()
    model_error = False  # the model reported an error event
    if start_cue:
        queue.send_content(_text_content(start_cue))

    async def send(m: dict) -> None:
        await _notify(observer, "on_server_message", m)
        await ws_send(m)

    async def upstream():
        while True:
            msg = await ws_receive()
            try:
                kind, payload = to_live_request(msg)
            except (ValueError, KeyError, TypeError) as e:
                log.warning("dropping bad client message: %s", e)
                continue
            await _notify(observer, "on_client_message", msg)
            if msg.get("type") == "camera":
                log.info("camera %s", "on" if msg["on"] else "off")
            if kind == "realtime":
                if (payload.mime_type or "").startswith("audio/"):
                    mic.add(payload.data or b"")
                queue.send_realtime(payload)
            else:
                queue.send_content(payload)

    async def downstream():
        nonlocal model_error
        async for event in runner.run_live(
            user_id=user_id, session_id=session_id, live_request_queue=queue, run_config=run_config
        ):
            if event.error_message:
                model_error = True
                log.warning("error from the live model: %s (code %s)", event.error_message, event.error_code)
            for m in event_to_messages(event):
                _log_message(m, log_transcripts)
                await send(m)

    up = down = ender = None
    done: set[asyncio.Task] = set()
    control = BridgeControl(queue, ws_send)
    try:
        await _notify(observer, "on_start", control)
        if ready is not None:
            await send(ready)
        up = asyncio.create_task(upstream(), name="forkcast-upstream")
        down = asyncio.create_task(downstream(), name="forkcast-downstream")
        ender = asyncio.create_task(control.ended.wait(), name="forkcast-end")
        done, _ = await asyncio.wait({up, down, ender}, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass  # the browser left before the session got going
    finally:
        queue.close()
        tasks = [t for t in (up, down, ender) if t is not None]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        log.info(mic.summary())
        await _notify(observer, "on_end", mic)

    if control.ended.is_set():
        return control.close_code
    code = CLOSE_NORMAL
    for t in done:
        if t.cancelled() or t is ender:
            continue
        exc = t.exception()
        if exc is None:
            if t is down and model_error:
                code = CLOSE_FAILED  # the model reported an error, then stopped
            continue
        if isinstance(exc, WebSocketDisconnect):
            continue
        log.error("live session ended with an error: %s", exc, exc_info=exc)
        code = CLOSE_FAILED
        with contextlib.suppress(Exception):  # the socket may already be gone
            await send({"type": "error", "message": SESSION_ERROR_MESSAGE})
    return code
