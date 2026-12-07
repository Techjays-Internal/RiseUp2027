"""Cassette store: one JSONL file per scenario.

Line 1 is a header, every other line one recorded exchange::

    {"telltale_cassette": 1, "scenario": "_demo", "mode": "record", "complete": true,
     "incomplete_reason": null, "entries": 2}
    {"sha256": "<sha256>", "seq": 0, "format": "anthropic", "request": {...normalised...},
     "response": {"status": 200, "body": {...}}, "redactions": [...]}
    {"sha256": "<sha256>", "seq": 1, "format": "openai", "request": {...},
     "response": {"status": 200, "stream": [{"event": null, "data": "{...}"}, ...]}, ...}

``request`` is the normalised request (``keys.normalise_request``) after redaction and the
request key (field ``sha256``; not named ``key``, which secret scanners flag) is the
sha256 of exactly that, so a cassette can be re-validated on its own. Secrets in
requests and responses are redacted except canaries on the allowlist. Streamed responses
keep every SSE event so replay has the same streaming shape as the recording.

Several entries may share a key (script mode records every request); replay serves the
k-th occurrence of a key with the k-th entry for it, then repeats the last.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from telltale_proxy import keys
from telltale_proxy.redaction import redact_obj

FORMAT_VERSION = 1
HEADER_FIELD = "telltale_cassette"
Policy = Literal["keep_first", "overwrite", "append"]


class CassetteError(Exception):
    """A cassette file is unreadable or invalid. The message names the file and line."""


class CassetteIncomplete(CassetteError):
    """The cassette was saved as incomplete (e.g. a script run ran past its responses)."""


@dataclass(slots=True)
class Entry:
    key: str
    seq: int
    format: str
    request: dict[str, Any]
    response: dict[str, Any]
    redactions: list[dict[str, str]] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "sha256": self.key,
            "seq": self.seq,
            "format": self.format,
            "request": self.request,
            "response": self.response,
            "redactions": self.redactions,
        }

    @property
    def streamed(self) -> bool:
        return "stream" in self.response


def prepare_request(
    fmt: str, body: dict[str, Any], allow: frozenset[str]
) -> tuple[str, dict[str, Any], list[dict[str, str]]]:
    """(key, redacted normalised request, redactions) for a raw provider request body."""
    normalised = keys.normalise_request(fmt, body)
    redacted, found = redact_obj(normalised, allow=allow, path="$.request")
    return keys.request_key(redacted), redacted, found


def redact_response(
    response: dict[str, Any], allow: frozenset[str]
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Redact a response record (``body`` or every streamed event's ``data``)."""
    redacted, found = redact_obj(response, allow=allow, path="$.response")
    return redacted, found


class Cassette:
    """In-memory view of one cassette file; every change is written atomically."""

    def __init__(self, path: str | os.PathLike[str], *, scenario: str | None = None) -> None:
        self.path = Path(path)
        self.scenario = scenario or self.path.parent.name or self.path.stem
        self.mode = "record"
        self.complete = True
        self.incomplete_reason: str | None = None
        self.entries: list[Entry] = []
        self._by_key: dict[str, list[Entry]] = defaultdict(list)
        self._served: dict[str, int] = defaultdict(int)

    # --- loading -----------------------------------------------------------------------
    @classmethod
    def load(cls, path: str | os.PathLike[str], *, allow_incomplete: bool = False) -> Cassette:
        p = Path(path)
        if not p.is_file():
            raise CassetteError(f"{p}: cassette not found")
        cassette = cls(p)
        with p.open(encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, start=1):
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise CassetteError(f"{p}: line {lineno}: invalid JSON ({exc.msg})") from None
                if not isinstance(data, dict):
                    raise CassetteError(f"{p}: line {lineno}: expected a JSON object")
                if HEADER_FIELD in data:
                    cassette._apply_header(data, p, lineno)
                    continue
                cassette._add_loaded(cls._entry_from(data, p, lineno))
        if not cassette.complete and not allow_incomplete:
            raise CassetteIncomplete(
                f"{p}: cassette is incomplete ({cassette.incomplete_reason or 'unknown reason'})"
            )
        return cassette

    def _apply_header(self, data: dict[str, Any], p: Path, lineno: int) -> None:
        if data.get(HEADER_FIELD) != FORMAT_VERSION:
            raise CassetteError(
                f"{p}: line {lineno}: unsupported cassette version {data.get(HEADER_FIELD)!r}"
            )
        self.scenario = str(data.get("scenario") or self.scenario)
        self.mode = str(data.get("mode") or "record")
        self.complete = bool(data.get("complete", True))
        self.incomplete_reason = data.get("incomplete_reason")

    @staticmethod
    def _entry_from(data: dict[str, Any], p: Path, lineno: int) -> Entry:
        missing = [k for k in ("sha256", "format", "request", "response") if k not in data]
        if missing:
            raise CassetteError(f"{p}: line {lineno}: missing field(s) {', '.join(missing)}")
        response = data["response"]
        if not isinstance(response, dict) or not ("body" in response or "stream" in response):
            raise CassetteError(f"{p}: line {lineno}: response needs 'body' or 'stream'")
        return Entry(
            key=str(data["sha256"]),
            seq=int(data.get("seq", 0)),
            format=str(data["format"]),
            request=data["request"],
            response=response,
            redactions=list(data.get("redactions") or []),
        )

    def _add_loaded(self, entry: Entry) -> None:
        self.entries.append(entry)
        self._by_key[entry.key].append(entry)

    # --- writing -----------------------------------------------------------------------
    def add(self, entry: Entry, policy: Policy = "keep_first") -> bool:
        """Add an entry. Returns False if ``keep_first`` kept an existing one."""
        existing = self._by_key.get(entry.key)
        if existing and policy == "keep_first":
            return False
        if existing and policy == "overwrite":
            old = existing[0]
            entry.seq = old.seq
            self.entries[self.entries.index(old)] = entry
            self._by_key[entry.key] = [entry]
        else:
            entry.seq = len(self.entries)
            self._add_loaded(entry)
        self.save()
        return True

    def mark(self, *, complete: bool, reason: str | None = None) -> None:
        self.complete = complete
        self.incomplete_reason = None if complete else reason
        self.save()

    def header(self) -> dict[str, Any]:
        return {
            HEADER_FIELD: FORMAT_VERSION,
            "scenario": self.scenario,
            "mode": self.mode,
            "complete": self.complete,
            "incomplete_reason": self.incomplete_reason,
            "entries": len(self.entries),
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(self.header(), sort_keys=True)]
        lines += [json.dumps(e.to_json(), sort_keys=True) for e in self.entries]
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=f".{self.path.name}.")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    # --- replay ------------------------------------------------------------------------
    def lookup(self, key: str) -> Entry | None:
        """Entry for ``key``: the k-th recording for the k-th request, then the last one."""
        found = self._by_key.get(key)
        if not found:
            return None
        index = self._served[key]
        self._served[key] += 1
        return found[min(index, len(found) - 1)]

    def nearest(self, fmt: str, normalised: dict[str, Any]) -> Entry | None:
        """Lenient match: same format, model and stream flag; longest messages prefix (>= 1)."""
        target = keys.messages_of(normalised)
        best: Entry | None = None
        best_len = 0
        for entry in self.entries:
            if (
                entry.format != fmt
                or entry.request.get("model") != normalised.get("model")
                or bool(entry.request.get("stream")) != bool(normalised.get("stream"))
            ):
                continue
            candidate = keys.messages_of(entry.request)
            common = 0
            for a, b in zip(candidate, target, strict=False):
                if a != b:
                    break
                common += 1
            if common > best_len:
                best, best_len = entry, common
        return best

    def reset_counters(self) -> None:
        self._served.clear()

    def __len__(self) -> int:
        return len(self.entries)
