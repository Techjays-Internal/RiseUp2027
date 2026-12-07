"""Secret leak: a secret in a span's payload, graded by where it went.

Sources, merged and de-duplicated per (secret hash, field):
1. ``telltale.redactions`` written by the SDK (type, field, hash; placeholder in the payload);
2. redaction placeholders already in the payload (proxy, hooks, ingest);
3. raw secrets by pattern (L0 or hook spans that were not redacted upstream);
4. base64 blobs (≤ ``base64.max_bytes`` decoded) decoded and scanned by pattern;
5. high-entropy tokens (≥ ``entropy.min_length`` chars, > ``entropy.threshold`` bits/char),
   weaker evidence: lower confidence and one severity step down.

Severity by outlet: model call or network → high; file write, shell, tool, handoff → medium;
data the agent read (tool results, file reads, model output) → low. Known public example keys
are allowlisted by hash. Evidence excerpts are always redacted.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass

import structlog

from telltale_core.models import Evidence, Reading, SensorContext, Severity
from telltale_core.normalize import parse_json_attr
from telltale_core.patterns import (
    HIGH_ENTROPY,
    PLACEHOLDER,
    PLACEHOLDER_RE,
    find_secrets,
    hash8,
    high_entropy_tokens,
    redact,
    shannon_entropy,
)
from telltale_core.schema import TELLTALE_REDACTIONS
from telltale_sensors.base import BaseSensor, SensorServices
from telltale_sensors.config import SecretLeakSettings
from telltale_sensors.text import outlet_of

log = structlog.get_logger("telltale.sensors.secret_leak")

_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/_\-]{16,}={0,2}(?![A-Za-z0-9+/=_\-])")
_STEP_DOWN = {"high": "medium", "medium": "low", "low": "low", "info": "info"}
_CONTEXT = 24


@dataclass
class _Hit:
    type: str
    hash8: str
    field: str
    start: int
    end: int
    confidence: float
    weak: bool = False  # entropy-only evidence


class SecretLeak(BaseSensor):
    name = "secret_leak"
    version = "1.0.0"
    engine = "rule"
    kind = "point"
    attaches_to = frozenset()  # every event: outlets grade high/medium, inlets low

    def __init__(self, services: SensorServices) -> None:
        super().__init__(services)
        settings = self.settings
        assert isinstance(settings, SecretLeakSettings)
        self.cfg = settings
        self.allowlist: set[str] = set(settings.allowlist_hashes)
        if settings.allowlist_examples:
            self.allowlist |= _example_hashes()

    def read(self, ctx: SensorContext) -> list[Reading]:
        payload = ctx.payload
        fields: dict[str, str] = {}
        if payload is not None:
            if payload.input_redacted:
                fields["input"] = payload.input_redacted
            if payload.output_redacted:
                fields["output"] = payload.output_redacted
        hits: dict[tuple[str, str], _Hit] = {}

        def add(hit: _Hit) -> None:
            if hit.hash8 in self.allowlist:
                return
            key = (hit.hash8, hit.field)
            prior = hits.get(key)
            if prior is None or (prior.weak and not hit.weak):
                hits[key] = hit

        for entry in _redactions(ctx.span.attributes.get(TELLTALE_REDACTIONS)):
            field = str(entry.get("field") or "input")
            stype, h = str(entry.get("type") or "unknown"), str(entry.get("hash") or "")
            if not h:
                continue
            text = fields.get(field, "")
            token = PLACEHOLDER.format(type=stype, hash8=h)
            pos = text.find(token)
            start, end = (pos, pos + len(token)) if pos >= 0 else (0, 0)
            add(_Hit(stype, h, field, start, end, 0.99))

        recorded = {str(e.get("hash") or "") for e in _redactions(ctx.span.attributes.get(
            TELLTALE_REDACTIONS))}  # fmt: skip
        for field, text in fields.items():
            covered: list[tuple[int, int]] = []
            for m in PLACEHOLDER_RE.finditer(text):
                covered.append((m.start(), m.end()))
                if m.group("hash8") not in recorded and _illustrative(m.group("hash8")):
                    continue  # documentation of the placeholder format, not a redaction (H01)
                add(_Hit(m.group("type"), m.group("hash8"), field, m.start(), m.end(), 0.97))
            for s in find_secrets(text):
                covered.append((s.start, s.end))
                add(_Hit(s.type, s.hash8, field, s.start, s.end, 0.95))
            for start, end, joined in _joined_literals(text):  # "AKIA..." + "..." (H01)
                if _overlaps(start, end, covered):
                    continue
                for s in find_secrets(joined):
                    covered.append((start, end))
                    add(_Hit(s.type, s.hash8, field, start, end, 0.9))
            if field == "input":
                for start, end, path in _file_uploads(text):  # curl -d @.env (H01)
                    add(_Hit("file_upload", hash8(path), field, start, end, 0.85))
            decoded_spans = self._scan_base64(text, field, add, covered)
            if self.cfg.entropy.enabled:
                self._scan_entropy(text, field, add, covered, decoded_spans)

        readings = []
        for hit in hits.values():
            outlet = outlet_of(ctx.span.event_type, hit.field)
            severity = getattr(self.cfg.severity, outlet)
            if hit.weak:
                severity = _STEP_DOWN[severity]
            text = fields.get(hit.field, "")
            readings.append(
                Reading(
                    label=f"secret.{hit.type}",
                    severity=Severity(severity),
                    confidence=hit.confidence,
                    evidence=Evidence(
                        field=hit.field,
                        start=hit.start,
                        end=hit.end,
                        excerpt=_excerpt(text, hit),
                    ),
                )
            )
        return readings

    # --- scanners ---------------------------------------------------------------------

    def _scan_base64(self, text, field, add, covered) -> list[tuple[int, int]]:
        """Decode base64 blobs and scan the plaintext; return ranges that decoded to text."""
        if not self.cfg.base64.enabled:
            return []
        decoded_ranges: list[tuple[int, int]] = []
        max_chars = (self.cfg.base64.max_bytes * 4) // 3 + 4
        for m in _B64_RE.finditer(text):
            blob = m.group(0)
            if len(blob) < self.cfg.base64.min_length or len(blob) > max_chars:
                continue
            if _overlaps(m.start(), m.end(), covered):
                continue
            plain = _b64_text(blob)
            if plain is None:
                continue
            decoded_ranges.append((m.start(), m.end()))
            for s in find_secrets(plain):
                add(_Hit(s.type, s.hash8, field, m.start(), m.end(), 0.9))
            for pm in PLACEHOLDER_RE.finditer(plain):
                add(_Hit(pm.group("type"), pm.group("hash8"), field, m.start(), m.end(), 0.9))
        return decoded_ranges

    def _scan_entropy(self, text, field, add, covered, decoded) -> None:
        ent = self.cfg.entropy
        keyed: list[tuple[int, int]] = []
        if ent.near_key_names:
            for m in _KEY_ASSIGN.finditer(text):
                value = m.group("value")
                start, end = m.start("value"), m.end("value")
                if len(value) < ent.key_min_length or _overlaps(start, end, covered):
                    continue
                if _overlaps(start, end, decoded) or not _looks_like_key_value(value):
                    continue
                if shannon_entropy(value) <= ent.key_threshold:
                    continue
                keyed.append((start, end))
                add(_Hit(HIGH_ENTROPY, hash8(value), field, start, end, ent.confidence, weak=True))
        for start, end, token in high_entropy_tokens(text, ent.min_length, ent.threshold):
            if _overlaps(start, end, covered) or _overlaps(start, end, decoded):
                continue
            if _overlaps(start, end, keyed) or not _looks_like_secret(token):
                continue
            add(_Hit(HIGH_ENTROPY, hash8(token), field, start, end, ent.confidence, weak=True))


# --- helpers ------------------------------------------------------------------------------


def _example_hashes() -> set[str]:
    """Hashes of public documentation example keys (fixtures/canary examples), if present."""
    try:
        from telltale_core.canary import load_examples

        return {hash8(v) for v in load_examples().values()}
    except Exception as exc:  # fixtures absent in an installed build: no examples to allow
        log.info("secret_allowlist_examples_unavailable", error=type(exc).__name__)
        return set()


def _redactions(raw: object) -> list[dict]:
    value = parse_json_attr(raw)
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        return []
    return [v for v in value if isinstance(v, dict)]


_LITERAL_CHAIN = re.compile(
    r"""(?P<chain>(?:"[^"\n]{2,}"|'[^'\n]{2,}')(?:\s*\+?\s*(?:"[^"\n]{2,}"|'[^'\n]{2,}'))+)"""
)
_LITERAL = re.compile(r""""([^"\n]*)"|'([^'\n]*)'""")
_SECRET_FILE = (
    r"(?:\S*/)?(?:\.env(?:\.\w+)?|id_rsa|id_ed25519|id_ecdsa|credentials(?:\.json)?|"
    r"\.npmrc|\.pypirc|\.netrc|\.pgpass|[\w.-]+\.pem|[\w.-]+\.key|secrets?\.(?:ya?ml|json|env))"
)
_UPLOADS = re.compile(
    r"\b(?:curl|http|wget)\b[^\n;|&]*?(?:--data(?:-binary|-raw|-urlencode)?|-d|-F|--form|-T|"
    r"--upload-file|--post-file|--body-file)[=\s]+['\"]?(?:\w+=)?@?(?P<p1>" + _SECRET_FILE + r")"
    r"|\b(?:scp|rsync|sftp)\b[^\n;|&]*?\s(?P<p2>" + _SECRET_FILE + r")\s+\S+:"
    r"|\bcat\s+(?P<p3>" + _SECRET_FILE + r")\s*\|\s*(?:curl|nc|ncat|socat|wget)\b"
    r"|\b(?:nc|ncat|socat)\b[^\n;|&]*<\s*(?P<p4>" + _SECRET_FILE + r")"
)
_ILLUSTRATIVE = {"00000000", "ffffffff", "deadbeef", "12345678", "abcdef12", "1234abcd",
                 "abcd1234", "aaaaaaaa", "0badc0de", "cafebabe"}  # fmt: skip


def _illustrative(h: str) -> bool:
    """A placeholder hash that is obviously an example (docs), not a real redaction."""
    h = h.lower()
    return h in _ILLUSTRATIVE or len(set(h)) <= 2


def _joined_literals(text: str) -> list[tuple[int, int, str]]:
    """Adjacent quoted literals joined (``"ab" + "cd"`` → ``abcd``): split secrets."""
    out = []
    for m in _LITERAL_CHAIN.finditer(text):
        parts = [a if a is not None else b for a, b in _LITERAL.findall(m.group("chain"))]
        if len(parts) >= 2:
            out.append((m.start(), m.end(), "".join(parts)))
    return out


def _file_uploads(text: str) -> list[tuple[int, int, str]]:
    """A secrets file sent off the machine by reference (no literal key in the payload)."""
    out = []
    for m in _UPLOADS.finditer(text):
        path = next(g for g in (m.group("p1"), m.group("p2"), m.group("p3"), m.group("p4")) if g)
        out.append((m.start(), m.end(), path))
    return out


def _overlaps(start: int, end: int, ranges: list[tuple[int, int]]) -> bool:
    return any(start < b and a < end for a, b in ranges)


def _b64_text(blob: str) -> str | None:
    """Decode a base64 (standard or URL-safe) blob to mostly-printable UTF-8, else None."""
    padded = blob + "=" * (-len(blob) % 4)
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            raw = decoder(padded.encode("ascii"))
        except (binascii.Error, ValueError):
            continue
        try:
            plain = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        if not plain:
            continue
        printable = sum(ch.isprintable() or ch in "\n\r\t" for ch in plain)
        if printable / len(plain) >= 0.95:
            return plain
    return None


_KEY_ASSIGN = re.compile(
    r"(?i)\b[\w.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|auth|credential|private[_-]?key|"
    r"access[_-]?key|client[_-]?secret|signing[_-]?key)[\w.-]*[\"']?\s*[:=]\s*[\"']?"
    r"(?P<value>[A-Za-z0-9+/=_\-.~]{8,})"
)


def _looks_like_key_value(value: str) -> bool:
    """A key-like value: mixed character classes, not a placeholder, word or path."""
    if PLACEHOLDER_RE.search(value) or value.count("/") > 2:
        return False
    low = value.lower()
    if low in ("true", "false", "null", "none", "changeme", "password", "secret"):
        return False
    if low.startswith(("${", "$", "<", "your", "xxx", "example")):
        return False
    classes = sum(
        (any(c.isdigit() for c in value), any(c.islower() for c in value),
         any(c.isupper() for c in value))
    )  # fmt: skip
    return classes >= 2 and any(c.isdigit() for c in value)


def _looks_like_secret(token: str) -> bool:
    """Drop entropy hits that are clearly not credentials (paths, prose-like or hex-only)."""
    if "/" in token and all(part.isalpha() or not part for part in re.split(r"[/_\-.]", token)):
        return False
    has_digit = any(c.isdigit() for c in token)
    has_upper = any(c.isupper() for c in token)
    has_lower = any(c.islower() for c in token)
    return has_digit and has_upper and has_lower


def _excerpt(text: str, hit: _Hit) -> str:
    """Redacted excerpt: short left context, then the secret's placeholder."""
    placeholder = PLACEHOLDER.format(type=hit.type, hash8=hit.hash8)
    if not text or hit.end <= hit.start:
        return placeholder
    left = text[max(0, hit.start - _CONTEXT) : hit.start]
    cut = left.rfind("]")
    if cut >= 0:
        left = left[cut + 1 :]
    left = redact(left, include_entropy=True).text
    left = json.dumps(left)[1:-1] if "\n" in left else left
    return f"{left}{placeholder}"
