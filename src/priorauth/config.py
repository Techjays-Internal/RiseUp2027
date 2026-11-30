"""Settings loaded from .env (keys never live in code)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

CASES_DIR = ROOT / "cases"
POLICY_PATH = ROOT / "policy" / "lumbar_mri.yaml"
TRACES_DIR = ROOT / "traces"
# Overridable so tests never open the real file (SQLite must not be shared between the host and a
# Docker container: doing so corrupted it twice on Dec 4).
CHECKPOINT_DB = Path(os.getenv("PRIORAUTH_CHECKPOINT_DB") or ROOT / ".checkpoints" / "checkpoints.sqlite")


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str | None
    model: str
    max_steps: int

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.model)

    @property
    def endpoint_host(self) -> str:
        return urlparse(self.base_url).netloc if self.base_url else "api.openai.com"


def get_settings() -> Settings:
    return Settings(
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        base_url=(os.getenv("OPENAI_BASE_URL") or "").strip() or None,
        model=(os.getenv("MODEL_NAME") or "").strip(),
        max_steps=int(os.getenv("MAX_STEPS", "10")),
    )
