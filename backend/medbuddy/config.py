"""Settings read from the repo-root .env file. Keys never live in code."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
TRACES_DIR = ROOT_DIR / "traces"

load_dotenv(ROOT_DIR / ".env")


def _float(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "")
MAX_STEPS = int(_float("MAX_STEPS", 10))
# Optional: price per 1M tokens, so traces can show a cost per run.
PRICE_IN_PER_1M = _float("PRICE_IN_PER_1M", 0)
PRICE_OUT_PER_1M = _float("PRICE_OUT_PER_1M", 0)
