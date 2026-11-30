import os

from dotenv import load_dotenv

load_dotenv()

# Any OpenAI-compatible endpoint. Default: the local SubAPI gateway, which runs on a Claude subscription.
BASE_URL = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1")
API_KEY = os.getenv("OPENAI_API_KEY", "local-dev")
MODEL = os.getenv("RECOVA_MODEL", "claude")
# Hard cap on model calls the agent may make to answer one borrower message.
MAX_STEPS = int(os.getenv("RECOVA_MAX_STEPS", "8"))
TRACE_DIR = os.getenv("RECOVA_TRACE_DIR", "traces")
