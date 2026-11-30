"""Settings, read from environment variables and the project-root .env (w1/.env)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]  # w1/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore", env_ignore_empty=True)

    app_name: str = "Nextday"
    # IANA timezone for "today"/"tomorrow" (e.g. Asia/Kolkata). Empty = the server's local timezone.
    timezone: str | None = None

    mongo_uri: str = "mongodb://127.0.0.1:27017"
    mongo_db: str = "shop_forecast"

    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: str | None = None

    # LLM through SubAPI (OpenAI-compatible). Env names match the OpenAI SDK.
    llm_base_url: str = Field("http://127.0.0.1:8787/v1", validation_alias="OPENAI_BASE_URL")
    llm_api_key: str = Field("local-dev", validation_alias="OPENAI_API_KEY")
    llm_model: str = Field("claude", validation_alias="OPENAI_MODEL")
    llm_timeout_s: float = 180

    # "timesfm" calls the TimesFM service; if it's unreachable, jobs fall back to the baseline and say so.
    forecaster: Literal["timesfm", "baseline"] = "timesfm"
    timesfm_url: str = "http://127.0.0.1:8001"
    timesfm_timeout_s: float = 120

    # Python sandbox for the Data Analyst's `run_python` tool (one throwaway container per run).
    sandbox_enabled: bool = True
    sandbox_image: str = "nextday/sandbox:0.1.0"
    sandbox_timeout_s: int = 20
    sandbox_memory: str = "512m"
    sandbox_cpus: str = "1"

    # Auth: JWT in an httpOnly cookie.
    jwt_secret: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 72
    cookie_name: str = "sa_session"
    cookie_secure: bool = False  # true when served over HTTPS

    max_upload_mb: int = 10
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("qdrant_api_key", mode="before")
    @classmethod
    def _empty_is_none(cls, v: str | None) -> str | None:
        return v or None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v


settings = Settings()
