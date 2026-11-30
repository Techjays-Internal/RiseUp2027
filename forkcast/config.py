"""Settings from the environment (and a local dotenv file, if present)."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

LOG_FORMATS = ("text", "json")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str | None
    fdc_api_key: str = "DEMO_KEY"
    live_model: str = "gemini-4-live"
    db_path: str = "data/forkcast.db"
    # Hosts the server answers to. Extra ones (e.g. a tunnel domain) come from
    # FORKCAST_ALLOWED_HOSTS, comma-separated.
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    # Log what the user and Forkcast said, word for word. Off by default: it is personal
    # health data. Turn on with FORKCAST_LOG_TRANSCRIPTS=1 for local debugging only.
    log_transcripts: bool = False
    # When set (FORKCAST_ACCESS_TOKEN), every API call and live session must present it.
    # Required to listen on anything but loopback.
    access_token: str | None = None
    # "text" or "json" (one JSON object per line), from FORKCAST_LOG_FORMAT.
    log_format: str = "text"


def load_settings() -> Settings:
    load_dotenv()
    extra = [h.strip() for h in os.environ.get("FORKCAST_ALLOWED_HOSTS", "").split(",") if h.strip()]
    log_format = (os.environ.get("FORKCAST_LOG_FORMAT") or "text").strip().lower()
    if log_format not in LOG_FORMATS:
        raise ValueError(f"FORKCAST_LOG_FORMAT must be text or json, not {log_format!r}")
    return Settings(
        gemini_api_key=os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or None,
        fdc_api_key=os.environ.get("FDC_API_KEY") or "DEMO_KEY",
        live_model=os.environ.get("FORKCAST_LIVE_MODEL") or "gemini-4-live",
        db_path=os.environ.get("FORKCAST_DB") or "data/forkcast.db",
        allowed_hosts=("localhost", "127.0.0.1", *extra),
        log_transcripts=os.environ.get("FORKCAST_LOG_TRANSCRIPTS", "").lower() in ("1", "true", "yes"),
        access_token=os.environ.get("FORKCAST_ACCESS_TOKEN", "").strip() or None,
        log_format=log_format,
    )
