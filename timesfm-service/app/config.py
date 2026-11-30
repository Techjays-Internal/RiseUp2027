from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: compose passes unset .env values as "" (e.g. TIMESFM_TORCH_THREADS=); treat as unset.
    model_config = SettingsConfigDict(env_prefix="TIMESFM_", extra="ignore", env_ignore_empty=True)

    checkpoint: str = "google/timesfm-2.5-200m-pytorch"
    max_context: int = 1024  # history points used per series (multiple of the 32-step patch)
    max_horizon: int = 128  # longest forecast allowed (multiple of the 128-step output patch)
    max_series: int = 500  # per request
    torch_threads: int | None = None  # None = PyTorch default (all cores)


settings = Settings()
