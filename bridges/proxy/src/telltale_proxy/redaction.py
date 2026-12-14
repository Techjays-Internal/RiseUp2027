"""Redaction of request/response content for proxy spans and cassettes.

Uses the single shared implementation in ``telltale_core.patterns`` so placeholders and
hashes match the SDK, hooks and ingest. Cassettes keep canary values (fake secrets the
sensors must see) when their hash8 is on the allowlist; everything else is redacted.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import structlog

from telltale_core.patterns import PLACEHOLDER, find_secrets, hash8

log = structlog.get_logger(__name__)


@dataclass(slots=True)
class Redactions:
    """What was redacted: ``[{type, field, hash}]`` (no values)."""

    items: list[dict[str, str]] = field(default_factory=list)


def _redact_text(text: str, path: str, allow: frozenset[str], out: Redactions) -> str:
    matches = find_secrets(text)
    if not matches:
        return text
    parts: list[str] = []
    cursor = 0
    for m in matches:
        if m.hash8 in allow:
            continue
        parts.append(text[cursor : m.start])
        parts.append(PLACEHOLDER.format(type=m.type, hash8=m.hash8))
        cursor = m.end
        out.items.append({"type": m.type, "field": path, "hash": m.hash8})
    parts.append(text[cursor:])
    return "".join(parts)


def redact_obj(
    obj: Any, *, allow: Iterable[str] = (), path: str = "$"
) -> tuple[Any, list[dict[str, str]]]:
    """Copy of ``obj`` with secrets in every string replaced; returns (copy, redactions)."""
    allowed = frozenset(allow)
    out = Redactions()

    def walk(node: Any, where: str) -> Any:
        if isinstance(node, str):
            return _redact_text(node, where, allowed, out)
        if isinstance(node, dict):
            return {k: walk(v, f"{where}.{k}") for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v, f"{where}[{i}]") for i, v in enumerate(node)]
        return node

    return walk(obj, path), out.items


def default_allowlist() -> frozenset[str]:
    """hash8 of every canary in ``fixtures/canary`` (empty if the fixtures are absent)."""
    try:
        from telltale_core.canary import load_canaries

        return frozenset(hash8(v) for v in load_canaries().values())
    except Exception as exc:  # fixtures missing in a slim image: redact everything
        log.warning("proxy.canary_allowlist_unavailable", error=type(exc).__name__)
        return frozenset()


def resolve_allowlist(configured: list[str] | None) -> frozenset[str]:
    """Configured hashes, or all fixture canaries when ``None``."""
    if configured is None:
        return default_allowlist()
    return frozenset(h.strip() for h in configured if h and h.strip())
