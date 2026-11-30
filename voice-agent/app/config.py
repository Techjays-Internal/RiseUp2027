"""Voice-agent config + Vertex bootstrap.

This module MUST be imported before anything that touches google.adk /
google.genai, because it writes the service-account JSON to disk and sets the
GOOGLE_* env vars the ADK/GenAI clients read at construction time.

Mirrors elevetr-agent's deploy pattern: the service account travels as a single
base64 env var (GOOGLE_SERVICE_ACCOUNT_B64 — the same value we set on the Vercel
backend), is decoded to /tmp/gcp.json, and GOOGLE_APPLICATION_CREDENTIALS points
at it. Live (voice) models are regional, so location defaults to us-central1.
"""

import base64
import json
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_env_path = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_env_path), env_file_encoding="utf-8", extra="ignore")

    # Vertex service account (base64 JSON) — reused from the backend .env.
    google_service_account_b64: str = ""
    # Live/voice models are regional; gemini-3.8-live lives in us-central1.
    google_cloud_location: str = "us-central1"
    # Latest Gemini Live native-audio model (elevetr's DEMO_AGENT_MODEL). Bump
    # this env var to move to a newer Live model without code changes.
    roleplay_live_model: str = "gemini-3.8-live"
    # Gupta is an older man — a deeper prebuilt Live voice. Options incl.
    # Charon, Fenrir, Puck, Kore, Aoede.
    voice_name: str = "Charon"

    app_name: str = "dukaan_drill_voice"
    frontend_origin: str = "http://localhost:3000"
    port: int = 8787


settings = Settings()


def bootstrap_vertex() -> str:
    """Decode the service account, point ADC at it, flip on Vertex. Returns the
    GCP project id (read from the key itself — one source of truth)."""
    if not settings.google_service_account_b64:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_B64 is not set in voice-agent/.env")
    info = json.loads(base64.b64decode(settings.google_service_account_b64))
    cred_path = "/tmp/gcp.json"
    Path(cred_path).write_text(json.dumps(info))
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
    os.environ["GOOGLE_CLOUD_PROJECT"] = info["project_id"]
    os.environ["GOOGLE_CLOUD_LOCATION"] = settings.google_cloud_location
    return info["project_id"]


PROJECT_ID = bootstrap_vertex()
