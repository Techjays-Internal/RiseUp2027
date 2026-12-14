"""Golden-repo ground truth (``fixtures/repos/*/GROUND_TRUTH.yaml``): load, validate, score.

Format::

    repo: support-agent
    frameworks: [langgraph, anthropic]
    session_source: langgraph.thread_id
    endpoints:
      - {file: support/tools.py, symbol: search_orders, kind: tool, position: outlet,
         data_categories: [customer_id]}            # data_categories optional
      - {..., requires_llm: true}                   # found only through the LLM fallback
    gaps: [support/utils/llm.py]                    # files with endpoints needing a decorator
    secrets: [{file: x.py, type: openai_key}]
    mcp_servers: [filesystem]

Every endpoint's file must exist and its symbol must be defined there (a function or
method ``Class.method``, a module-level assignment, or ``mcp:<server>`` in an MCP config).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from telltale_scanner.discovery.source import SourceFile

KINDS = {"llm", "tool", "shell", "file", "network", "handoff"}
POSITIONS = {"inlet", "outlet", "junction"}
REQUIRED = ("repo", "frameworks", "session_source", "endpoints")


class GroundTruthError(ValueError):
    pass


def golden_dir() -> Path:
    import os  # noqa: PLC0415

    env = os.environ.get("TELLTALE_FIXTURES")
    base = Path(env) if env else Path(__file__).resolve().parents[4] / "fixtures"
    return base / "repos"


def golden_repos() -> list[Path]:
    return sorted(p for p in golden_dir().iterdir() if (p / "GROUND_TRUTH.yaml").is_file())


def _symbol_exists(root: Path, file: str, symbol: str) -> bool:
    path = root / file
    if symbol.startswith("mcp:"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        servers = data.get("mcpServers") or data.get("servers") or {}
        return symbol[4:] in servers
    sf = SourceFile(file, path.read_text(encoding="utf-8"))
    if not sf.ok:
        return False
    if sf.symbol(symbol) is not None:
        return True
    return any(sf.assigned_name(n.lineno) == symbol for n in sf.tree.body)


def load_ground_truth(repo: str | Path) -> dict[str, Any]:
    root = Path(repo)
    path = root / "GROUND_TRUTH.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise GroundTruthError(f"{path}: unreadable ({exc})") from None
    if not isinstance(data, dict):
        raise GroundTruthError(f"{path}: must be a mapping")
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise GroundTruthError(f"{path}: missing keys {missing}")
    for i, ep in enumerate(data["endpoints"] or []):
        where = f"{path}: endpoints[{i}]"
        for key in ("file", "symbol", "kind", "position"):
            if not ep.get(key):
                raise GroundTruthError(f"{where}: missing {key}")
        if ep["kind"] not in KINDS:
            raise GroundTruthError(f"{where}: unknown kind {ep['kind']!r}")
        if ep["position"] not in POSITIONS:
            raise GroundTruthError(f"{where}: unknown position {ep['position']!r}")
        if not (root / ep["file"]).is_file():
            raise GroundTruthError(f"{where}: file not found: {ep['file']}")
        if not _symbol_exists(root, ep["file"], ep["symbol"]):
            raise GroundTruthError(f"{where}: symbol {ep['symbol']!r} not defined in {ep['file']}")
    data.setdefault("gaps", [])
    data.setdefault("secrets", [])
    data.setdefault("mcp_servers", [])
    return data


def score(
    found: list[dict[str, Any]], gt: dict[str, Any], *, include_llm: bool = True
) -> dict[str, Any]:
    """Recall/precision of found endpoints vs ground truth, matched on (file, symbol, kind)."""
    expected = {
        (e["file"], e["symbol"], e["kind"])
        for e in gt["endpoints"]
        if include_llm or not e.get("requires_llm")
    }
    got = {(e["file"], e["symbol"], e["kind"]) for e in found}
    tp = expected & got
    return {
        "tp": len(tp),
        "fn": sorted(expected - got),
        "fp": sorted(got - expected),
        "expected": len(expected),
        "found": len(got),
    }
