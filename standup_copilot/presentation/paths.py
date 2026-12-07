"""Default data locations, anchored at the project root (not the cwd) so the CLI
and the UI always agree. Env overrides (shell or .env) win."""
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _resolve(env_name: str, default: str) -> Path:
    load_dotenv()  # override=False: a real environment variable wins over .env
    return Path(os.getenv(env_name) or PROJECT_ROOT / default).expanduser()


def meetings_dir() -> Path:
    return _resolve("STANDUP_MEETINGS_DIR", "data_store/meetings")


def ledger_path() -> Path:
    return _resolve("STANDUP_INGEST_LEDGER", "data_store/ingest.db")


def trace_dir() -> Path:
    return PROJECT_ROOT / "traces"


def eval_results_dir() -> Path:
    return _resolve("STANDUP_EVAL_RESULTS", "evals/results")


def projects_path() -> Path:
    """Which project each meeting series belongs to (the user's confirmed choices)."""
    return _resolve("STANDUP_PROJECTS", "data_store/projects.json")


def feedback_log_path() -> Path:
    """The owner's verdicts on agent output (accept/reject closes, edits)."""
    return _resolve("STANDUP_FEEDBACK_LOG", "data_store/feedback.jsonl")


def reminder_log_path() -> Path:
    return _resolve("STANDUP_REMINDER_LOG", "data_store/reminders.db")


def ingest_lock_path() -> Path:
    """The ingest run lock lives next to the ledger it protects."""
    return ledger_path().parent / "ingest.lock"


def env_file() -> Path:
    """The .env the Settings tab writes (STANDUP_ENV_FILE overrides; shell only)."""
    return Path(os.getenv("STANDUP_ENV_FILE") or PROJECT_ROOT / ".env").expanduser()


def archive_path() -> Path:
    """The research archive: every processed transcript, full-text indexed."""
    return _resolve("STANDUP_ARCHIVE", "data_store/archive.db")
