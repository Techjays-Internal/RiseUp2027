from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration, loaded from environment variables / .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM gateway (subAPI) — OpenAI-compatible. Used by the generic chat demo
    # in app/agent.py. Deliberately a SEPARATE key from openai_api_key below —
    # sharing one variable meant a real OpenAI key could get sent to the
    # local subAPI gateway as a bearer token (flagged by devops-agent/audit.sh).
    openai_base_url: str = "http://127.0.0.1:8787/v1"
    subapi_api_key: str = "local-dev"
    model: str = "claude"

    # Real OpenAI API — legacy. Kept for compatibility but no longer the
    # primary LLM for the Coverage Agent (see Gemini below). Set OPENAI_API_KEY
    # in backend/.env (gitignored) only if you want to flip back to OpenAI.
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Google Gemini on Vertex AI — the primary LLM for all coverage agents
    # (ranking, swap/train, roster, training). We authenticate with the elevetr
    # Vertex service account (base64-encoded JSON, so it travels as a single
    # env var and is never written to disk in the repo) and call Gemini through
    # Vertex's OpenAI-compatible endpoint. That lets the existing OpenAI SDK
    # call sites work unchanged — llm.get_client() just mints a short-lived
    # OAuth token from the service account and points base_url at Vertex.
    #
    # Mirrors elevetr's agent: project is read from the SA JSON itself, text
    # location is "global" (where gemini-3.5-flash-lite lives), model is the
    # Vertex publisher id "google/gemini-3.5-flash-lite". Set
    # GOOGLE_SERVICE_ACCOUNT_B64 in backend/.env (gitignored) and in Vercel.
    google_service_account_b64: str = ""
    google_cloud_location: str = "global"
    gemini_model: str = "google/gemini-3.5-flash-lite"

    # CORS
    frontend_origin: str = "http://localhost:3000"


settings = Settings()
