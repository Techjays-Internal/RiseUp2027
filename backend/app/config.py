"""Static configuration from .env plus defaults for runtime-editable settings."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Vision / LLM: any OpenAI-compatible Chat Completions endpoint (Gemini, OpenAI, SubAPI).
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash")
JUDGE_MODEL = os.getenv("JUDGE_MODEL") or LLM_MODEL  # evals: LLM-as-judge for summaries (evals/judge.py)
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "4"))  # SDK retries 429/5xx with backoff (honours Retry-After)
# Strict tool schemas (OpenAI "strict": true). Gateways that emulate tool calling (SubAPI) reject it: set false.
LLM_STRICT_TOOLS = os.getenv("LLM_STRICT_TOOLS", "true").lower() in ("1", "true", "yes")

# Photo reading can use a different endpoint (e.g. SubAPI for text + the agent, Gemini for images, since SubAPI
# accepts text-only content). Each VISION_* falls back to the matching LLM_* when unset.
VISION_BASE_URL = os.getenv("VISION_BASE_URL") or LLM_BASE_URL
VISION_API_KEY = os.getenv("VISION_API_KEY") or LLM_API_KEY
VISION_MODEL = os.getenv("VISION_MODEL") or LLM_MODEL
# Tried in order when the main vision model is overloaded (503), rate-limited, out of quota or unreachable.
VISION_FALLBACK_MODELS = [m.strip() for m in os.getenv("VISION_FALLBACK_MODELS", "gemini-3.5-flash").split(",") if m.strip()]
VISION_MAX_RETRIES = int(os.getenv("VISION_MAX_RETRIES", "1"))  # per model, before moving to the next one

# Cost per 1M tokens (USD) for the trace and the budget. Defaults: Gemini 3.8 Flash introductory paid-tier rates
# as listed by third-party trackers (Dec 2026, through 31 Dec 2026; they double from 1 Jan 2027) - check
# https://ai.google.dev/pricing and override for your model/provider.
LLM_PRICE_INPUT_PER_M = float(os.getenv("LLM_PRICE_INPUT_PER_M", "0.75"))
LLM_PRICE_OUTPUT_PER_M = float(os.getenv("LLM_PRICE_OUTPUT_PER_M", "3.75"))

# Agent harness: per-run budgets, tool timeouts/retries, context budget.
AGENT_MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "20"))            # model turns per run
AGENT_MAX_COST_USD = float(os.getenv("AGENT_MAX_COST_USD", "0.10"))  # stop cleanly when the run costs more
AGENT_CONTEXT_TOKENS = int(os.getenv("AGENT_CONTEXT_TOKENS", "6000"))  # compact old tool results above this
TOOL_TIMEOUT_SECONDS = float(os.getenv("TOOL_TIMEOUT_SECONDS", "20"))
TOOL_RETRIES = int(os.getenv("TOOL_RETRIES", "2"))                   # extra attempts after the first
MCP_TIMEOUT_SECONDS = float(os.getenv("MCP_TIMEOUT_SECONDS", "30"))
MCP_CHECKOUT_TIMEOUT_SECONDS = float(os.getenv("MCP_CHECKOUT_TIMEOUT_SECONDS", "90"))

# Swiggy Instamart MCP
SWIGGY_MCP_URL = os.getenv("SWIGGY_MCP_URL", "https://mcp.swiggy.com/im")
BACKEND_PUBLIC_URL = os.getenv("BACKEND_PUBLIC_URL", "http://localhost:8137").rstrip("/")
OAUTH_REDIRECT_URI = f"{BACKEND_PUBLIC_URL}/oauth/callback"
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5187").rstrip("/")
TRACKING_POLL_SECONDS = max(10, int(os.getenv("TRACKING_POLL_SECONDS", "30")))

# Telegram bot (optional): photos + extra items in, cart + Confirm buttons out
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_ALLOWED_CHAT_IDS = [
    int(x) for x in os.getenv("TELEGRAM_ALLOWED_CHAT_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()
]


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def _float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


# Defaults for settings that can be changed at runtime from the dashboard (persisted in SQLite).
DEFAULT_WATCHLIST = [
    {
        "id": "coca-cola",
        "name": "Coca-Cola bottle",
        "search_query": os.getenv("PRODUCT_QUERY", "coca cola"),
        "match": "coca, coke",
        "exclude": "combo, zero, diet, &",
        "size": os.getenv("BOTTLE_SIZE", "750 ml"),
        "units_per_pack": 1,
        "target": _int("TARGET_INVENTORY", 3),
        "threshold": _int("REORDER_THRESHOLD", 1),
        "mock_count": 3,
    },
]

DEFAULT_SETTINGS: dict = {
    "mode": os.getenv("APP_MODE", "simulation"),  # simulation | live
    "vision_provider": os.getenv("VISION_PROVIDER", "llm"),  # llm | mock
    # Restock agent engine: llm = Pydantic AI | raw = hand-written loop + LLM | rules = no LLM (rule policy)
    "product_selection": os.getenv("PRODUCT_SELECTION", "llm"),
    # Which product wins when several fit: balanced | cheapest | top_rated | fastest (app/core/matching.py).
    # A priority in the user's own message ('cheapest', 'best rated', 'urgent') overrides it for that order.
    "product_priority": os.getenv("PRODUCT_PRIORITY", "balanced"),
    "watchlist": DEFAULT_WATCHLIST,  # the grocery items the agent keeps stocked
    "consecutive_required": _int("CONSECUTIVE_LOW_REQUIRED", 3),
    "manual_scan_confirms": os.getenv("MANUAL_SCAN_CONFIRMS", "true").lower() == "true",
    "min_confidence": _float("MIN_CONFIDENCE", 0.7),
    "max_order_value": _float("MAX_ORDER_VALUE", 500),
    "swiggy_address_id": os.getenv("SWIGGY_ADDRESS_ID", ""),
    "swiggy_address_label": "",
    # Simulation helpers
    "auto_checkout_simulation": False,  # simulation: place mock orders without a confirmation click
    # Live: place real orders automatically with Pay on Delivery (standing instruction). Off by default because
    # Swiggy's checkout tool asks for explicit user confirmation per order.
    "auto_checkout_live": os.getenv("AUTO_CHECKOUT_LIVE", "false").lower() == "true",
    "auto_checkout_delay_seconds": _int("AUTO_CHECKOUT_DELAY_SECONDS", 60),
    "mock_checkout_outcome": "success",  # success | ambiguous | rejected | duplicate
}

SETTING_CHOICES = {
    "mode": {"simulation", "live"},
    "vision_provider": {"llm", "mock"},
    "product_selection": {"llm", "raw", "rules"},
    "product_priority": {"balanced", "cheapest", "top_rated", "fastest"},
    "mock_checkout_outcome": {"success", "ambiguous", "rejected", "duplicate"},
}
