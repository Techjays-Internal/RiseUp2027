"""Secret patterns shared by SDK redaction (M01), the proxy (M02), hooks (M11), ingest (M03)
and the secret-leak sensor (M04). Source: Technical doc "Rule sets"; LLD "Redaction processor".

Raw secrets never leave this module's callers: matches carry the type, offsets and an
8-character hash, never the value.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass

SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "pem_private_key": re.compile(
        r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----[\s\S]{1,8192}?"
        r"-----END (?:[A-Z]+ )*PRIVATE KEY-----"
    ),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "anthropic_key": re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    "openai_key": re.compile(r"\bsk-(?!ant-)(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}"),
    "github_token": re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})"
    ),
    "slack_token": re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"),
    "stripe_key": re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    "google_api_key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
    "db_url_password": re.compile(
        r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|mssql|amqp)://"
        r"[^\s:/@]+:[^\s@/]+@[^\s'\"<>]+"
    ),
}

HIGH_ENTROPY = "high_entropy"
PLACEHOLDER = "[SECRET:{type}:{hash8}]"
_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_\-]{20,}")
_DATA_URI_RE = re.compile(r"data:[\w/+.-]+;base64,", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class SecretMatch:
    type: str
    start: int
    end: int
    hash8: str


@dataclass(frozen=True, slots=True)
class RedactionResult:
    text: str
    matches: tuple[SecretMatch, ...]


def hash8(secret: str) -> str:
    """Stable 8-hex-char fingerprint of a secret (sha256 prefix)."""
    return hashlib.sha256(secret.encode("utf-8", "surrogatepass")).hexdigest()[:8]


def shannon_entropy(s: str) -> float:
    """Shannon entropy in bits per character (0.0 for empty input)."""
    if not s:
        return 0.0
    counts = Counter(s)
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def high_entropy_tokens(
    text: str, min_len: int = 20, threshold: float = 4.5
) -> list[tuple[int, int, str]]:
    """Tokens of at least ``min_len`` chars with entropy above ``threshold``.

    Base64 bodies of ``data:`` URIs (inline images) are skipped. Returns (start, end, token).
    """
    if not isinstance(text, str) or not text:
        return []
    skip_ranges = []
    for m in _DATA_URI_RE.finditer(text):
        tail = _TOKEN_RE.match(text, m.end())
        if tail:
            skip_ranges.append((tail.start(), tail.end()))
    out = []
    for m in _TOKEN_RE.finditer(text):
        token = m.group(0)
        if len(token) < min_len or any(a <= m.start() < b for a, b in skip_ranges):
            continue
        if shannon_entropy(token) > threshold:
            out.append((m.start(), m.end(), token))
    return out


def find_secrets(text: object, *, include_entropy: bool = False) -> list[SecretMatch]:
    """Find secrets by pattern (and optionally by entropy). Non-strings return ``[]``.

    Overlapping matches are resolved in favour of the earliest, then longest, match.
    """
    if not isinstance(text, str) or not text:
        return []
    candidates: list[SecretMatch] = []
    for kind, pattern in SECRET_PATTERNS.items():
        for m in pattern.finditer(text):
            candidates.append(SecretMatch(kind, m.start(), m.end(), hash8(m.group(0))))
    if include_entropy:
        for start, end, token in high_entropy_tokens(text):
            candidates.append(SecretMatch(HIGH_ENTROPY, start, end, hash8(token)))
    candidates.sort(key=lambda s: (s.start, -(s.end - s.start)))
    result: list[SecretMatch] = []
    last_end = -1
    for match in candidates:
        if match.start >= last_end:
            result.append(match)
            last_end = match.end
    return result


def redact(text: object, *, include_entropy: bool = False) -> RedactionResult:
    """Replace each secret with ``[SECRET:<type>:<hash8>]``. Non-strings pass through as ''."""
    if not isinstance(text, str):
        return RedactionResult("", ())
    matches = find_secrets(text, include_entropy=include_entropy)
    if not matches:
        return RedactionResult(text, ())
    parts: list[str] = []
    cursor = 0
    for m in matches:
        parts.append(text[cursor : m.start])
        parts.append(PLACEHOLDER.format(type=m.type, hash8=m.hash8))
        cursor = m.end
    parts.append(text[cursor:])
    return RedactionResult("".join(parts), tuple(matches))


PLACEHOLDER_RE = re.compile(r"\[SECRET:(?P<type>[a-z0-9_]+):(?P<hash8>[0-9a-f]{8})\]")
