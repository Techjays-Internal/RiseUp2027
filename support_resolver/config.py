"""Settings loaded from .env (and the process environment, which wins)."""

import math
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

REQUIRED = ("OPENAI_BASE_URL", "OPENAI_API_KEY", "MODEL")
OPTIONAL = ("MAX_STEPS", "MAX_COST_USD", "TOOL_TIMEOUT_S", "MODEL_RETRIES", "JUDGE_MODEL")


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    model: str
    timeout: float = 150.0
    max_steps: int = 10
    max_cost_usd: float = 0.50
    tool_timeout_s: float = 10.0
    model_retries: int = 2
    retry_backoff_s: tuple[float, ...] = (1.0, 2.0)
    runs_dir: Path = Path("runs")
    judge_model: str = "claude/sonnet"  # the run-evals reply-quality judge
    disabled_tools: tuple[str, ...] = ()  # set by run-evals --disable-tool only, never from .env


def load_settings(env_file: str | None = ".env") -> Settings:
    values: dict[str, str | None] = {}
    if env_file and Path(env_file).exists():
        values.update(dotenv_values(env_file))
    for var in REQUIRED + OPTIONAL:
        if os.environ.get(var):
            values[var] = os.environ[var]
    missing = [v for v in REQUIRED if not values.get(v)]
    if missing:
        raise ValueError(f"Missing required setting(s) in .env: {', '.join(missing)}")

    def parse(var: str, kind: type):
        raw = values.get(var)
        if raw is None or str(raw).strip() == "":
            return None
        try:
            return kind(str(raw).strip())
        except ValueError:
            raise ValueError(f"Invalid value for {var} in .env: {raw!r}") from None

    optional = {
        field: parsed
        for field, var, kind in (
            ("max_steps", "MAX_STEPS", int),
            ("max_cost_usd", "MAX_COST_USD", float),
            ("tool_timeout_s", "TOOL_TIMEOUT_S", float),
            ("model_retries", "MODEL_RETRIES", int),
        )
        if (parsed := parse(var, kind)) is not None
    }
    # Range checks: a NaN or infinite cap would never trigger, and zero steps or a negative retry count
    # would make the harness misbehave silently.
    checks = {
        "max_steps": ("MAX_STEPS", lambda v: v >= 1, "an integer >= 1"),
        "max_cost_usd": ("MAX_COST_USD", lambda v: math.isfinite(v) and v > 0, "a finite number > 0"),
        "tool_timeout_s": ("TOOL_TIMEOUT_S", lambda v: math.isfinite(v) and v > 0, "a finite number > 0"),
        "model_retries": ("MODEL_RETRIES", lambda v: v >= 0, "an integer >= 0"),
    }
    for field, value in optional.items():
        var, ok, wanted = checks[field]
        if not ok(value):
            raise ValueError(f"Invalid value for {var} in .env: {values[var]!r} (must be {wanted})")
    if judge_model := (values.get("JUDGE_MODEL") or "").strip():
        optional["judge_model"] = judge_model
    return Settings(
        base_url=str(values["OPENAI_BASE_URL"]),
        api_key=str(values["OPENAI_API_KEY"]),
        model=str(values["MODEL"]),
        **optional,
    )
