"""Token estimates for captured text without provider usage (D-16, amended by D-18).

Estimators (``token_counter.estimator``):

* ``tokenizer`` (default) — Anthropic's legacy Claude BPE tokenizer, vendored in
  ``data/claude_legacy_tokenizer.json.gz`` (MIT; see ``data/NOTICE.md``) and run locally with
  Hugging Face ``tokenizers``. Offline, deterministic, sub-millisecond for a typical span. If it
  can't load, the counter fails open to ``words``.
* ``words`` — whitespace words × ``estimate_factor`` (default 2.0).
* ``anthropic_api`` — Anthropic's token-counting endpoint, **opt-in** (sends captured, redacted
  text to an outside service). Never blocks: the request runs on a background thread with a
  timeout; until it answers, the tokenizer count is used, and the API count then replaces the
  span's estimate in the session total.

The text counted is the payload's text: JSON payloads (message lists, tool arguments) count
only their string values, so keys and punctuation don't inflate the number.
"""

from __future__ import annotations

import concurrent.futures as cf
import gzip
import json
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger("telltale.sensors.tokenize")

TOKENIZER_FILE = Path(__file__).parent / "data" / "claude_legacy_tokenizer.json.gz"
TOKENIZER_NAME = "claude-legacy-bpe"


def _strings(value: Any, out: list[str]) -> None:
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _strings(v, out)
    elif isinstance(value, list):
        for v in value:
            _strings(v, out)


def payload_text(text: str | None) -> str:
    """The text an estimate counts: JSON payloads → their string values joined by newlines."""
    if not text:
        return ""
    stripped = text.strip()
    if stripped[:1] in ("{", "["):
        try:
            parsed = json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            parsed = None
        if isinstance(parsed, dict | list):
            parts: list[str] = []
            _strings(parsed, parts)
            return "\n".join(parts)
    return stripped


def word_count(text: str | None) -> int:
    return len(payload_text(text).split())


class _TokenizerHolder:
    """Lazily loaded, process-wide tokenizer (thread-safe); ``None`` when it can't load."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._tok: Any = None
        self.error: str | None = None

    def get(self, path: Path | None = None) -> Any:
        if self._loaded:
            return self._tok
        with self._lock:
            if not self._loaded:
                try:
                    from tokenizers import Tokenizer  # noqa: PLC0415

                    with gzip.open(path or TOKENIZER_FILE, "rt", encoding="utf-8") as fh:
                        self._tok = Tokenizer.from_str(fh.read())
                except Exception as exc:  # noqa: BLE001 - fail open to words (D-18)
                    self._tok = None
                    self.error = f"{type(exc).__name__}: {exc}"[:200]
                    log.warning("tokenizer_unavailable_fallback_words", error=self.error)
                self._loaded = True
        return self._tok

    def reset(self) -> None:
        with self._lock:
            self._loaded, self._tok, self.error = False, None, None


TOKENIZER = _TokenizerHolder()


def tokenizer_count(text: str) -> int | None:
    """Tokens in ``text`` with the vendored tokenizer, or None if it isn't available."""
    tok = TOKENIZER.get()
    if tok is None:
        return None
    if not text:
        return 0
    return len(tok.encode(text, add_special_tokens=False).ids)


# --- Anthropic token-counting API (opt-in, never blocking) ---------------------------------

PostFn = Callable[[str, dict[str, str], dict[str, Any], float], int]


def _http_post(url: str, headers: dict[str, str], body: dict[str, Any], timeout: float) -> int:
    import httpx  # noqa: PLC0415

    resp = httpx.post(url, headers=headers, json=body, timeout=timeout)
    resp.raise_for_status()
    return int(resp.json()["input_tokens"])


class ApiCounter:
    """Background Anthropic token counting with a timeout; results delivered by callback."""

    def __init__(
        self,
        *,
        url: str,
        model: str | None,
        api_key_env: str,
        timeout_s: float,
        post: PostFn | None = None,
        max_workers: int = 2,
    ) -> None:
        self.url = url.rstrip("/") + "/v1/messages/count_tokens"
        self.model = model
        self.key = os.environ.get(api_key_env) or None
        self.timeout_s = timeout_s
        self._post = post or _http_post
        self._pool = cf.ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="tt-tok")
        self.reason = (
            None
            if (self.model and self.key)
            else ("no model configured" if not self.model else f"${api_key_env} not set")
        )

    @property
    def enabled(self) -> bool:
        return self.reason is None

    def submit(self, text: str, on_result: Callable[[int], None]) -> bool:
        """Queue a count; returns immediately. ``on_result`` runs on the worker thread."""
        if not self.enabled or not text:
            return False
        body = {"model": self.model, "messages": [{"role": "user", "content": text}]}
        headers = {
            "x-api-key": self.key or "",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        def job() -> None:
            try:
                n = self._post(self.url, headers, body, self.timeout_s)
            except Exception as exc:  # noqa: BLE001 - fail open: the tokenizer count stays
                log.warning("anthropic_count_failed", error=str(exc)[:200])
                return
            on_result(n)

        self._pool.submit(job)
        return True

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
