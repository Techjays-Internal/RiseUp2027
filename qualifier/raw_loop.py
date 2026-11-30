"""Tuesday: a hand-rolled agent loop with NO framework (Anthropic SDK only).

model call -> tool calls -> tool results -> repeat, until the model calls
`submit_qualification` or MAX_STEPS is hit. Written first on purpose, to see what a
framework actually does for us (see DECISIONS.md, "What was tedious to hand-roll").

Run:  uv run python -m qualifier.cli --agent raw --email <email> --message "<text>"
"""

from __future__ import annotations

import copy
import json
import time
from typing import Any, Callable

from pydantic import ValidationError

from . import config
from .finalize import capture_score, finalize
from .prompts import INLINE_SYSTEM_PROMPT, user_message
from .schema import AgentSubmission
from .tools import TOOL_FUNCS
from .tracing import Tracer

_STR, _BOOL = {"type": "string"}, {"type": "boolean"}

# --- Hand-written tool schemas (tedious part #1: kept in sync with tools.py by hand) ---
TOOL_SCHEMAS: dict[str, dict] = {
    "crm_lookup": {
        "description": "Look up a contact in the CRM by email. Returns lead_id, firmographics, role and engagement, or found=false.",
        "input_schema": {"type": "object", "properties": {"email": _STR}, "required": ["email"]},
    },
    "enrich_company": {
        "description": "Company profile by CRM account_id, by web domain or by company name. Use the email's domain when the contact is not in the CRM.",
        "input_schema": {"type": "object", "properties": {"account_id": _STR, "domain": _STR, "name": _STR}},
    },
    "deal_history": {
        "description": "Past deals with a company (service, amount, won or lost). Tells you if they are an existing client.",
        "input_schema": {"type": "object", "properties": {"account_id": _STR}, "required": ["account_id"]},
    },
    "match_service": {
        "description": "Find which of our services fits a need described in the lead's own words. Returns matches and the full service list.",
        "input_schema": {"type": "object", "properties": {"need": _STR}, "required": ["need"]},
    },
    "search_crm": {
        "description": "Search the whole CRM for a name or keywords from the message: companies (name, trading name, former "
                       "name, domain, close spellings), contacts by person name, rep notes from earlier conversations, and "
                       "delivered projects. Use it when a lookup finds nothing, finds several matches, or the message "
                       "mentions a name, place or project.",
        "input_schema": {"type": "object", "required": ["query"], "properties": {
            "query": _STR, "kind": {"type": "string", "enum": ["any", "company", "contact", "note", "project"]}}},
    },
    "find_similar_projects": {
        "description": "Projects we have delivered before that are similar to the need described, for any client. "
                       "Use it to point to relevant past work in the email.",
        "input_schema": {"type": "object", "required": ["need"], "properties": {"need": _STR, "industry": _STR}},
    },
    "account_notes": {
        "description": "Rep notes from earlier conversations with a company.",
        "input_schema": {"type": "object", "required": ["account_id"], "properties": {"account_id": _STR}},
    },
    "score_lead": {
        "description": "Score a lead from the signals you read in the message. Code reads the CRM, adds the points, picks the "
                       "tier, routes to a rep and returns the email type. Call once, after your lookups.",
        "input_schema": {"type": "object", "required": ["email"], "properties": {
            "email": _STR,
            "lead_id": {**_STR, "description": "from crm_lookup when the contact is in the CRM"},
            "account_id": {**_STR, "description": "from enrich_company when the contact is new but the company is known"},
            "pain": _BOOL, "timeline": _BOOL, "budget": _BOOL, "asks_for_call": _BOOL,
            "service_id": {**_STR, "description": "from match_service"},
            "service_fit": {"type": "string", "enum": ["strong", "partial", "none"]},
            "stated_seniority": {"type": "string", "enum": ["c_suite", "vp", "director", "manager", "individual_contributor", ""],
                                 "description": "only for contacts not in the CRM"},
            "disqualify_reason": {"type": "string", "enum": ["student", "job_seeker", "vendor", "competitor", "spam", ""]},
            "injection_suspected": _BOOL, "conflict_with_crm": _BOOL,
        }},
    },
}


def _inline_refs(schema: dict) -> dict:
    """Pydantic emits $defs/$ref for nested models; inline them so the schema is self-contained (tedious part #2)."""
    defs = schema.pop("$defs", {})

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(copy.deepcopy(defs[node["$ref"].split("/")[-1]]))
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


SUBMIT_TOOL = {
    "name": "submit_qualification",
    "description": "Submit your reasons and the email draft. Call exactly once, as your last action, after score_lead.",
    "input_schema": _inline_refs(AgentSubmission.model_json_schema()),
}


def run(email: str, message: str, model: str | None = None, *, client: Any = None,
        tools: dict[str, Callable] | None = None, max_steps: int | None = None, tracer: Tracer | None = None) -> dict:
    model = model or config.MODEL
    tools, cap = capture_score(TOOL_FUNCS if tools is None else tools)  # score_lead's output is kept for finalize()
    max_steps = max_steps or config.MAX_STEPS
    if client is None:
        from . import llm
        client = llm.client()  # subAPI by default, or the Anthropic API (config.LLM_BACKEND)
    tracer = tracer or Tracer("raw", model, meta={"email": email})

    tool_defs = [{"name": n, **TOOL_SCHEMAS[n]} for n in tools] + [SUBMIT_TOOL]
    messages: list[dict] = [{"role": "user", "content": user_message(email, message)}]
    result, status = None, "max_steps"

    for _ in range(max_steps):  # hard cap: the loop can never run forever
        t0 = time.perf_counter()
        try:
            resp = client.messages.create(model=model, max_tokens=config.MAX_TOKENS, system=INLINE_SYSTEM_PROMPT,
                                          tools=tool_defs, messages=messages)
        except Exception as e:  # tedious part #3: retries/backoff are not handled here yet (Week 2)
            tracer.emit("error", where="model", error=str(e))
            status = "model_error"
            break
        requested = [b.name for b in resp.content if b.type == "tool_use"]
        text = " ".join(b.text for b in resp.content if b.type == "text")
        tracer.model_call(model, resp.usage.input_tokens, resp.usage.output_tokens, (time.perf_counter() - t0) * 1000,
                          stop_reason=resp.stop_reason, requested_tools=requested, text=text[:500])
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})

        if resp.stop_reason != "tool_use":
            status = "no_submit"  # model stopped talking without submitting
            break

        tool_results = []
        for block in (b for b in resp.content if b.type == "tool_use"):
            t1 = time.perf_counter()
            if block.name == "submit_qualification":
                err = None
                try:
                    final, final_status = finalize(email, block.input, cap)
                    if final_status == "no_score":
                        err = "No score yet. Call score_lead first, then submit again."
                except ValidationError as e:
                    err = f"Schema validation failed, fix and resubmit: {e.errors()[:5]}"
                if err:
                    tracer.tool_call(block.name, block.input, None, (time.perf_counter() - t1) * 1000, error=err)
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": err, "is_error": True})
                else:
                    result, status = final, "ok"
                    tracer.tool_call(block.name, block.input, "accepted", (time.perf_counter() - t1) * 1000)
                    tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": "accepted"})
                continue
            fn = tools.get(block.name)
            try:
                out = fn(**block.input) if fn else {"error": f"unknown tool {block.name}"}
                err = None
            except Exception as e:  # return the error to the model instead of crashing
                out, err = {"error": str(e)}, str(e)
            tracer.tool_call(block.name, block.input, out, (time.perf_counter() - t1) * 1000, error=err)
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(out, default=str),
                                 **({"is_error": True} if err else {})})
        messages.append({"role": "user", "content": tool_results})
        if status == "ok":
            break

    summary = tracer.end(status, output=result)
    return {"result": result, "status": status, "trace": summary}
