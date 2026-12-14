"""All settings come from .env so the model and paths can change without code edits."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "local-dev")
LLM_MODEL = os.getenv("LLM_MODEL", "claude")
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "180"))

# Hard cap on agent steps per run, so a confused model can never loop forever.
MAX_STEPS = int(os.getenv("CIA_MAX_STEPS", "30"))
# How many files the judge may open for extra context per project.
MAX_FILE_READS_PER_PROJECT = int(os.getenv("CIA_MAX_FILE_READS", "3"))
# Parallel judge calls (subAPI runs 2 CLI processes at once by default).
JUDGE_WORKERS = int(os.getenv("CIA_JUDGE_WORKERS", "2"))
# Largest notice accepted (bytes). Real notices are a few KB; this stops a wrong file from
# burning tokens.
MAX_NOTICE_BYTES = int(os.getenv("CIA_MAX_NOTICE_BYTES", "50000"))

# Price per million tokens, used to show an API-equivalent cost per step and per run.
# Defaults: Claude Sonnet 5.5 list price ($2 in / $10 out, Anthropic pricing, Dec 2026).
# subAPI runs on a subscription, so this is an estimate of what the same run would cost on
# the paid API, not a bill. Change both values in .env when the model changes.
PRICE_IN_PER_MTOK = float(os.getenv("CIA_PRICE_IN_PER_MTOK", "2.0"))
PRICE_OUT_PER_MTOK = float(os.getenv("CIA_PRICE_OUT_PER_MTOK", "10.0"))

# Per-run budget: the run stops cleanly (remaining projects -> NEEDS_REVIEW) when either is hit.
# A normal run uses about 6 model calls and $0.06, so these leave roughly 8x headroom.
MAX_LLM_CALLS = int(os.getenv("CIA_MAX_LLM_CALLS", "40"))
MAX_COST_USD = float(os.getenv("CIA_MAX_COST_USD", "0.50"))
# Largest conversation (characters) sent to the model; older tool results are dropped first.
MAX_CONTEXT_CHARS = int(os.getenv("CIA_MAX_CONTEXT_CHARS", "120000"))

# Longest a single tool call may take before it is reported as timed out.
TOOL_TIMEOUT_S = float(os.getenv("CIA_TOOL_TIMEOUT_S", "10"))

# Eval-only switch to weaken the agent on purpose (comma-separated tool names, e.g.
# "read_dependencies"): proves the evals notice when a tool is missing. Empty in normal use.
DISABLED_TOOLS = {t.strip() for t in os.getenv("CIA_DISABLED_TOOLS", "").split(",") if t.strip()}

PROJECTS_DIR = ROOT / os.getenv("CIA_PROJECTS_DIR", "data/projects")
NOTICES_DIR = ROOT / "data" / "notices"
TRACES_DIR = ROOT / "traces"
EVALS_DIR = ROOT / "evals"
REPORTS_DIR = ROOT / "reports"
