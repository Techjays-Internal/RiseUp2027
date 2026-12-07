"""``telltale-hook <event>``: the command Claude Code runs on each hook event (M11-T01).

Reads the hook's JSON payload from stdin, adds ``timestamp`` and a deterministic
``telltale_event_id`` (DECISIONS.md M03-D15), redacts every string with
``telltale_core.patterns`` and posts it to ``<url>/ingest/hook``. On ``Stop`` it also reads
the transcript's new assistant messages and posts them as ``llm_call`` spans to
``<url>/ingest/otlp`` (M11-T03).

Contract with Claude Code (verified against the hooks reference, see docs/progress/M11.md):
- the process ALWAYS exits 0 (exit 2 would block a tool or prompt; other codes show an
  error), and returns within the network budget (``--timeout-ms``, default 150 ms) plus
  interpreter start-up;
- it never writes to stdout (on ``UserPromptSubmit``/``SessionStart`` plain stdout is added
  to Claude's context; JSON stdout is parsed as a decision) and never to stderr;
- when the server is unreachable each payload is written to the spool directory, one file
  per payload named by capture time, and the spool is flushed in order, oldest first, before
  the next payload on the next successful call. Ingest is idempotent on the event ID, so a
  payload delivered twice (two flushers, two install scopes) is stored once.

Imports are kept to the standard library plus ``telltale_core.patterns`` so start-up stays
in the tens of milliseconds.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import os
import sys
import time
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.patterns import redact

DEFAULT_URL = "http://127.0.0.1:8080"
DEFAULT_TIMEOUT_MS = 150
DEFAULT_SPOOL_DIR = "~/.telltale/claude-code"
ENV_URL = "TELLTALE_URL"
ENV_PLUGIN_URL = "CLAUDE_PLUGIN_OPTION_SERVER_URL"  # plugin userConfig `server_url` (M11-T06)
ENV_SPOOL = "TELLTALE_SPOOL_DIR"
ENV_TIMEOUT = "TELLTALE_HOOK_TIMEOUT_MS"
MAX_FLUSH_BATCH = 200  # spooled payloads sent per call (the rest go on the next call)
MAX_SPOOL_FILES = 50_000  # beyond this the oldest payloads are dropped (and logged)
TRANSCRIPT_EVENTS = frozenset({"Stop", "SessionEnd"})


# --- options -------------------------------------------------------------------------------


class Options:
    def __init__(self, event: str | None, url: str, spool_dir: Path, timeout_ms: int):
        self.event = event
        self.url = url.rstrip("/")
        self.spool_dir = spool_dir
        self.timeout_ms = timeout_ms

    @property
    def pending_dir(self) -> Path:
        return self.spool_dir / "pending"

    @property
    def otlp_pending_dir(self) -> Path:
        return self.spool_dir / "pending-otlp"

    @property
    def dead_dir(self) -> Path:
        return self.spool_dir / "dead"

    @property
    def log_path(self) -> Path:
        return self.spool_dir / "hook.log"

    @property
    def offsets_dir(self) -> Path:
        return self.spool_dir / "offsets"


def parse_args(argv: list[str]) -> Options:
    """``telltale-hook [EVENT] [--url U] [--default-url U] [--spool-dir D] [--timeout-ms N]``.

    URL precedence: ``--url`` > ``$TELLTALE_URL`` > ``$CLAUDE_PLUGIN_OPTION_SERVER_URL`` (the
    plugin's ``server_url`` option) > ``--default-url`` > built-in default. Never raises.
    """
    event: str | None = None
    url = ""
    default_url = ""
    spool = os.environ.get(ENV_SPOOL) or DEFAULT_SPOOL_DIR
    timeout = os.environ.get(ENV_TIMEOUT) or str(DEFAULT_TIMEOUT_MS)
    it = iter(argv)
    for arg in it:
        key, _, inline = arg.partition("=")
        if key in ("--url", "--default-url", "--spool-dir", "--timeout-ms"):
            value = inline if inline else next(it, "")
            if key == "--url" and value:
                url = value
            elif key == "--default-url" and value:
                default_url = value
            elif key == "--spool-dir" and value:
                spool = value
            elif key == "--timeout-ms" and value:
                timeout = value
        elif not arg.startswith("-") and event is None:
            event = arg
    url = (
        url
        or os.environ.get(ENV_URL)
        or os.environ.get(ENV_PLUGIN_URL)
        or default_url
        or DEFAULT_URL
    )
    try:
        timeout_ms = max(10, min(int(timeout), 10_000))
    except ValueError:
        timeout_ms = DEFAULT_TIMEOUT_MS
    return Options(event, url, Path(os.path.expanduser(spool)), timeout_ms)


# --- payload -------------------------------------------------------------------------------


def redact_all(value: Any) -> Any:
    """Redact every string inside ``value`` (keys are left as they are)."""
    if isinstance(value, str):
        return redact(value).text
    if isinstance(value, list):
        return [redact_all(v) for v in value]
    if isinstance(value, dict):
        return {k: redact_all(v) for k, v in value.items()}
    return value


def event_id(payload: dict[str, Any]) -> str:
    """Deterministic ID per hook event: session + event + tool_use_id, else a payload hash.

    The same event seen by hooks installed at two scopes gets the same ID (M11-T06 dedupe).
    """
    session = str(payload.get("session_id", ""))
    event = str(payload.get("hook_event_name", ""))
    tool_use_id = payload.get("tool_use_id")
    if isinstance(tool_use_id, str) and tool_use_id:
        basis = f"{session}|{event}|{tool_use_id}"
    else:
        body = {k: v for k, v in payload.items() if k not in ("timestamp", "telltale_event_id")}
        basis = f"{session}|{event}|" + json.dumps(body, sort_keys=True, default=str)
    return "te_" + hashlib.sha256(basis.encode("utf-8", "surrogatepass")).hexdigest()[:24]


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def prepare(raw: bytes, event: str | None) -> dict[str, Any]:
    """Parse, complete and redact one payload. Raises ValueError when it is unusable."""
    try:
        payload = json.loads(raw.decode("utf-8", "replace") or "null")
    except json.JSONDecodeError as exc:
        raise ValueError(f"stdin is not JSON: {exc.msg} at char {exc.pos}") from None
    if not isinstance(payload, dict):
        raise ValueError(f"stdin JSON is a {type(payload).__name__}, not an object")
    if event and not payload.get("hook_event_name"):
        payload["hook_event_name"] = event
    for key in ("session_id", "hook_event_name"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise ValueError(f"payload has no {key}")
    payload.setdefault("telltale_event_id", event_id(payload))
    payload.setdefault("timestamp", now_iso())
    return redact_all(payload)


# --- transport -----------------------------------------------------------------------------


class SendError(Exception):
    def __init__(self, message: str, *, retry: bool):
        super().__init__(message)
        self.retry = retry


def post_json(url: str, body: Any, timeout_s: float) -> int:
    """POST JSON; returns the status code. Raises SendError (retry=True for server down)."""
    parts = urllib.parse.urlsplit(url)
    conn_cls = (
        http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    )
    data = json.dumps(body, separators=(",", ":"), default=str).encode("utf-8")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    conn = conn_cls(parts.hostname or "127.0.0.1", parts.port, timeout=max(timeout_s, 0.005))
    try:
        conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        resp.read()
        status = resp.status
    except (OSError, http.client.HTTPException) as exc:
        raise SendError(f"{type(exc).__name__}: {exc}", retry=True) from None
    finally:
        conn.close()
    if status >= 500 or status in (404, 408, 429, 503):
        raise SendError(f"HTTP {status}", retry=True)
    if status >= 400:
        raise SendError(f"HTTP {status}", retry=False)
    return status


# --- spool ---------------------------------------------------------------------------------


def log_line(opts: Options, message: str) -> None:
    """Append one line to the spool log (redacted; never raises)."""
    try:
        opts.spool_dir.mkdir(parents=True, exist_ok=True)
        with opts.log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{now_iso()} {redact(message).text}\n")
    except OSError:
        pass


def spool_write(directory: Path, item: Any) -> Path:
    """Write one item atomically as ``<time_ns>-<pid>.json`` (names sort in capture order)."""
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{time.time_ns():020d}-{os.getpid()}"
    tmp = directory / f".{name}.tmp"
    tmp.write_text(json.dumps(item, separators=(",", ":"), default=str), encoding="utf-8")
    final = directory / f"{name}.json"
    os.replace(tmp, final)
    return final


def spool_files(directory: Path) -> list[Path]:
    try:
        return sorted(p for p in directory.iterdir() if p.suffix == ".json")
    except OSError:
        return []


def _load_items(files: list[Path], opts: Options) -> list[tuple[Path, Any]]:
    out = []
    for f in files:
        try:
            out.append((f, json.loads(f.read_text(encoding="utf-8"))))
        except (OSError, ValueError) as exc:
            log_line(opts, f"spool: unreadable {f.name} moved to dead/ ({exc})")
            _move_dead(f, opts)
    return out


def _move_dead(f: Path, opts: Options) -> None:
    try:
        opts.dead_dir.mkdir(parents=True, exist_ok=True)
        os.replace(f, opts.dead_dir / f.name)
    except OSError:
        pass


def _unlink(files: list[Path]) -> None:
    for f in files:
        with contextlib.suppress(OSError):
            f.unlink()


def _cap_spool(directory: Path, opts: Options) -> None:
    files = spool_files(directory)
    extra = len(files) - MAX_SPOOL_FILES
    if extra > 0:
        _unlink(files[:extra])
        log_line(opts, f"spool: over {MAX_SPOOL_FILES} files, dropped {extra} oldest")


def deliver_hooks(payload: dict[str, Any] | None, opts: Options, deadline: float) -> bool:
    """Send spooled hook payloads (oldest first) then ``payload`` in one ordered batch.

    Returns True when everything was accepted. On a retryable failure ``payload`` is spooled;
    on a rejected batch (HTTP 4xx) the batch is moved to ``dead/`` so it can't block the spool.
    """
    spooled = _load_items(spool_files(opts.pending_dir)[:MAX_FLUSH_BATCH], opts)
    batch = [item for _, item in spooled] + ([payload] if payload is not None else [])
    if not batch:
        return True
    try:
        post_json(opts.url + "/ingest/hook", batch, deadline - time.monotonic())
    except SendError as exc:
        if exc.retry:
            if payload is not None:
                spool_write(opts.pending_dir, payload)
                _cap_spool(opts.pending_dir, opts)
            log_line(opts, f"server unreachable ({exc}); spooled, {len(batch)} pending")
            return False
        log_line(opts, f"ingest rejected a batch of {len(batch)} ({exc}); moved to dead/")
        for f, _ in spooled:
            _move_dead(f, opts)
        if spooled and payload is not None:  # the spool was the problem: retry this one alone
            return deliver_hooks(payload, opts, deadline)
        if payload is not None:
            spool_write(opts.dead_dir, payload)
        return False
    _unlink([f for f, _ in spooled])
    return True


def deliver_otlp(doc: dict[str, Any] | None, opts: Options, deadline: float) -> bool:
    """Send spooled OTLP documents (oldest first), then ``doc``; spool ``doc`` on failure."""
    items = _load_items(spool_files(opts.otlp_pending_dir)[:20], opts)
    if doc is not None:
        items.append((None, doc))
    for f, item in items:
        try:
            post_json(opts.url + "/ingest/otlp", item, deadline - time.monotonic())
        except SendError as exc:
            if not exc.retry:
                log_line(opts, f"ingest rejected transcript spans ({exc}); moved to dead/")
                if f is not None:
                    _move_dead(f, opts)
                else:
                    spool_write(opts.dead_dir, item)
                continue
            if doc is not None:  # doc is last, so it hasn't been sent yet
                spool_write(opts.otlp_pending_dir, doc)
            log_line(opts, f"server unreachable ({exc}); transcript spans spooled")
            return False
        if f is not None:
            _unlink([f])
    return True


# --- main ----------------------------------------------------------------------------------


def _read_stdin() -> bytes:
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return b""
        return sys.stdin.buffer.read()
    except (OSError, ValueError):
        return b""


def run(argv: list[str], stdin: bytes | None = None) -> None:
    started = time.monotonic()
    opts = parse_args(argv)
    deadline = started + opts.timeout_ms / 1000
    raw = _read_stdin() if stdin is None else stdin
    try:
        payload = prepare(raw, opts.event)
    except ValueError as exc:
        log_line(opts, f"malformed hook input (event={opts.event}): {exc}")
        # Still try to flush anything spooled, within budget.
        deliver_hooks(None, opts, deadline)
        return
    doc = None
    if payload.get("hook_event_name") in TRANSCRIPT_EVENTS:
        try:
            from telltale_claude_code.transcript import stop_spans

            doc = stop_spans(payload, opts.offsets_dir, log=lambda m: log_line(opts, m))
        except Exception as exc:  # the transcript must never break the hook
            log_line(opts, f"transcript: {type(exc).__name__}: {exc}")
    ok = deliver_hooks(payload, opts, deadline)
    if doc is not None or (ok and spool_files(opts.otlp_pending_dir)):
        if ok:
            deliver_otlp(doc, opts, deadline)
        elif doc is not None:
            spool_write(opts.otlp_pending_dir, doc)


def main(argv: list[str] | None = None) -> int:
    """Console entry point. Always returns 0 and writes nothing to stdout or stderr."""
    try:
        run(sys.argv[1:] if argv is None else argv)
    except BaseException as exc:  # fail open, always
        with contextlib.suppress(BaseException):
            log_line(parse_args(sys.argv[1:] if argv is None else argv), f"hook error: {exc!r}")
    return 0


def entry() -> None:
    """``telltale-hook`` console script."""
    code = main()
    with contextlib.suppress(Exception):
        sys.stdout.flush()
    os._exit(code)  # skip interpreter teardown: faster, and nothing can raise after this


if __name__ == "__main__":
    entry()
