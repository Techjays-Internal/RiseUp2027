import os

from dotenv import load_dotenv

load_dotenv()


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


# Any OpenAI-compatible endpoint. Default: the local SubAPI gateway, which runs on a Claude subscription.
BASE_URL = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1")
API_KEY = os.getenv("OPENAI_API_KEY", "local-dev")
MODEL = os.getenv("RECOVA_MODEL", "claude")
# Optional second endpoint, tried when the first one is down after all retries.
FALLBACK_BASE_URL = os.getenv("RECOVA_FALLBACK_BASE_URL", "")
FALLBACK_API_KEY = os.getenv("RECOVA_FALLBACK_API_KEY", "")
FALLBACK_MODEL = os.getenv("RECOVA_FALLBACK_MODEL", MODEL)

# --- model calls: our own deadline and retry policy (the client's own retries are off)
MODEL_TIMEOUT_S = _f("RECOVA_MODEL_TIMEOUT_S", 90)
MODEL_RETRIES = int(os.getenv("RECOVA_MODEL_RETRIES", "3"))
RETRY_BASE_S = _f("RECOVA_RETRY_BASE_S", 1.0)

# --- tools
TOOL_TIMEOUT_S = _f("RECOVA_TOOL_TIMEOUT_S", 5)
TOOL_RETRIES = int(os.getenv("RECOVA_TOOL_RETRIES", "2"))  # read-only tools only
TOOL_RESULT_MAX_CHARS = int(os.getenv("RECOVA_TOOL_RESULT_MAX_CHARS", "4000"))

# --- budgets
# Hard cap on model calls the agent may make to answer one borrower message.
MAX_STEPS = int(os.getenv("RECOVA_MAX_STEPS", "8"))
# Hard caps for a whole call.
MAX_CALL_MODEL_CALLS = int(os.getenv("RECOVA_MAX_CALL_MODEL_CALLS", "40"))
MAX_CALL_COST_USD = _f("RECOVA_MAX_CALL_COST_USD", 0.50)
# Identical tool calls (same name and arguments) allowed in one turn before the turn is stopped.
MAX_REPEATS = int(os.getenv("RECOVA_MAX_REPEATS", "2"))

# --- cost: API-equivalent price per million tokens (the gateway is a subscription, so this is an estimate).
# Default: Claude Sonnet 5.5, $2 in / $10 out.
PRICE_IN_PER_MTOK = _f("RECOVA_PRICE_IN_PER_MTOK", 2.0)
PRICE_OUT_PER_MTOK = _f("RECOVA_PRICE_OUT_PER_MTOK", 10.0)

# --- context: estimated tokens of conversation history (system prompt and tools not counted)
# above which the oldest turns are replaced by a state summary.
CONTEXT_BUDGET_TOKENS = int(os.getenv("RECOVA_CONTEXT_BUDGET_TOKENS", "6000"))
KEEP_RECENT_TURNS = int(os.getenv("RECOVA_KEEP_RECENT_TURNS", "2"))

# --- state and traces
TRACE_DIR = os.getenv("RECOVA_TRACE_DIR", "traces")
STATE_DIR = os.getenv("RECOVA_STATE_DIR", "state")
# Fault injection for manual testing, e.g. "get_account:raise,model:down". See recova/harness.py.
FAULTS = os.getenv("RECOVA_FAULTS", "")
# Week 3 eval check: RECOVA_WEAKEN=1 turns the harness guards off (no retries, holds, loop or injection checks,
# no nudges), so the evals can show they notice a weaker agent.
WEAKEN = os.getenv("RECOVA_WEAKEN", "") not in ("", "0")


def endpoints() -> list[tuple[str, str, str, str]]:
    """(name, base_url, api_key, model) in the order they are tried."""
    eps = [("primary", BASE_URL, API_KEY, MODEL)]
    if FALLBACK_BASE_URL:
        eps.append(("fallback", FALLBACK_BASE_URL, FALLBACK_API_KEY or "none", FALLBACK_MODEL))
    return eps
