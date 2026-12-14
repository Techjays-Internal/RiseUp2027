"""Voice server: browser calls over WebRTC now, phone calls over Twilio later.

    python -m voicedesk.server            then open http://127.0.0.1:7860

Endpoints
  GET  /                 browser call page (mic, keypad, caller ID picker, live trace)
  GET  /api/callers      demo caller IDs from the domain's synthetic data
  POST /api/offer        WebRTC offer -> answer; starts a call
  POST /twilio/voice     Twilio voice webhook: returns TwiML that streams the call here
  WS   /twilio/ws        Twilio media stream (audio + keypad DTMF) into the same pipeline
"""
from __future__ import annotations

import asyncio
import os
from xml.sax.saxutils import escape

import uvicorn
from fastapi import BackgroundTasks, FastAPI, Request, WebSocket
from fastapi.responses import FileResponse, Response
from loguru import logger

from .config import ROOT, load_settings
from .domain import load_domain
from .logs import quiet_logs
from .voice import run_voice_call

settings = load_settings()
domain = load_domain(settings.domain)
app = FastAPI(title=f"{domain.config['short_name']} voice desk", telemetry={"tracing": False, "metrics": False, "logs": False})
WEB = ROOT / "web"


@app.get("/")
async def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/callers")
async def callers():
    return {"domain": domain.config["name"], "disclaimer": domain.config.get("disclaimer"),
            "callers": domain.demo_callers(domain.connect())}


# ----- browser (WebRTC) ----------------------------------------------------------------

from pipecat.transports.base_transport import TransportParams                       # noqa: E402
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection         # noqa: E402
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport           # noqa: E402

_connections: dict[str, SmallWebRTCConnection] = {}


@app.post("/api/offer")
async def offer(request: Request, background: BackgroundTasks):
    body = await request.json()
    caller = (body.get("request_data") or {}).get("caller_number") or None
    conn = SmallWebRTCConnection()
    await conn.initialize(sdp=body["sdp"], type=body["type"])

    @conn.event_handler("closed")
    async def closed(c: SmallWebRTCConnection):
        _connections.pop(c.pc_id, None)

    transport = SmallWebRTCTransport(conn, TransportParams(audio_in_enabled=True, audio_out_enabled=True))
    background.add_task(run_voice_call, settings, domain, transport, caller, "browser", True)
    answer = conn.get_answer()
    _connections[answer["pc_id"]] = conn
    return answer


# ----- phone line (Twilio media streams) -----------------------------------------------

@app.post("/twilio/voice")
async def twilio_voice(request: Request):
    """Point a Twilio number's voice webhook here. Needs a public https URL (PUBLIC_BASE_URL)."""
    form = await request.form()
    base = (os.getenv("PUBLIC_BASE_URL") or f"https://{request.headers.get('host', '')}").rstrip("/")
    ws_url = base.replace("https://", "wss://").replace("http://", "ws://") + "/twilio/ws"
    caller = escape(str(form.get("From", "")))
    twiml = (f'<?xml version="1.0" encoding="UTF-8"?><Response><Connect><Stream url="{escape(ws_url)}">'
             f'<Parameter name="caller_number" value="{caller}"/></Stream></Connect></Response>')
    return Response(twiml, media_type="application/xml")


@app.websocket("/twilio/ws")
async def twilio_ws(websocket: WebSocket):
    from pipecat.runner.utils import parse_telephony_websocket
    from pipecat.serializers.twilio import TwilioFrameSerializer
    from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport

    await websocket.accept()
    _, call_data = await parse_telephony_websocket(websocket)
    caller = call_data.body.get("caller_number") or call_data.from_number
    serializer = TwilioFrameSerializer(
        stream_sid=call_data.stream_id, call_sid=call_data.call_id,
        account_sid=os.getenv("TWILIO_ACCOUNT_SID"), auth_token=os.getenv("TWILIO_AUTH_TOKEN"))
    transport = FastAPIWebsocketTransport(websocket, FastAPIWebsocketParams(
        audio_in_enabled=True, audio_out_enabled=True, add_wav_header=False, serializer=serializer))
    await run_voice_call(settings, domain, transport, caller, "twilio")


def main():
    quiet_logs()
    logger.info(f"Voice desk for {domain.config['name']} on http://{settings.voice_host}:{settings.voice_port} "
                f"({settings.provider}: {settings.model})")
    uvicorn.run(app, host=settings.voice_host, port=settings.voice_port, log_level="warning")


if __name__ == "__main__":
    main()
