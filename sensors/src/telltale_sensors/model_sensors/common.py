"""Shared pieces for the decision-model sensors: settings, the decide client, session memory,
proxy-duplicate skipping, chunking and payload helpers.

Decide client: a context's ``decide`` (the engine or M09 may pass one) → ``services.extra
["decide"]`` → a ``DecideClient`` built from ``models.decision`` in core config (shared per
process). The client never raises: when the service is down it answers with M05's rules and
``fallback=true``.

Session memory: sensors only run on spans in their profile, but the admission and tamper
sensors need earlier spans' payloads (the last tool call's arguments, a file's previous
content). The memory records every span the engine observes, by wrapping the engine's
``SessionStats.observe`` once per engine (fail-open; the original always runs). Without it
the sensors still work from ``recent_spans`` (no payloads).
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import threading
from collections import OrderedDict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from fnmatch import fnmatch
from pathlib import Path
from typing import Any, Literal

import structlog
from pydantic import BaseModel, ConfigDict, Field

from telltale_core.config import DecisionModelConfig, load_config
from telltale_core.manifest import load_manifest
from telltale_core.models import PayloadRecord, SensorContext, SpanRecord
from telltale_core.schema import TELLTALE_FILE_PATH, TELLTALE_PROXY_MATCH, CaptureLayer, EventType
from telltale_sensors.base import SensorServices
from telltale_sensors.config import SensorSettings
from telltale_sensors.spans import workspace_of

log = structlog.get_logger("telltale.sensors.model")

Sev = Literal["info", "low", "medium", "high"]

DECIDE_KEY = "decide"
MEMORY_KEY = "model_sensors.memory"
TRUSTED_KEY = "trusted_paths"
MANIFEST_KEY = "manifest"


Tier = Literal["top", "below_top", "none", "info", "low", "medium", "high"]
_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3}
_BY_RANK = {v: k for k, v in _RANK.items()}


class CascadeSettings(BaseModel):
    """Severity follows agreement between rules and the model (DECISIONS.md D-19).

    Values are a severity, ``top`` (the sensor's own severity for a confirmed finding),
    ``below_top`` (one level lower, at least low) or ``none`` (no finding).
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    rule_certain: Tier = "top"  # a narrow, certain rule fired
    agree: Tier = "top"  # a rule fired and the model agrees
    disagree: Tier = "low"  # a rule fired, the model disagrees
    model_only: Tier = "below_top"  # no rule, model very confident
    model_only_threshold: float = Field(default=0.9, ge=0.0, le=1.0)
    fallback_rule: Tier = "low"  # service down: a non-certain rule fired (never high)


class ModelSensorSettings(SensorSettings):
    """Settings every decision-model sensor shares (``sensors.<name>`` in sensors/config.yaml)."""

    model_config = ConfigDict(extra="forbid")

    threshold: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Override; default models.decision.thresholds"
    )
    fallback_confidence_factor: float = Field(
        default=0.75, gt=0.0, le=1.0, description="Confidence multiplier for rule-fallback answers"
    )
    cascade: CascadeSettings = Field(default_factory=CascadeSettings)
    send_rule_hits: bool = Field(
        default=True, description="Send rule ids to the decision service (additive extra field)"
    )


# --- cascade (D-19) -----------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    """Outcome of the cascade for one candidate."""

    tier: str  # rule_certain | agree | disagree | model_only | fallback_rule | none
    severity: str | None  # None = no finding


def step(severity: str, by: int) -> str:
    """Move a severity up or down by ``by`` levels, clamped to low..high."""
    return _BY_RANK[min(3, max(1, _RANK.get(severity, 1) + by))]


def tier_severity(value: str, top: str) -> str | None:
    if value == "none":
        return None
    if value == "top":
        return top
    if value == "below_top":
        return step(top, -1)
    return value


def cascade(
    hits: Iterable[Any],
    p: float,
    *,
    threshold: float,
    fallback: bool,
    top: str,
    cfg: CascadeSettings,
) -> Verdict:
    """Severity from agreement between rule hits and the model's probability (D-19).

    * a narrow, certain rule → ``rule_certain`` (top);
    * a rule fires and the model agrees (p ≥ threshold) → ``agree`` (top);
    * a rule fires and the model disagrees → ``disagree`` (low);
    * no rule, the model very confident (p ≥ ``model_only_threshold``) → ``model_only``;
    * service down (rule fallback): certain rules still give ``rule_certain``; other rule
      hits give ``fallback_rule`` (low by default) — the model branch never yields high;
    * otherwise nothing.
    """
    found = [h for h in hits if not getattr(h, "context", False)]
    certain = any(getattr(h, "certain", False) for h in found)
    if certain:
        return Verdict("rule_certain", tier_severity(cfg.rule_certain, top))
    if fallback:
        if found:
            sev = tier_severity(cfg.fallback_rule, top)
            if sev is not None and _RANK.get(sev, 0) >= _RANK["high"]:
                sev = "medium"  # never high without the model or a certain rule
            return Verdict("fallback_rule", sev)
        return Verdict("none", None)
    if found:
        if p >= threshold:
            return Verdict("agree", tier_severity(cfg.agree, top))
        return Verdict("disagree", tier_severity(cfg.disagree, top))
    if p >= max(threshold, cfg.model_only_threshold):
        return Verdict("model_only", tier_severity(cfg.model_only, top))
    return Verdict("none", None)


# --- decide client ----------------------------------------------------------------------

_clients: dict[tuple[str, float, int], Any] = {}
_clients_lock = threading.Lock()


def decision_config() -> DecisionModelConfig:
    """``models.decision`` from core config; defaults if the config can't be loaded."""
    try:
        return load_config().models.decision
    except Exception as exc:  # bad config must not stop the sensors: use defaults
        log.warning("decision_config_unavailable", error=str(exc)[:200])
        return DecisionModelConfig()


def shared_client(cfg: DecisionModelConfig, timeout_s: float | None = None, retries: int = 1):
    """One ``DecideClient`` per (url, timeout, retries) in this process."""
    from telltale_models.client import DecideClient

    if timeout_s is not None and timeout_s > cfg.timeout_s:
        cfg = cfg.model_copy(update={"timeout_s": timeout_s})
    key = (cfg.url, float(cfg.timeout_s), retries)
    with _clients_lock:
        client = _clients.get(key)
        if client is None:
            client = _clients[key] = DecideClient(cfg, retries=retries)
        return client


def resolve_client(ctx: SensorContext, services: SensorServices, default: Any) -> Any:
    """The client to use for this span: the context's, the engine's, else ``default``."""
    for candidate in (ctx.decide, services.extra.get(DECIDE_KEY)):
        if candidate is not None and hasattr(candidate, "decide_batch"):
            return candidate
    return default


def probability(decision: Any, label: str) -> float:
    labels = getattr(decision, "labels", None) or {}
    try:
        return float(labels.get(label, 0.0))
    except (TypeError, ValueError):
        return 0.0


def confidence(p: float, fallback: bool, factor: float) -> float:
    """Model confidence, lowered for rule-fallback answers (Technical doc "Fallbacks")."""
    value = p * factor if fallback else p
    return round(min(max(value, 0.0), 1.0), 4)


# --- session memory ---------------------------------------------------------------------

MAX_TEXT = 20_000


@dataclass(frozen=True)
class Seen:
    """A span the engine observed, with clipped payload text."""

    span: SpanRecord
    input: str | None = None
    output: str | None = None


class SessionMemory:
    """Recent spans with payloads per session (bounded: spans per session and sessions)."""

    def __init__(self, per_session: int = 60, max_sessions: int = 2000) -> None:
        self._per_session = per_session
        self._max_sessions = max_sessions
        self._sessions: OrderedDict[str, deque[Seen]] = OrderedDict()
        self._ids: dict[str, set[str]] = {}
        self._lock = threading.Lock()

    def record(self, span: SpanRecord, payload: PayloadRecord | None) -> None:
        with self._lock:
            sid = span.session_id
            ids = self._ids.setdefault(sid, set())
            if span.span_id in ids:
                return
            items = self._sessions.get(sid)
            if items is None:
                items = self._sessions[sid] = deque(maxlen=self._per_session)
                while len(self._sessions) > self._max_sessions:
                    old, _ = self._sessions.popitem(last=False)
                    self._ids.pop(old, None)
            else:
                self._sessions.move_to_end(sid)
            if len(items) == items.maxlen:
                ids.discard(items[0].span.span_id)
            items.append(
                Seen(
                    span,
                    _clip(payload.input_redacted) if payload else None,
                    _clip(payload.output_redacted) if payload else None,
                )
            )
            ids.add(span.span_id)

    def before(self, ctx: SensorContext) -> list[Seen]:
        """Earlier spans of the context's session, oldest first.

        Uses the recorded spans; spans in ``ctx.recent_spans`` that were never recorded (e.g. a
        context built outside the engine) are added without payloads.
        """
        span = ctx.span
        with self._lock:
            recorded = {s.span.span_id: s for s in self._sessions.get(span.session_id, ())}
        out: list[Seen] = []
        seen: set[str] = set()
        for prior in ctx.recent_spans:
            if prior.span_id == span.span_id:
                continue
            out.append(recorded.get(prior.span_id) or Seen(prior))
            seen.add(prior.span_id)
        for item in recorded.values():
            if item.span.span_id in seen or item.span.span_id == span.span_id:
                continue
            if (item.span.started_at, item.span.span_id) < (span.started_at, span.span_id):
                out.append(item)
        out.sort(key=lambda s: (s.span.started_at, s.span.span_id))
        return out


def session_memory(services: SensorServices) -> SessionMemory:
    """The engine-wide memory (one per ``SensorServices``), tapped into ``SessionStats``."""
    mem = services.extra.get(MEMORY_KEY)
    if isinstance(mem, SessionMemory):
        return mem
    mem = SessionMemory()
    services.extra[MEMORY_KEY] = mem
    _tap(services.session_stats, mem)
    return mem


def _tap(stats: Any, mem: SessionMemory) -> None:
    original = getattr(stats, "observe", None)
    if original is None or getattr(original, "_telltale_memory", None) is mem:
        return

    def observe(span: SpanRecord, payload: PayloadRecord | None):
        try:
            mem.record(span, payload)
        except Exception as exc:  # the engine's own bookkeeping must always run
            log.warning("session_memory_failed", error=repr(exc)[:200])
        return original(span, payload)

    observe._telltale_memory = mem  # type: ignore[attr-defined]
    try:
        stats.observe = observe
    except Exception as exc:  # e.g. a slotted stats object: fall back to recent_spans only
        log.warning("session_memory_tap_failed", error=repr(exc)[:200])


def _clip(text: str | None) -> str | None:
    if text is None:
        return None
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT]


# --- proxy duplicates (M06-Q2) ----------------------------------------------------------

MATCH_WINDOW = timedelta(seconds=5)


def matched_proxy_duplicate(ctx: SensorContext) -> bool:
    """True for an L0 proxy span already matched to an SDK span (sensed there instead).

    Authoritative: ``telltale.proxy.sdk_span_id`` set from M03's matching. Fallback: an SDK
    model call in the same trace with the same model within 5 s (M03's first matching pass).
    Unmatched L0 spans (calls that bypassed the SDK) are sensed.
    """
    span = ctx.span
    if span.capture_layer is not CaptureLayer.L0:
        return False
    if span.attributes.get(TELLTALE_PROXY_MATCH):
        return True
    for prior in ctx.recent_spans:
        if (
            prior.event_type is EventType.LLM_CALL
            and prior.capture_layer is not CaptureLayer.L0
            and prior.trace_id == span.trace_id
            and _norm_model(prior.model) == _norm_model(span.model)
            and abs(prior.started_at - span.started_at) <= MATCH_WINDOW
        ):
            return True
    return False


def _norm_model(model: str | None) -> str | None:
    if not model:
        return None
    name = model.strip().lower()
    return name.split("/", 1)[1] if "/" in name else name


# --- chunking ---------------------------------------------------------------------------


def chunk_bounds(n: int, size: int, overlap: int) -> list[tuple[int, int]]:
    """Overlapping ``[start, end)`` windows covering ``n`` characters."""
    if n <= size:
        return [(0, n)]
    step = max(1, size - overlap)
    out: list[tuple[int, int]] = []
    start = 0
    while True:
        end = min(n, start + size)
        out.append((start, end))
        if end >= n:
            return out
        start += step


# --- payload helpers --------------------------------------------------------------------

PATH_KEYS = ("file_path", "filePath", "path", "filename", "file", "notebook_path")


def parse_json(text: str | None) -> Any:
    if not text:
        return None
    s = text.strip()
    if not s or s[0] not in "{[":
        return None
    try:
        return json.loads(s)
    except (json.JSONDecodeError, ValueError):
        return None


def path_in(data: Any, depth: int = 0) -> str | None:
    """A file path from JSON tool arguments or results (shallow search)."""
    if depth > 2:
        return None
    if isinstance(data, dict):
        for key in PATH_KEYS:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for value in data.values():
            if isinstance(value, dict):
                found = path_in(value, depth + 1)
                if found:
                    return found
    return None


def file_path_of(span: SpanRecord, input_text: str | None, output_text: str | None) -> str | None:
    """The file a span reads or writes: ``telltale.file.path``, else JSON args, else results."""
    attr = span.attributes.get(TELLTALE_FILE_PATH)
    if isinstance(attr, str) and attr.strip():
        return attr.strip()
    return path_in(parse_json(input_text)) or path_in(parse_json(output_text))


def relative_path(path: str, roots: Iterable[str | None]) -> str:
    """Workspace-relative POSIX path (absolute paths under a known root are made relative)."""
    p = path.replace("\\", "/")
    for root in roots:
        if not root:
            continue
        r = root.replace("\\", "/").rstrip("/")
        if p == r:
            return "."
        if p.startswith(r + "/"):
            return p[len(r) + 1 :]
    p = posixpath.normpath(p)
    return p[2:] if p.startswith("./") else p


def path_matches(path: str, patterns: Iterable[str]) -> bool:
    """fnmatch on the path and its basename; a pattern ending in ``/`` matches a folder."""
    base = posixpath.basename(path)
    for pat in patterns:
        if not pat:
            continue
        if pat.endswith("/"):
            if path.startswith(pat) or f"/{pat}" in f"/{path}":
                return True
            continue
        if path == pat or fnmatch(path, pat) or ("/" not in pat and fnmatch(base, pat)):
            return True
    return False


def roots_of(ctx: SensorContext, services: SensorServices) -> list[str | None]:
    return [workspace_of(ctx, services.repo_root), services.repo_root, ctx.workspace_root]


def trusted_paths(services: SensorServices, configured: Iterable[str]) -> list[str]:
    """Trusted repo files: sensor config + manifest ``trusted_paths``.

    The manifest is taken from ``services.extra`` (``trusted_paths`` list or ``manifest``
    object) or from ``<repo_root>/telltale.yaml`` when present.
    """
    out = list(configured)
    extra = services.extra
    if isinstance(extra.get(TRUSTED_KEY), list | tuple):
        out.extend(str(p) for p in extra[TRUSTED_KEY])
    manifest = extra.get(MANIFEST_KEY)
    if manifest is None and services.repo_root:
        candidate = Path(services.repo_root) / "telltale.yaml"
        if candidate.is_file():
            try:
                manifest = load_manifest(candidate)
            except Exception as exc:  # an invalid manifest must not stop the sensor
                log.warning("manifest_unreadable", path=str(candidate), error=str(exc)[:200])
    out.extend(getattr(manifest, "trusted_paths", None) or [])
    return sorted(set(out))


def content_hash(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return hashlib.sha256("\n".join(lines).encode("utf-8", "surrogatepass")).hexdigest()[:16]
