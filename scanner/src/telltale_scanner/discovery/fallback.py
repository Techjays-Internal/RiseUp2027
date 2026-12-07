"""LLM fallback for items the rules marked ``unknown`` (custom clients, wrappers).

Only the unknown items' code excerpts are sent (redacted, as data). The model can only
classify the listed IDs; it cannot add, remove or change rule findings. Without a model, or
on failure, unknowns stay unresolved and are reported for review.
"""

from __future__ import annotations

from typing import Any

from telltale_core.models import AgentFinding, AgentReport
from telltale_scanner.discovery.common import UNKNOWN, agent_report
from telltale_scanner.discovery.source import SourceIndex
from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.naming.prompt import SYSTEM_PROMPT, build_prompt, safe

AGENT = "discover.llm_fallback"
PURPOSE = "discovery"
PROMPT_VERSION = "fallback-v1"
MIN_CONFIDENCE = 0.6

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "is_llm_call": {"type": "boolean"},
                    "kind": {"type": "string", "enum": ["llm", "network", "tool", "other"]},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason": {"type": "string"},
                },
                "required": ["id", "is_llm_call", "kind", "confidence"],
            },
        }
    },
    "required": ["items"],
}

TASK = (
    "Each item is a code site that makes an HTTP or client call our rules could not "
    "classify. For each item id, decide whether the call sends a request to a language model "
    "(an LLM completion, chat or generation API, including in-house gateways and wrappers). "
    "Return is_llm_call, kind (llm if it calls a model, otherwise network/tool/other), a "
    "confidence between 0 and 1 and a short reason."
)


def _cache_key(index: SourceIndex, f: AgentFinding, model: str | None) -> str:
    sf = index.sources.get(f.file or "")
    code_hash = sf.code_hash(f.symbol or "", f.line) if sf else ""
    return f"{PROMPT_VERSION}|{model}|{f.file}|{f.symbol}|{f.line}|{code_hash}"


def run(
    index: SourceIndex, unknowns: list[AgentFinding], runner: LLMRunner, cache: Any | None = None
) -> AgentReport:
    """Classify unknown items with the model; answers are cached by code hash."""
    with agent_report(AGENT, {"unknown": len(unknowns), "model": runner.model}) as rb:
        if not unknowns:
            return rb.report
        items = []
        by_id: dict[str, AgentFinding] = {}
        answers: dict[str, dict] = {}
        for i, f in enumerate(unknowns, 1):
            item_id = f"u{i}"
            by_id[item_id] = f
            hit = (
                cache.get_raw(_cache_key(index, f, runner.model))
                if cache and runner.model
                else None
            )
            if hit:
                answers[item_id] = {**hit, "id": item_id}
                continue
            sf = index.sources.get(f.file or "")
            excerpt = sf.excerpt(f.line or 1, f.symbol, max_lines=30) if sf else ""
            items.append(
                {
                    "id": item_id,
                    "file": f.file,
                    "symbol": f.symbol,
                    "hints": f.detail.get("hints", []),
                    "code": safe(excerpt),
                }
            )
        result = None
        if items:
            before = len(runner.calls)
            result = runner.call(
                PURPOSE, build_prompt(TASK, {"items": items}), SCHEMA, SYSTEM_PROMPT
            )
            new = runner.calls[before:]
            rb.report.tokens_in = sum(c.tokens_in for c in new)
            rb.report.tokens_out = sum(c.tokens_out for c in new)
            rb.report.cost_usd = round(sum(c.cost_usd for c in new), 6)
            fresh = _valid_answers(result.parsed if result else None, {i["id"] for i in items})
            for item_id, a in fresh.items():
                if cache is not None and runner.model:
                    cache.put_raw(_cache_key(index, by_id[item_id], runner.model), a)
            answers.update(fresh)
            if cache is not None and fresh:
                cache.save()
            if result is None:
                rb.error("no model result; unknown items left unresolved")
        for item_id, f in by_id.items():
            a = answers.get(item_id)
            if a and a["is_llm_call"] and a["kind"] == "llm" and a["confidence"] >= MIN_CONFIDENCE:
                rb.find(
                    "llm",
                    f.file,
                    f.line,
                    f.symbol,
                    source="llm",
                    confidence=round(float(a["confidence"]), 2),
                    position="outlet",
                    layer="L3",
                    sdk="custom",
                    resolved_from=UNKNOWN,
                    reason=str(a.get("reason", ""))[:200],
                    custom_client=True,
                )
                rb.act("resolve_unknown", f"model call (LLM, {a['confidence']:.2f})", f.file)
            elif a:
                rb.find(
                    "not_llm",
                    f.file,
                    f.line,
                    f.symbol,
                    source="llm",
                    confidence=round(float(a["confidence"]), 2),
                    kind_guess=a["kind"],
                )
                rb.act("resolve_unknown", f"not a model call ({a['kind']})", f.file)
    return rb.report


def _valid_answers(parsed: object, ids: set[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items"), list):
        return out
    for a in parsed["items"]:
        if not isinstance(a, dict) or a.get("id") not in ids:
            continue  # the model may only answer for the ids it was given
        try:
            conf = float(a.get("confidence"))
        except (TypeError, ValueError):
            continue
        if not 0 <= conf <= 1 or not isinstance(a.get("is_llm_call"), bool):
            continue
        if a.get("kind") not in {"llm", "network", "tool", "other"}:
            continue
        out[a["id"]] = {**a, "confidence": conf}
    return out
