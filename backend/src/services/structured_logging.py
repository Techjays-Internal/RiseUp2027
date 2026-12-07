"""Structured logging for FundLens AI (Week 2 Day 4), on the standard `logging` module.

- `log_event(logger, event, **fields)` emits one record with consistent fields:
  timestamp, level, event, run_id, component, operation, duration_ms, status,
  error_category, error_type, retry_attempt, tool_name (+ a few event-specific extras).
- `JsonFormatter` renders each record as one JSON object per line; `TextFormatter` renders the
  same fields as a compact human-readable line (the CLI default).
- `run_id` comes from a context variable (`log_context`), so every line logged during a run,
  including the retry helper's, carries the run id without passing it around. Context variables
  are per thread/task, so concurrent runs do not mix ids.
- Redaction happens in the formatter, for every record: values of sensitive keys, registered secret
  values (API keys from Settings), `apikey=`/`token=` query parameters, Bearer tokens and `sk-` keys
  are replaced by "***"; long strings and lists are truncated. Records never include prompts or raw
  provider bodies by construction, and redaction is the second line of defence.
"""

import json
import logging
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

STANDARD_FIELDS = ("timestamp", "level", "event", "run_id", "component", "operation", "duration_ms", "status",
                   "error_category", "error_type", "retry_attempt", "tool_name")
MAX_STRING = 300
MAX_ITEMS = 20
REDACTED = "***"

_run_id: ContextVar[str | None] = ContextVar("log_run_id", default=None)
_secrets: set[str] = set()

_SENSITIVE_KEY = re.compile(r"^(api[_-]?key|apikey|authorization|auth|access[_-]?token|auth[_-]?token|bearer|"
                            r"secret|client[_-]?secret|password|passwd|credentials?|cookie|.*_api_key|.*_secret)$",
                            re.IGNORECASE)
_SECRET_PATTERNS = [
    (re.compile(r"(?i)\b(api[_-]?key|apikey|access[_-]?token|token|key)=([^&\s\"',;]+)"), r"\1=" + REDACTED),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]+"), "Bearer " + REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}"), "sk-" + REDACTED),
]


def register_secret(value: str | None) -> None:
    """Never let this exact value appear in a log line (API keys from Settings)."""
    if isinstance(value, str) and len(value.strip()) >= 4:
        _secrets.add(value.strip())


def register_settings_secrets(settings) -> None:
    for name in ("openai_api_key", "alpha_vantage_api_key"):
        register_secret(getattr(settings, name, None))


def _redact_text(text: str) -> str:
    for secret in sorted(_secrets, key=len, reverse=True):
        text = text.replace(secret, REDACTED)
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text if len(text) <= MAX_STRING else text[:MAX_STRING] + f"...({len(text)} chars)"


def redact(value, key: str | None = None):
    """Return a copy of `value` that is safe to log."""
    if key is not None and _SENSITIVE_KEY.match(key) and value not in (None, ""):
        return REDACTED
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in list(value.items())[:MAX_ITEMS * 2]}
    if isinstance(value, (list, tuple)):
        items = [redact(v) for v in list(value)[:MAX_ITEMS]]
        if len(value) > MAX_ITEMS:
            items.append(f"...({len(value)} items)")
        return items
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _redact_text(str(value))


@contextmanager
def log_context(run_id: str | None):
    """Attach `run_id` to every structured log line emitted inside the block (this thread/task)."""
    token = _run_id.set(run_id)
    try:
        yield
    finally:
        _run_id.reset(token)


def current_run_id() -> str | None:
    return _run_id.get()


def log_event(logger: logging.Logger, event: str, level: int = logging.INFO, message: str | None = None,
              **fields) -> None:
    """Emit one structured record. `message` is an optional human-readable text (kept for text logs)."""
    if logger.isEnabledFor(level):
        logger.log(level, message or event, extra={"structured": {"event": event, **fields}})


def _payload(record: logging.LogRecord) -> dict:
    fields = dict(getattr(record, "structured", None) or {})
    payload = {
        "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
        "level": record.levelname,
        "event": fields.pop("event", "log"),
        "run_id": fields.pop("run_id", None) or _run_id.get(),
        "logger": record.name,
    }
    for name in STANDARD_FIELDS[4:]:
        if name in fields:
            payload[name] = fields.pop(name)
    payload.update(fields)
    if payload["event"] == "log" or record.msg != payload["event"]:
        payload["message"] = record.getMessage()
    if record.exc_info and record.exc_info[0] is not None:
        payload["exception_type"] = record.exc_info[0].__name__  # never the traceback or its locals
    return {k: redact(v, k) for k, v in payload.items() if v is not None}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(_payload(record), ensure_ascii=False, default=str, separators=(",", ":"))


class TextFormatter(logging.Formatter):
    """Same fields as JSON, as one readable line: `HH:MM:SS LEVEL event key=value ...`."""

    def format(self, record: logging.LogRecord) -> str:
        payload = _payload(record)
        time_part = payload.pop("timestamp")[11:19]
        head = f"{time_part} {payload.pop('level'):<7} {payload.pop('event')}"
        payload.pop("logger", None)
        message = payload.pop("message", None)
        parts = [f"{k}={json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}"
                 for k, v in payload.items()]
        return " ".join([head, *parts] + ([f"| {message}"] if message else []))


_HANDLER_NAME = "fundlens-structured"


def setup_logging(log_format: str = "text", level: int = logging.WARNING, stream=None, settings=None) -> logging.Handler:
    """Install one structured handler on the root logger (idempotent; replaces a previous one)."""
    if settings is not None:
        register_settings_secrets(settings)
    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler.get_name() == _HANDLER_NAME:
            root.removeHandler(handler)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(JsonFormatter() if log_format == "json" else TextFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    return handler
