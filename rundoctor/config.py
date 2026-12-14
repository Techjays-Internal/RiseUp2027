"""Paths and settings. All LLM settings come from .env (never hard-coded)."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# The only data the agent's tools may read. RUNDOCTOR_RUNS_DIR points it elsewhere (used by the
# harness checks to run the agent on deliberately broken copies of runs).
RUNS_DIR = Path(os.environ.get("RUNDOCTOR_RUNS_DIR") or ROOT / "data" / "runs")
# Input the operator uploads in the UI, turned into run folders RUN-8NNN by the log adapter.
UPLOADS_DIR = Path(os.environ.get("RUNDOCTOR_UPLOADS_DIR") or ROOT / "uploads")
LABELS_DIR = ROOT / "data" / "labels"  # hidden ground truth: evals only, never the agent
TRACES_DIR = ROOT / "traces"

# Agent limits and thresholds (explained in DECISIONS.md)
CONFIDENCE_OK = 0.80          # at or above this, stop and answer
MIN_CONFIDENCE = 0.50         # below this at the end, answer INSUFFICIENT_EVIDENCE
MAX_INVESTIGATE_STEPS = 4     # tool calls allowed in the log-only Investigate loop
MAX_RETRIEVE_ROUNDS = 2       # screenshot retrieval rounds
MAX_SCREENSHOTS_PER_ROUND = 2
MAX_REPEAT_CALLS = 2          # a repeated call gets a warning once; the 2nd repeat ends the loop
MAX_ERROR_STREAK = 2          # this many tool errors in a row ends the Investigate loop

# Per-run budget (Week 2 Thursday guardrails). Checked before every model call and every tool
# call; when one is used up the agent stops cleanly and answers with what it has (or
# INSUFFICIENT_EVIDENCE). Normal runs use ~3 model calls, ~2 tool calls and ~$0.04
# (golden set, 2026-12-09), so these leave room for 2 operator rounds but stop a runaway.
MAX_LLM_CALLS_PER_RUN = int(os.environ.get("RUNDOCTOR_MAX_LLM_CALLS", "12"))
MAX_TOOL_CALLS_PER_RUN = int(os.environ.get("RUNDOCTOR_MAX_TOOL_CALLS", "12"))
MAX_COST_PER_RUN_USD = float(os.environ.get("RUNDOCTOR_MAX_COST_USD", "0.20"))
MAX_GRAPH_STEPS = 40          # LangGraph's recursion limit: a last backstop, counted in nodes

# Timeouts and retries on external calls (Week 2 harness; numbers explained in DECISIONS.md).
# Model calls: p50 7 s, p95 13 s, max 17 s over 352 calls in Week 1-2 traces.
LLM_TIMEOUT_S = 60            # one model call
LLM_ATTEMPTS = 3              # 1 try + 2 retries, only on connection errors, timeouts, 429, 5xx
OCR_TIMEOUT_S = 20            # Tesseract on one screenshot (normally ~0.4 s); the process is killed
TOOL_TIMEOUT_S = 30           # backstop for any tool call that hangs
TOOL_ATTEMPTS = 2             # 1 try + 1 retry, only for errors marked retryable (OCR timeout)
RETRY_BASE_DELAY_S = 1.0      # backoff: 1 s, 2 s, 4 s ... plus up to 25% jitter

# Estimated cost. Calls through SubAPI are not billed per use, so cost = tokens x the public
# list price of the model behind the alias (USD per million tokens). The "claude" alias runs
# Claude Sonnet 5.5: $2 in / $10 out (Anthropic pricing page, checked 2026-12-07).
PRICE_IN_PER_MTOK = float(os.environ.get("LLM_PRICE_IN_PER_MTOK", "2.0"))
PRICE_OUT_PER_MTOK = float(os.environ.get("LLM_PRICE_OUT_PER_MTOK", "10.0"))

# Other aliases used only for comparison runs in the evals (--model), so their cost is right too.
# Claude Haiku 5.5, checked 2026-12-16. An alias that isn't here uses the .env prices above.
OTHER_PRICES = {"claude/haiku": (0.10, 0.50)}


def prices(model: str | None = None) -> tuple[float, float]:
    """(input, output) list price in USD per million tokens for a SubAPI alias."""
    return OTHER_PRICES.get(model or "", (PRICE_IN_PER_MTOK, PRICE_OUT_PER_MTOK))


def estimate_cost(input_tokens: int, output_tokens: int, model: str | None = None) -> float:
    """Estimated USD cost of one model call at list price."""
    price_in, price_out = prices(model)
    return round((input_tokens * price_in + output_tokens * price_out) / 1e6, 6)


def disabled_tools() -> set[str]:
    """Tools switched off on purpose, to check that the evals notice a weaker agent
    (run_evals --disable-tool). Empty in normal use."""
    return set(filter(None, os.environ.get("RUNDOCTOR_DISABLE_TOOLS", "").split(",")))


class ConfigError(Exception):
    pass


def llm_settings() -> dict:
    """Return base_url, api_key and model from .env, or raise a clear ConfigError."""
    keys = ["LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"]
    missing = [k for k in keys if not os.environ.get(k)]
    if missing:
        raise ConfigError(f"Missing {', '.join(missing)} in .env. Run: cp .env.example .env")
    return {
        "base_url": os.environ["LLM_BASE_URL"],
        "api_key": os.environ["LLM_API_KEY"],
        "model": os.environ["LLM_MODEL"],
    }
