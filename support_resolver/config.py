"""Settings loaded from .env (and the process environment, which wins)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

REQUIRED = ("OPENAI_BASE_URL", "OPENAI_API_KEY", "MODEL")


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    timeout: float = 150.0
    max_steps: int = 10
    runs_dir: Path = Path("runs")


def load_settings(env_file: str | None = ".env") -> Settings:
    values: dict[str, str | None] = {}
    if env_file and Path(env_file).exists():
        values.update(dotenv_values(env_file))
    for var in REQUIRED:
        if os.environ.get(var):
            values[var] = os.environ[var]
    missing = [v for v in REQUIRED if not values.get(v)]
    if missing:
        raise ValueError(f"Missing required setting(s) in .env: {', '.join(missing)}")
    return Settings(
        base_url=str(values["OPENAI_BASE_URL"]),
        api_key=str(values["OPENAI_API_KEY"]),
        model=str(values["MODEL"]),
    )
