"""Dukaan Drill voice service — Gemini Live roleplay over WebSocket.

A separate always-on service (like elevetr-agent), because real-time bidirectional
voice needs a persistent WebSocket + heavy ADK deps — it can't run on the Vercel
serverless function that serves the rest of agent-forge. The text roleplay brain
(backend/app/coverage/roleplay.py) stays on Vercel; this adds the voice path.

Endpoint: ws://<host>/ws/roleplay/{session_id}
  client -> server: binary PCM 16kHz frames, {"type":"text","text":...}, {"type":"endOfAudio"}
  server -> client: Gemini Live event JSON (audio in content.parts[].inlineData,
                    captions in outputTranscription) + typed control messages
                    {type: canvas|mood|beat|done|error}.
"""

import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

# config import bootstraps Vertex auth BEFORE the agent/ADK import below.
from .config import PROJECT_ID, settings
from .agent import build_run_config, get_or_create_session, gupta_agent, runner
from .ws_service import VoiceBridge

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voice")

app = FastAPI(title="Dukaan Drill — Voice")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

KICKOFF = (
    "The training session is starting now. Greet the rep in character and tell "
    "them to be quick, then wait for their pitch. Speak immediately."
)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "project": PROJECT_ID, "model": gupta_agent.model, "voice": settings.voice_name}


@app.websocket("/ws/roleplay/{session_id}")
async def roleplay_ws(ws: WebSocket, session_id: str) -> None:
    await ws.accept()
    user_id = ws.query_params.get("user_id", "so-demo")
    voice = ws.query_params.get("voice", settings.voice_name)
    logger.info("roleplay ws connect: session=%s user=%s voice=%s", session_id, user_id, voice)

    import asyncio

    bridge = VoiceBridge(ws, user_id, session_id)
    try:
        await get_or_create_session(user_id, session_id)
        run_config = build_run_config(voice_name=voice)
        bridge.kickoff(KICKOFF)  # persona speaks first
        up = asyncio.create_task(bridge.upstream_task())
        down = asyncio.create_task(bridge.downstream_task(runner, run_config))
        done, pending = await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
    except WebSocketDisconnect:
        logger.info("client disconnected: %s", session_id)
    except Exception as e:
        logger.error("ws handler error: %s", e, exc_info=True)
    finally:
        bridge.live_request_queue.close()
        try:
            await ws.close()
        except Exception:
            pass
