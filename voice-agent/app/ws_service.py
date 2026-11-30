"""WebSocket <-> Gemini-Live bridge — trimmed, single-agent copy of elevetr's
WebSocketService (upstream + downstream tasks).

Adds the roleplay marker handling: the persona emits [CANVAS:]/[MOOD:]/[BEAT:]/
[DRILL_COMPLETE] inline in its speech transcription; we parse those into typed
control messages for the client and strip them from everything forwarded, so
they're never shown or spoken.
"""

import asyncio
import json
import logging
import re

from fastapi import WebSocket
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.genai import types

logger = logging.getLogger(__name__)

_CANVAS_RE = re.compile(r"\[CANVAS:(pack|ladder|scheme|shelf|order)\]")
_MOOD_RE = re.compile(r"\[MOOD:(skeptical|warming|convinced)\]")
_BEAT_RE = re.compile(r"\[BEAT:(greet|scheme|margin|shelf|close)\]")
_DONE_RE = re.compile(r"\[DRILL_COMPLETE\]")
_STRIP_RE = re.compile(r"\[(?:CANVAS|MOOD|BEAT):[a-z_]+\]|\[DRILL_COMPLETE\]")


class VoiceBridge:
    def __init__(self, websocket: WebSocket, user_id: str, session_id: str) -> None:
        self.ws = websocket
        self.user_id = user_id
        self.session_id = session_id
        self.live_request_queue = LiveRequestQueue()
        self._receiving_audio = False
        self._done = False
        self._beats_sent: set[str] = set()
        self._last_mood: str | None = None
        self._last_canvas: str | None = None

    # ---- client -> Gemini ----
    async def upstream_task(self) -> None:
        try:
            while True:
                message = await self.ws.receive()
                if "bytes" in message:
                    audio = message["bytes"]
                    if not self._receiving_audio:
                        self._receiving_audio = True
                        self.live_request_queue.send_activity_start()
                    self.live_request_queue.send_realtime(
                        types.Blob(mime_type="audio/pcm;rate=16000", data=audio)
                    )
                elif "text" in message:
                    msg = json.loads(message["text"])
                    if msg.get("type") == "text":
                        self.live_request_queue.send_content(
                            types.Content(parts=[types.Part(text=msg["text"])])
                        )
                    elif msg.get("type") == "endOfAudio" and self._receiving_audio:
                        self._receiving_audio = False
                        self.live_request_queue.send_activity_end()
        except asyncio.CancelledError:
            self.live_request_queue.close()
            raise
        except Exception as e:
            if "disconnect" not in str(e).lower():
                logger.error("upstream error: %s", e, exc_info=True)
        finally:
            self.live_request_queue.close()

    # ---- Gemini -> client ----
    async def downstream_task(self, runner, run_config) -> None:
        try:
            async for event in runner.run_live(
                user_id=self.user_id,
                session_id=self.session_id,
                live_request_queue=self.live_request_queue,
                run_config=run_config,
            ):
                ejson = event.model_dump_json(exclude_none=True, by_alias=True)
                await self._emit_markers(ejson)
                # Strip markers from anything the client sees/speaks.
                await self.ws.send_text(_STRIP_RE.sub("", ejson))
                if self._done:
                    await self._send({"type": "done"})
                    break
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("downstream error: %s", e, exc_info=True)
            await self._send({"type": "error", "message": "AI connection error."})

    async def _emit_markers(self, text: str) -> None:
        for m in _CANVAS_RE.findall(text):
            if m != self._last_canvas:
                self._last_canvas = m
                await self._send({"type": "canvas", "view": m})
        for m in _MOOD_RE.findall(text):
            if m != self._last_mood:
                self._last_mood = m
                await self._send({"type": "mood", "mood": m})
        for m in _BEAT_RE.findall(text):
            if m not in self._beats_sent:
                self._beats_sent.add(m)
                await self._send({"type": "beat", "beat": m})
        if _DONE_RE.search(text):
            self._done = True

    async def _send(self, obj: dict) -> None:
        try:
            await self.ws.send_text(json.dumps(obj))
        except Exception:
            pass

    def kickoff(self, text: str) -> None:
        """Seed an opening message so the persona speaks first."""
        self.live_request_queue.send_content(types.Content(parts=[types.Part(text=text)]))
