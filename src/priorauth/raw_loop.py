"""Tuesday's raw agent loop: no framework.

model call -> tool call -> tool result -> repeat, until the model answers or MAX_STEPS.
Two read-only tools, hand-written JSON schemas, Pydantic validation with one repair turn,
and a JSONL trace line for every step. Kept in the repo as the baseline the framework
version is compared against (see DECISIONS.md).

    uv run python -m priorauth.raw_loop case_001
"""
from __future__ import annotations

import json
import sys
import time

from pydantic import ValidationError

from . import llm
from .config import get_settings
from .data import load_bundle
from .schemas import RawLoopAnswer
from .tools import get_policy_criteria, search_record
from .tracing import get_tracer, preview

# Hand-written tool schemas (the graph version generates these from typed functions).
TOOLS = [
    {"type": "function", "function": {
        "name": "get_policy_criteria",
        "description": "Get the prior-authorization criteria for a service and insurer.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": ["lumbar_mri"]},
            "insurer": {"type": "string", "enum": ["insurer_a", "insurer_b"]}},
            "required": ["service", "insurer"]}}},
    {"type": "function", "function": {
        "name": "search_record",
        "description": "Search one section of the patient's chart. Each result has a record ID to cite.",
        "parameters": {"type": "object", "properties": {
            "case_id": {"type": "string"},
            "resource_type": {"type": "string", "enum": ["Condition", "Procedure", "MedicationRequest",
                                                         "Observation", "ImagingStudy", "Encounter",
                                                         "DocumentReference"]},
            "query": {"type": "string", "description": "keywords; empty returns all"}},
            "required": ["case_id", "resource_type", "query"]}}},
]

SYSTEM = """You help a prior-authorization coordinator check a lumbar spine MRI order against the insurer's criteria.
You never decide coverage and never use the words approve or deny.
Use the tools to fetch the criteria, then search the chart for evidence for each criterion.
When done, reply with JSON only:
{"status": "ready_to_submit | needs_more_info | route_to_clinician | no_auth_required",
 "criteria": [{"id": "C1", "status": "met | not_met | not_applicable | insufficient_evidence",
               "rationale": "...", "evidence_ids": ["record IDs"]}, ... one for each of C1-C5],
 "missing_items": ["what documentation is missing"],
 "summary": "..."}"""


def run(case_id: str) -> dict:
    max_steps = get_settings().max_steps
    run_id = f"raw-{case_id}-{int(time.time() * 1000)}"
    tracer = get_tracer(run_id)
    bundle = load_bundle(case_id)
    tracer.log("run_start", case_id=case_id, loop="raw", max_steps=max_steps)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Case {case_id}. Insurer: {bundle['coverage']['insurer']}. "
                                    f"Order: {bundle['order']['description']} (CPT {bundle['order']['cpt']}) "
                                    f"on {bundle['order']['date']}. Reason: {bundle['order']['reason']}."},
    ]
    answer: RawLoopAnswer | None = None
    incomplete = True
    repaired = False
    for step in range(1, max_steps + 1):
        res = llm.chat(messages, tracer=tracer, node=f"raw_step_{step}", tools=TOOLS)
        messages.append(res.as_message())
        if res.tool_calls:
            for tc in res.tool_calls:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                t0 = time.time()
                if name == "get_policy_criteria":
                    result = get_policy_criteria(args.get("service", ""), args.get("insurer", "insurer_a"))
                elif name == "search_record":
                    result = search_record(args.get("case_id", case_id), args.get("resource_type", ""),
                                           args.get("query", ""))
                else:
                    result = {"error": f"unknown tool {name}"}
                tracer.log("tool_call", tool=name, args=args, result_preview=preview(result, 200),
                           latency_ms=int((time.time() - t0) * 1000))
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result)})
            continue
        # No tool calls: this should be the final answer.
        try:
            answer = RawLoopAnswer.model_validate(llm.extract_json(res.content))
            incomplete = False
            break
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            if repaired:
                tracer.log("guardrail", message="final answer invalid after repair", error=preview(str(exc), 400))
                break
            repaired = True
            tracer.log("guardrail", message="final answer invalid; sending one repair turn",
                       error=preview(str(exc), 400))
            messages.append({"role": "user", "content": f"That JSON did not validate: {exc}. Reply with corrected JSON only."})

    output = answer.model_dump() if answer else None
    tracer.log("result", output=output, incomplete=incomplete, tokens_in_total=tracer.tokens_in,
               tokens_out_total=tracer.tokens_out, cost_usd_total=tracer.totals()["cost_usd"], elapsed_ms_total=tracer.totals()["elapsed_ms"])
    return {"run_id": run_id, "incomplete": incomplete, "output": output}


if __name__ == "__main__":
    out = run(sys.argv[1] if len(sys.argv) > 1 else "case_001")
    print(json.dumps(out, indent=2))
    print(f"\ntrace: traces/{out['run_id']}.jsonl")
