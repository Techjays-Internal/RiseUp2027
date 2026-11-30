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

PROJECTS_DIR = ROOT / os.getenv("CIA_PROJECTS_DIR", "data/projects")
NOTICES_DIR = ROOT / "data" / "notices"
TRACES_DIR = ROOT / "traces"
EVALS_DIR = ROOT / "evals"
