"""Settings, read from the environment and an optional `.env` file.

Every variable is described in `.env.example` at the repo root.
"""

import os

import dotenv
import pydantic_settings


class Settings(pydantic_settings.BaseSettings):
    """What this application reads from the environment.

    Field names are the variable names in lower case: `temporal_address` is
    read from `TEMPORAL_ADDRESS`.
    """

    model_config = pydantic_settings.SettingsConfigDict(extra="ignore")

    api_host: str = "127.0.0.1"
    api_port: int = 8000

    temporal_address: str = "localhost:7233"
    temporal_namespace: str = "default"
    temporal_task_queue: str = "utility-driven-rag-agent"

    # A Pydantic AI `provider:model` string. "test" is Pydantic AI's built-in
    # fake model: no network, canned answers.
    llm_model: str = "test"

    # Where Ollama's OpenAI-compatible API is. Used by "ollama:" models.
    ollama_base_url: str = "http://localhost:11434/v1"

    # The gathering agent. Every run is bounded: at most this many model
    # calls and this many seconds. It still returns a brief when one is hit.
    agent_max_steps: int = 8
    agent_time_limit_seconds: float = 120.0

    # The mail the agent searches, and whose mailbox it is. A relative path
    # is taken from the repo root.
    mailbox_path: str = "data/mailbox/messages.jsonl"
    mailbox_owner: str = "chris.germany@enron.com"

    # Where each run writes <run_id>/trace.json. Relative: from the repo root.
    runs_dir: str = "runs"


def load() -> Settings:
    """Loads settings. Call only from a composition root.

    The nearest `.env` file, searching from the current folder upwards, is
    copied into the process environment first. Provider SDKs and Logfire read
    their keys straight from the environment, so `Settings` alone would not
    be enough. Variables that are already set win over the file.

    Pydantic AI also reads the Ollama address from the environment, so the
    default is exported too. That keeps `LLM_MODEL` the only line to change.
    """
    dotenv_path = dotenv.find_dotenv(usecwd=True)
    if dotenv_path:
        dotenv.load_dotenv(dotenv_path)
    config = Settings()
    os.environ.setdefault("OLLAMA_BASE_URL", config.ollama_base_url)
    return config
