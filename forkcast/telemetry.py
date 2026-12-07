"""Per-session numbers and structured logs.

SessionStats counts what happened in one live session (tool latency, where calorie numbers
came from, guardrail slips, red flags, time to Forkcast's first word) and nothing it said:
no transcript text and no camera frames ever reach it. Log its summary() at the end of a
session as extra fields: log.info("session summary", extra=stats.summary()).

configure_logging("json") (FORKCAST_LOG_FORMAT=json) writes one JSON object per line.
"""

import json
import logging
import statistics
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime

from forkcast.clock import Clock
from forkcast.ids import user_ref

TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class SessionStats:
    def __init__(self, session_id: str, user_id: str, clock: Clock):
        self.session_id = session_id
        self.user_id = user_id
        self.clock = clock
        self.started = clock.now()
        self._first_audio: datetime | None = None
        self._heard = 0
        self._said = 0
        self._calls: dict[str, int] = Counter()
        self._pending: dict[str, deque[datetime]] = defaultdict(deque)
        self._latency_ms: dict[str, list[int]] = defaultdict(list)
        self._sources: Counter[str] = Counter()
        self._violations: Counter[str] = Counter()
        self._red_flags: Counter[str] = Counter()
        self._mic: str | None = None

    def _ms_since(self, then: datetime) -> int:
        return round((self.clock.now() - then).total_seconds() * 1000)

    def tool_call(self, name: str) -> None:
        self._calls[name] += 1
        self._pending[name].append(self.clock.now())

    def tool_result(self, name: str, response: dict) -> None:
        """Pairs with the oldest open call of the same tool (first in, first out)."""
        if self._pending[name]:
            self._latency_ms[name].append(self._ms_since(self._pending[name].popleft()))
        else:
            self._calls[name] += 1  # its call was never seen; still count it
        if name == "lookup_nutrition" and isinstance(response, dict):
            items = response.get("items")
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict) and item.get("source"):
                    self._sources[str(item["source"])] += 1

    def agent_audio(self) -> None:
        if self._first_audio is None:
            self._first_audio = self.clock.now()

    def heard(self) -> None:
        self._heard += 1

    def said(self) -> None:
        self._said += 1

    def violation(self, kind: str) -> None:
        self._violations[kind] += 1

    def red_flag(self, kind: str) -> None:
        self._red_flags[kind] += 1

    def mic(self, summary: str) -> None:
        self._mic = summary

    def summary(self) -> dict:
        def seconds(td) -> float:
            return round(td.total_seconds(), 3)

        tools = {}
        for name, count in self._calls.items():
            ms = self._latency_ms.get(name)
            tools[name] = {
                "count": count,
                "p50_ms": round(statistics.median(ms)) if ms else None,
                "max_ms": max(ms) if ms else None,
            }
        return {
            "session_id": self.session_id,
            "user": user_ref(self.user_id),
            "duration_s": seconds(self.clock.now() - self.started),
            "time_to_first_audio_s": (
                seconds(self._first_audio - self.started) if self._first_audio else None
            ),
            "heard": self._heard,
            "said": self._said,
            "tools": tools,
            "lookup_sources": dict(self._sources),
            "violations": dict(self._violations),
            # A count only: which red flag it was (chest pain, self-harm, ...) is health data.
            "red_flags": sum(self._red_flags.values()),
            "mic": self._mic,
        }


# Attributes every LogRecord has; anything else on a record came from `extra`.
_RECORD_FIELDS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, message, then any `extra` fields."""

    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _RECORD_FIELDS:
                out.setdefault(key, value)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        if record.stack_info:
            out["stack"] = self.formatStack(record.stack_info)
        return json.dumps(out, default=str, ensure_ascii=False)


def configure_logging(fmt: str = "text") -> None:
    """Send logs to stderr at INFO, as JSON lines when fmt is "json", else as plain text.

    Replaces the root logger's handlers, so calling it again switches format cleanly.
    """
    handler = logging.StreamHandler()
    json_lines = fmt.strip().lower() == "json"
    handler.setFormatter(JsonFormatter() if json_lines else logging.Formatter(TEXT_FORMAT))
    root = logging.getLogger()
    for old in root.handlers[:]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(logging.INFO)
