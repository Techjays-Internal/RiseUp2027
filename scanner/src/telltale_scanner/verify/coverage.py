"""Capture coverage: the share of endpoints Telltale captures.

An endpoint counts as covered when:
- L0 (proxy) — always (the proxy sees the call with no code change);
- L1/L2 (instrumentor / framework callbacks) — an entry point calls ``telltale.init()``;
- L3 — the function carries ``@telltale.capture``;
- L4 (hooks: MCP servers, Claude Code tools) — excluded: captured outside the repo's code.

``coverage_vs_proxy`` compares smoke spans with proxy (L0) spans when a proxy ran: every
proxied model call should have a matching SDK span in the same trace.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from telltale_scanner.patch import locate


def _init_anywhere(tree: Path, files: list[str]) -> bool:
    for f in files:
        mod = locate.parse((tree / f).read_text(encoding="utf-8", errors="replace"))
        if mod is not None and locate.has_init(mod):
            return True
    return False


def coverage(tree: Path, files: list[str], endpoints: list[dict[str, Any]]) -> float | None:
    """Share of non-L4 endpoints covered in ``tree``; ``None`` when there are none."""
    counted = [e for e in endpoints if (e.get("layer") or "L3") != "L4"]
    if not counted:
        return None
    return round(covered_count(tree, files, counted) / len(counted), 4)


def covered_count(tree: Path, files: list[str], endpoints: list[dict[str, Any]]) -> int:
    """Number of non-L4 endpoints captured in ``tree``."""
    counted = [e for e in endpoints if (e.get("layer") or "L3") != "L4"]
    has_init = _init_anywhere(tree, files)
    covered = 0
    for e in counted:
        layer = e.get("layer") or "L3"
        if layer == "L0":
            covered += 1
        elif layer in ("L1", "L2"):
            covered += int(has_init)
        else:
            fn = (
                locate.function_in_file(tree / e["file"], e["symbol"])
                if e.get("file") and e.get("symbol")
                else None
            )
            covered += int(bool(fn and "telltale.capture" in fn.decorators))
    return covered


def coverage_vs_proxy(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """``{proxy_calls, matched, ratio}`` or ``None`` when no proxy span exists."""
    proxy = [r for r in rows if r.get("layer") == "L0"]
    if not proxy:
        return None
    sdk = [r for r in rows if r.get("layer") not in (None, "L0")]
    matched = sum(
        1
        for p in proxy
        if any(s["trace_id"] == p["trace_id"] and s.get("model") == p.get("model") for s in sdk)
    )
    return {"proxy_calls": len(proxy), "matched": matched, "ratio": round(matched / len(proxy), 4)}
