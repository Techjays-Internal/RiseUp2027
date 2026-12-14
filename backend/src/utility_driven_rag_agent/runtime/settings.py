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

    # How many tokens the model reads at most. Only shown on the page, next
    # to how much of it the baseline has filled. The Ollama tag sets it.
    llm_context_tokens: int = 8192

    # Where Ollama's OpenAI-compatible API is. Used by "ollama:" models.
    ollama_base_url: str = "http://localhost:11434/v1"

    # The gathering agent. Every run is bounded: at most this many model
    # calls and this many seconds. It still returns a brief when one is hit.
    agent_max_steps: int = 8
    agent_time_limit_seconds: float = 120.0
    # Which agent `make agent` and `make evals` run: "baseline" (the model
    # decides what to keep) or "utility" (candidates are scored).
    agent_kind: str = "baseline"
    # Arm G of the shared pipeline draws its need likelihoods from this
    # seed and the trigger. The same seed gives the same numbers.
    advice_seed: int = 0
    # Arm F asks this Ollama System One model once per trigger, before
    # the search. Its whole request must fit this many tokens.
    decision_model: str = "d3:9b"
    decision_context_tokens: int = 4096

    # The mail the agent searches, and whose mailbox it is. A relative path
    # is taken from the repo root.
    mailbox_path: str = "data/mailbox/messages.jsonl"
    mailbox_owner: str = "chris.germany@enron.com"

    # PostgreSQL with pgvector, for the shared pipeline. `make db` starts
    # one at this address without Docker. The Compose service `postgres`
    # listens on the same port. No real secret: local development only.
    database_url: str = (
        "postgresql://postgres:postgres@127.0.0.1:5433/utility_rag"
    )

    # The shared pipeline stores mail and compiled memory per mailbox and
    # per access scope. A run reads only its own mailbox and scopes.
    mailbox_name: str = "germany-c"
    access_scope: str = "owner"
    # Names that are on nearly every mail, so they link nothing in memory:
    # the owner's own name, and the owner's own company. Comma-separated.
    mailbox_owner_names: str = "Chris Germany"
    mailbox_owner_organizations: str = "Enron,ENA,Enron North America"
    # Where compiled mail is checkpointed, one folder per compiler version.
    # Git-ignored. Relative: from the repo root.
    memory_path: str = "data/memory"

    # Where each run writes <run_id>/trace.json. Relative: from the repo root.
    runs_dir: str = "runs"

    # The golden set the page offers and `make evals` runs.
    cases_path: str = "evals/cases.jsonl"
    # The five search-hard development cases. With the golden set they are
    # the 17 cases `make agent CASE=` and `make evals SET=all` know.
    search_hard_cases_path: str = "evals/search_hard.jsonl"
    # New cases that turned out related to a development case, so they
    # are development cases too. Written by `make review-split`.
    dev_extra_cases_path: str = "evals/development_extra.jsonl"
    # The held-out cases. Run once, at the end, and never tuned on.
    held_out_cases_path: str = "evals/held_out/cases.jsonl"

    # The embedding model behind the semantic ranking the page compares the
    # agents with. No agent uses it. "test" is a fake with no network, or
    # `ollama:<name>`. `make index` embeds the mailbox into `index_dir`.
    embed_model: str = "test"
    index_dir: str = "data/index"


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
