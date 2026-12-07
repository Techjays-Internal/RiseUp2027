"""Aggregate discovery findings into the repo model.

1. Resolve conflicts: findings for the same call site (file, symbol, line) with different
   kinds → the higher-confidence one wins (rule beats LLM on ties); the conflict is logged.
2. Dedupe by (file, symbol, kind) and assign endpoint IDs with ``core.ids``.
3. Sinks inside an endpoint's symbol become that endpoint's capabilities; other outbound
   sinks (HTTP, shell, file writes) become endpoints when the repo is an agent.
4. Classify position and kind; compare with the existing ``telltale.yaml`` (new, changed,
   unchanged, missing); list gaps (endpoints with no capture path yet).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from telltale_core.ids import endpoint_id
from telltale_core.manifest import Manifest
from telltale_core.models import AgentFinding, AgentReport
from telltale_scanner.discovery.common import ENDPOINT_KINDS, UNKNOWN, log
from telltale_scanner.discovery.source import SourceIndex, short_hash
from telltale_scanner.discovery.tools import INLET_PREFIXES

AGENT = "aggregate"
KIND_PRECEDENCE = ("llm", "handoff", "tool", "shell", "file", "network")
DEFAULT_POSITION = {
    "llm": "outlet",
    "handoff": "junction",
    "shell": "outlet",
    "network": "outlet",
    "file": "outlet",
}
SINK_ENDPOINT_KIND = {"network": "network", "shell": "shell", "file_write": "file"}
SINK_LAYER = {"network": "L1", "shell": "L3", "file": "L3"}  # HTTP clients are instrumented


def _position(kind: str, symbol: str, detail: dict[str, Any]) -> str:
    if detail.get("position"):
        return str(detail["position"])
    if kind == "tool":
        return "inlet" if symbol.rsplit(".", 1)[-1].startswith(INLET_PREFIXES) else "outlet"
    return DEFAULT_POSITION.get(kind, "outlet")


def _gap_text(ep: dict[str, Any]) -> str:
    if ep.get("unresolved"):
        what = "unresolved model-like call"
        tail = "needs review"
    else:
        tail = "needs decorator"
        what = {
            "llm": "custom http client"
            if ep.get("sdk") in {"custom", "raw-http"}
            else "model call",
            "tool": "plain function tool",
            "file": "file tool",
            "shell": "shell command",
            "network": "outbound http",
            "handoff": "handoff function",
        }.get(ep["kind"], ep["kind"])
    return f"{what} in {ep['file']} ({ep['symbol']}) — {tail}"


def aggregate(
    index: SourceIndex,
    findings: dict[str, list[dict[str, Any]]],
    repo_id: str,
    existing: Manifest | None = None,
) -> tuple[dict[str, Any], AgentReport]:
    report = AgentReport(
        agent=AGENT,
        started_at=datetime.now(UTC),
        inputs={k: len(v) for k, v in sorted(findings.items())},
    )
    tagged: list[tuple[str, AgentFinding]] = [
        (agent, AgentFinding.model_validate(d))
        for agent, lst in sorted(findings.items())
        for d in lst
    ]
    by_kind: dict[str, list[tuple[str, AgentFinding]]] = defaultdict(list)
    for agent, f in tagged:
        by_kind[f.kind].append((agent, f))

    # --- unknowns: resolved by the fallback or left for review ----------------------------
    resolved = {
        (f.file, f.line)
        for _, f in by_kind["llm"] + by_kind["not_llm"]
        if f.detail.get("resolved_from") == UNKNOWN or f.kind == "not_llm"
    }
    candidates: list[tuple[str, AgentFinding]] = [
        (a, f) for a, f in tagged if f.kind in ENDPOINT_KINDS
    ]
    for agent, f in by_kind[UNKNOWN]:
        if (f.file, f.line) in resolved:
            continue
        candidates.append(
            (
                agent,
                f.model_copy(
                    update={
                        "kind": "network",
                        "confidence": 0.4,
                        "detail": {
                            **f.detail,
                            "unresolved": True,
                            "position": "outlet",
                            "layer": "L3",
                        },
                    }
                ),
            )
        )

    # --- 1. conflicts at the same call site ------------------------------------------------
    conflicts: list[dict[str, Any]] = []
    sites: dict[tuple, list[tuple[str, AgentFinding]]] = defaultdict(list)
    for agent, f in candidates:
        if f.line is not None:
            sites[(f.file, f.symbol, f.line)].append((agent, f))
    dropped: set[int] = set()
    for site, group in sites.items():
        kinds = {f.kind for _, f in group}
        if len(kinds) < 2:
            continue
        winner = max(
            group,
            key=lambda af: (
                af[1].confidence,
                af[1].source == "rule",
                -KIND_PRECEDENCE.index(af[1].kind),
            ),
        )
        for _agent, f in group:
            if f.kind != winner[1].kind:
                dropped.add(id(f))
        c = {
            "file": site[0],
            "symbol": site[1],
            "line": site[2],
            "kinds": {
                f.kind: {"agent": a, "confidence": f.confidence, "source": f.source}
                for a, f in group
            },
            "winner": winner[1].kind,
        }
        conflicts.append(c)
        log.info(
            "endpoint kind conflict",
            **{k: v for k, v in c.items() if k != "kinds"},
            kinds=sorted(kinds),
        )
        report.actions.append(
            _action(
                "resolve_conflict",
                f"{site[0]}:{site[2]} {sorted(kinds)} → {winner[1].kind} (higher confidence)",
                site[0],
            )
        )
    candidates = [(a, f) for a, f in candidates if id(f) not in dropped]

    # --- 2. dedupe by (file, symbol, kind) ------------------------------------------------
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add(agent: str, f: AgentFinding) -> None:
        key = (f.file or "", f.symbol or "<module>", f.kind)
        ep = merged.get(key)
        if ep is None:
            merged[key] = ep = {
                "file": key[0],
                "symbol": key[1],
                "kind": f.kind,
                "line": f.line,
                "source": f.source,
                "confidence": f.confidence,
                "agents": [],
                "detail": {},
                "capabilities": [],
            }
        if agent not in ep["agents"]:
            ep["agents"].append(agent)
        if f.confidence > ep["confidence"]:
            ep["confidence"], ep["source"] = f.confidence, f.source
        if f.line and (ep["line"] is None or f.line < ep["line"]):
            ep["line"] = f.line
        for k, v in f.detail.items():
            if v not in (None, [], {}, "") and k not in ep["detail"]:
                ep["detail"][k] = v
        if not f.detail.get("unresolved"):
            ep["confirmed"] = True  # some rule or the LLM is sure about this endpoint

    for agent, f in candidates:
        add(agent, f)
    for ep in merged.values():
        if ep.get("confirmed"):
            ep["detail"].pop("unresolved", None)

    # --- 3. sinks -------------------------------------------------------------------------
    is_agent = any(
        ep["kind"] in {"llm", "tool", "handoff", "shell", "file"}
        and not ep["detail"].get("unresolved")
        for ep in merged.values()
    )
    ep_symbols = defaultdict(list)
    for ep in merged.values():
        ep_symbols[(ep["file"], ep["symbol"])].append(ep)
    sinks_summary: list[dict[str, Any]] = []
    for agent, f in by_kind["sink"]:
        sink = f.detail.get("sink")
        sinks_summary.append({"file": f.file, "line": f.line, "symbol": f.symbol, "sink": sink})
        owners = ep_symbols.get((f.file or "", f.symbol or "<module>"))
        if owners:
            for ep in owners:
                if sink not in ep["capabilities"]:
                    ep["capabilities"].append(sink)
            continue
        kind = SINK_ENDPOINT_KIND.get(str(sink))
        if kind is None or not is_agent:
            continue
        add(
            agent,
            f.model_copy(
                update={
                    "kind": kind,
                    "detail": {
                        **f.detail,
                        "position": "outlet",
                        "layer": SINK_LAYER[kind],
                        "from_sink": sink,
                    },
                }
            ),
        )

    # --- 4. IDs, positions, hashes, status --------------------------------------------------
    endpoints: list[dict[str, Any]] = []
    ids: dict[tuple, str] = {k: endpoint_id(repo_id, k[0], k[1], k[2]) for k in merged}
    counts = defaultdict(int)
    for v in ids.values():
        counts[v] += 1
    for key, ep in sorted(merged.items(), key=lambda kv: (kv[0][0], kv[1]["line"] or 0, kv[0][2])):
        eid = ids[key] if counts[ids[key]] == 1 else endpoint_id(repo_id, *key, extend=True)
        d = ep["detail"]
        sf = index.sources.get(ep["file"])
        sym = sf.symbol(ep["symbol"]) if sf else None
        code_hash = (
            sf.code_hash(ep["symbol"], ep["line"])
            if sf
            else short_hash(f"{ep['file']}:{ep['symbol']}:{d.get('target', '')}")
        )
        caps = sorted(set(ep["capabilities"]) | set(d.get("capabilities") or []))
        endpoints.append(
            {
                "id": eid,
                "file": ep["file"],
                "symbol": ep["symbol"],
                "line": ep["line"],
                "kind": ep["kind"],
                "position": _position(ep["kind"], ep["symbol"], d),
                "layer": d.get("layer", "L3"),
                "source": ep["source"],
                "confidence": round(ep["confidence"], 2),
                "code_hash": code_hash,
                "sdk": d.get("sdk"),
                "target": d.get("target"),
                "signature": (sym.signature if sym else d.get("signature")) or None,
                "docstring": (sym.docstring if sym else "") or None,
                "params": sym.params if sym else [],
                "tool_schema": d.get("tool_schema"),
                "capabilities": caps,
                "decorated": bool(d.get("decorated")),
                "unresolved": bool(d.get("unresolved")),
                "agents": sorted(ep["agents"]),
            }
        )
    comparison = compare(endpoints, existing)
    for ep in endpoints:
        ep["status"] = comparison["status"][ep["id"]]
    gaps = [
        _gap_text(ep)
        for ep in endpoints
        if (ep["layer"] == "L3" and not ep["decorated"]) or ep["unresolved"]
    ]

    # --- 5. repo model --------------------------------------------------------------------
    def details(kind: str) -> list[dict[str, Any]]:
        return [
            {"file": f.file, "line": f.line, "symbol": f.symbol, **f.detail}
            for _, f in by_kind[kind]
        ]

    session = next((f.detail.get("session") for _, f in by_kind["session_source"]), "generated")
    model = {
        "repo_id": repo_id,
        "frameworks": [
            {
                "name": f.detail["name"],
                "version": f.detail.get("version"),
                "sources": f.detail.get("sources", []),
            }
            for _, f in by_kind["framework"]
        ],
        "session_source": session,
        "entry_points": details("entry_point"),
        "loops": details("loop"),
        "sub_agents": sorted({f.symbol or "" for _, f in by_kind["sub_agent"]}),
        "prompts": details("prompt"),
        "secrets": [
            {"file": f.file, "line": f.line, "type": f.detail["type"], "hash8": f.detail["hash8"]}
            for _, f in by_kind["secret"]
        ],
        "env_files": details("env_file"),
        "permission_configs": details("permission_config"),
        "mcp_servers": details("mcp_server"),
        "base_url_envs": sorted({f.symbol or "" for _, f in by_kind["base_url_env"]}),
        "sinks": sinks_summary,
        "endpoints": endpoints,
        "gaps": gaps,
        "conflicts": conflicts,
        "comparison": {k: v for k, v in comparison.items() if k != "status"},
        "unknown": [
            {
                "file": f.file,
                "line": f.line,
                "symbol": f.symbol,
                "resolved": (f.file, f.line) in resolved,
            }
            for _, f in by_kind[UNKNOWN]
        ],
    }
    for ep in endpoints:
        report.findings.append(
            AgentFinding(
                kind=ep["kind"],
                file=ep["file"],
                line=ep["line"],
                symbol=ep["symbol"],
                source=ep["source"],
                confidence=ep["confidence"],
                detail={"id": ep["id"], "status": ep["status"]},
            )
        )
    report.finished_at = datetime.now(UTC)
    return model, report


def compare(endpoints: list[dict[str, Any]], existing: Manifest | None) -> dict[str, Any]:
    status: dict[str, str] = {}
    out: dict[str, list[str]] = {"new": [], "changed": [], "unchanged": [], "missing": []}
    old = {e.id: e for e in existing.endpoints} if existing else {}
    for ep in endpoints:
        prior = old.get(ep["id"])
        if prior is None:
            s = "new"
        elif prior.code_hash and prior.code_hash != ep["code_hash"]:
            s = "changed"
        else:
            s = "unchanged"
        status[ep["id"]] = s
        out[s].append(ep["id"])
    seen = {ep["id"] for ep in endpoints}
    out["missing"] = sorted(i for i, e in old.items() if i not in seen and e.status != "removed")
    return {**out, "status": status}


def _action(action: str, reason: str, file: str | None):
    from telltale_core.models import AgentAction  # noqa: PLC0415

    return AgentAction(action=action, reason=reason, file=file)
