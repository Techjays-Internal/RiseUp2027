"""Name node: give every endpoint a readable ``agent › action`` name.

Batched structured-output calls (≈25 endpoints per call, grouped by file, up to 4 in
parallel; M07-Q2) through ``telltale_core.llm``. Names are cached by code hash, locked names
in ``telltale.yaml`` are never changed, low-confidence or failed names fall back to rule
names flagged ``needs_review``, and the prompt/model version is recorded per name.
"""

from __future__ import annotations

import contextvars
import json
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.manifest import Manifest
from telltale_core.models import AgentFinding, AgentReport
from telltale_core.schema import NameSource
from telltale_scanner.discovery.source import SourceIndex
from telltale_scanner.naming import rules
from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.naming.prompt import SYSTEM_PROMPT, build_prompt, safe

AGENT = "name"
PURPOSE = "naming"
PROMPT_VERSION = "naming-v3"  # E01-T05: llm actions named by purpose; 40-char total spelled out

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "endpoints": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string", "maxLength": rules.MAX_NAME},
                    "description": {"type": "string"},
                    "position": {"type": "string", "enum": list(rules.POSITIONS)},
                    "kind": {"type": "string", "enum": list(rules.KINDS)},
                    "data_categories": {"type": "array", "items": {"type": "string"}},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
                "required": [
                    "id",
                    "name",
                    "description",
                    "position",
                    "kind",
                    "data_categories",
                    "confidence",
                ],
            },
        }
    },
    "required": ["endpoints"],
}

TASK = (
    "Name each endpoint of this AI agent for a monitoring dashboard. For every endpoint id "
    f"return: name in the form '<agent>{rules.SEP}<action>' (at most {rules.MAX_NAME} "
    "characters, action is a short snake_case verb phrase, e.g. 'support-agent › "
    "search_orders'); description (one plain sentence, at most 100 characters, what it does "
    "for the agent); position (inlet = brings outside data into the agent, outlet = sends "
    "data out, junction = hands work to another agent); kind (llm, tool, shell, file, network "
    "or handoff); data_categories (snake_case kinds of data that flow through it, e.g. "
    "customer_id, email, order_history, payment_amount, credentials, file_contents, "
    "shell_command, free_text; empty if none); confidence between 0 and 1. For an llm "
    "endpoint, name the action after what this agent uses the model for (e.g. 'plan_reply', "
    "'answer_weather', 'fix_lint'), inferred from the code, the agent name, the symbol and the "
    "other endpoints; never a name that only says it calls a model (call_llm, call_model, "
    f"chat, complete, step). The {rules.MAX_NAME}-character limit counts the whole name, the "
    "agent name and ' › ' included: subtract the agent name's length and keep every action "
    "within what is left (use short words)."
)


class NameCache:
    """``{work_dir}/name_cache.json``: names keyed by endpoint ID, code hash, model, prompt."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.data: dict[str, dict[str, Any]] = {}
        if path and path.is_file():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                self.data = {}

    @staticmethod
    def key(ep: dict[str, Any], model: str) -> str:
        return f"{PROMPT_VERSION}|{model}|{ep['id']}|{ep['code_hash']}"

    def get(self, ep: dict[str, Any], model: str) -> dict[str, Any] | None:
        return self.data.get(self.key(ep, model))

    def put(self, ep: dict[str, Any], model: str, value: dict[str, Any]) -> None:
        with self._lock:
            self.data[self.key(ep, model)] = value

    def get_raw(self, key: str) -> dict[str, Any] | None:
        return self.data.get(key)

    def put_raw(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            self.data[key] = value

    def save(self) -> None:
        if self.path is None:
            return
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")
            tmp.replace(self.path)


def _payload_item(
    ep: dict[str, Any],
    index: SourceIndex,
    excerpt_lines: int = 20,
    excerpt_chars: int = 2500,
) -> dict[str, Any]:
    """One endpoint for the naming prompt. The code excerpt is fetched on demand from the
    snapshot and capped (``harness.prompt_excerpt_lines`` / ``_chars``; docs/harness/CONTEXT.md)."""
    sf = index.sources.get(ep["file"])
    code = (
        sf.excerpt(ep["line"] or 1, ep["symbol"], max_lines=excerpt_lines)
        if sf
        else (ep.get("target") or "")
    )
    schema = ep.get("tool_schema")
    return {
        "id": ep["id"],
        "file": ep["file"],
        "symbol": ep["symbol"],
        "kind": ep["kind"],
        "position": ep["position"],
        "signature": safe(ep.get("signature"), 300),
        "docstring": safe(ep.get("docstring"), 300),
        "tool_schema": safe(json.dumps(schema), 1500) if schema else "",
        "target": safe(str(ep.get("target") or ""), 200),
        "capabilities": ep.get("capabilities", []),
        "code": safe(code, excerpt_chars),
    }


def batches(endpoints: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    """Group by file, then pack files into batches of at most ``size`` endpoints."""
    by_file: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ep in endpoints:
        by_file[ep["file"]].append(ep)
    out: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for file in sorted(by_file):
        group = by_file[file]
        while group:
            room = size - len(current)
            if room <= 0:
                out.append(current)
                current, room = [], size
            current += group[:room]
            group = group[room:]
    if current:
        out.append(current)
    return out


def _valid(item: Any, ids: set[str], min_conf: float) -> dict[str, Any] | None:
    if not isinstance(item, dict) or item.get("id") not in ids:
        return None
    try:
        conf = float(item.get("confidence"))
    except (TypeError, ValueError):
        return None
    if not 0 <= conf <= 1 or conf < min_conf or not rules.valid_name(item.get("name")):
        return None
    if item.get("position") not in rules.POSITIONS or item.get("kind") not in rules.KINDS:
        return None
    desc = item.get("description")
    if not isinstance(desc, str) or not desc.strip():
        return None
    return {
        "name": item["name"],
        "description": " ".join(desc.split())[:160],
        "data_categories": rules.clean_categories(item.get("data_categories")),
        "confidence": round(conf, 2),
        "position": item["position"],
        "kind": item["kind"],
    }


def name_endpoints(
    endpoints: list[dict[str, Any]],
    *,
    agent: str,
    index: SourceIndex,
    runner: LLMRunner,
    existing: Manifest | None = None,
    cache: NameCache | None = None,
    batch_size: int = 25,
    parallel: int = 4,
    min_confidence: float = 0.6,
    excerpt_lines: int = 20,
    excerpt_chars: int = 2500,
) -> tuple[list[dict[str, Any]], AgentReport]:
    report = AgentReport(
        agent=AGENT,
        started_at=datetime.now(UTC),
        inputs={
            "endpoints": len(endpoints),
            "model": runner.model,
            "prompt_version": PROMPT_VERSION,
        },
    )
    cache = cache or NameCache(None)
    model = runner.model or ""
    now = datetime.now(UTC).isoformat()
    named: dict[str, dict[str, Any]] = {}
    todo: list[dict[str, Any]] = []
    prior = {e.id: e for e in existing.endpoints} if existing else {}

    def rule_based(ep: dict[str, Any], review: bool, why: str) -> dict[str, Any]:
        return {
            "name": rules.rule_name(agent, ep),
            "description": rules.rule_description(ep),
            "data_categories": [],
            "name_source": NameSource.RULE.value,
            "name_confidence": None,
            "name_model": None,
            "name_prompt_version": None,
            "needs_review": review or bool(ep.get("unresolved")),
            "name_reason": why,
        }

    for ep in endpoints:
        old = prior.get(ep["id"])
        if old is not None and old.name_locked:
            named[ep["id"]] = {
                "name": old.name,
                "description": old.description,
                "data_categories": list(old.data_categories),
                "name_source": old.name_source.value,
                "name_locked": True,
                "name_confidence": old.name_confidence,
                "name_model": old.name_model,
                "name_prompt_version": old.name_prompt_version,
                "needs_review": False,
                "name_reason": "locked",
            }
            continue
        if (
            old is not None
            and old.code_hash == ep["code_hash"]
            and old.name_source == NameSource.LLM
            and not old.needs_review
        ):
            named[ep["id"]] = {
                "name": old.name,
                "description": old.description,
                "data_categories": list(old.data_categories),
                "name_source": NameSource.LLM.value,
                "name_confidence": old.name_confidence,
                "name_model": old.name_model,
                "name_prompt_version": old.name_prompt_version,
                "needs_review": False,
                "name_reason": "manifest cache",
            }
            continue
        hit = cache.get(ep, model) if model else None
        if hit:
            named[ep["id"]] = {**hit, "name_reason": "cache"}
            continue
        todo.append(ep)

    if todo and not runner.model:
        for ep in todo:
            named[ep["id"]] = rule_based(ep, False, "no model configured (models.scanner)")
        todo = []

    def run_batch(batch: list[dict[str, Any]]) -> None:
        ids = {ep["id"] for ep in batch}
        payload = {
            "agent": agent,
            "endpoints": [_payload_item(ep, index, excerpt_lines, excerpt_chars) for ep in batch],
        }
        result = runner.call(PURPOSE, build_prompt(TASK, payload), SCHEMA, SYSTEM_PROMPT)
        items = (
            (result.parsed or {}).get("endpoints")
            if result and isinstance(result.parsed, dict)
            else None
        )
        answers = {}
        for item in items if isinstance(items, list) else []:
            v = _valid(item, ids, min_confidence)
            if v and item["id"] not in answers:
                answers[item["id"]] = v
        for ep in batch:
            a = answers.get(ep["id"])
            if a is None:
                why = (
                    "model call failed or over budget"
                    if result is None
                    else ("invalid or low-confidence model output")
                )
                named[ep["id"]] = rule_based(ep, True, why)
                continue
            value = {
                "name": a["name"],
                "description": a["description"],
                "data_categories": a["data_categories"],
                "name_source": NameSource.LLM.value,
                "name_confidence": a["confidence"],
                "name_model": runner.model,
                "name_prompt_version": PROMPT_VERSION,
                "needs_review": False,
                "named_at": now,
                "llm_position": a["position"],
                "llm_kind": a["kind"],
            }
            cache.put(ep, model, value)
            named[ep["id"]] = {**value, "name_reason": "llm"}

    if todo:
        with ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
            # H03: each batch runs in a copy of the caller's context, so its model-call spans
            # nest under the ``name`` node span and keep the scan's session ID (self-trace)
            futures = [
                pool.submit(contextvars.copy_context().run, run_batch, b)
                for b in batches(todo, batch_size)
            ]
            for f in futures:
                f.result()
        cache.save()

    out: list[dict[str, Any]] = []
    for ep in endpoints:
        n = named[ep["id"]]
        cats = list(n.get("data_categories") or [])
        for c in rules.rule_categories(ep):
            if c not in cats:
                cats.append(c)
        out.append(
            {**ep, **n, "data_categories": cats[:8], "name_locked": bool(n.get("name_locked"))}
        )
    # uniqueness: locked names claim theirs first, then everyone else in a stable order
    order = sorted(
        range(len(out)),
        key=lambda i: (
            not out[i]["name_locked"],
            out[i]["file"],
            out[i]["line"] or 0,
            out[i]["id"],
        ),
    )
    unique = rules.make_unique([out[i]["name"] for i in order])
    for i, name in zip(order, unique, strict=True):
        if name != out[i]["name"]:
            out[i]["name_reason"] = f"{out[i].get('name_reason', '')}; suffixed for uniqueness"
            out[i]["name"] = name
    s = runner.summary(PURPOSE)
    report.tokens_in, report.tokens_out, report.cost_usd = (
        s["tokens_in"],
        s["tokens_out"],
        s["cost_usd"],
    )
    report.inputs.update({"calls": s["calls"], "failed_calls": s["failed"]})
    report.errors += runner.warnings
    for ep in out:
        report.findings.append(
            AgentFinding(
                kind="name",
                file=ep["file"],
                line=ep["line"],
                symbol=ep["symbol"],
                source="llm" if ep["name_source"] == "llm" else "rule",
                confidence=ep.get("name_confidence") or 1.0 if ep["name_source"] == "llm" else 1.0,
                detail={
                    "id": ep["id"],
                    "name": ep["name"],
                    "needs_review": ep["needs_review"],
                    "reason": ep.get("name_reason"),
                },
            )
        )
    report.finished_at = datetime.now(UTC)
    return out, report
