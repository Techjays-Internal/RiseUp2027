"""The LangGraph agent: a fixed, auditable route with one agentic step.

    load_order -> check_auth -+-> get_policy -> gather_evidence <-> evidence_tools
                              |                      |
                              |                   evaluate
                              |                      |
                              +-----------------> set_status -> clinician_review (interrupt) -> END

Only gather_evidence decides its own next step (which tools to call, when to stop).
set_status is the only node that writes the status, and it is plain code.
Every path ends at clinician_review, which pauses with interrupt(); nothing is ever submitted.
"""
from __future__ import annotations

import functools
import json
import time
from datetime import datetime, timezone
from typing import Any, Callable, TypedDict

from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from . import data, llm, prompts
from .config import get_settings
from .schemas import ClinicianDecision, EvaluationOutput, Packet
from .status_rules import apply_red_flag_bypass, decide_status
from .tools import LLM_TOOLS, check_auth_required, run_tool
from .tracing import Tracer, get_tracer, preview

TOOL_SCHEMAS = [convert_to_openai_tool(t) for t in LLM_TOOLS]
NODES = ["load_order", "check_auth", "get_policy", "gather_evidence", "evidence_tools",
         "evaluate", "set_status", "clinician_review"]


class CaseState(TypedDict, total=False):
    """One case's state. Plain JSON values so any checkpointer can store it;
    Pydantic validates at the edges (model output, final packet, clinician input)."""
    run_id: str
    case_id: str
    patient: dict
    order: dict
    insurer: str
    insurer_name: str
    auth_required: bool
    auth_reason: str
    criteria: list[dict]
    messages: list[dict]          # gather_evidence conversation (OpenAI message format)
    evidence: list[dict]          # {id, kind, summary, content}: everything the model may cite
    tools_called: list[str]
    search_seq: int
    evidence_steps: int
    evidence_incomplete: bool
    gather_summary: str
    criterion_results: list[dict]
    red_flag: dict
    missing_items: list[dict]
    status: str
    status_reason: str
    summary: str
    packet: dict
    clinician_review: dict


def traced(name: str) -> Callable:
    """Log node start/end (with latency) to the run's trace."""
    def deco(fn: Callable[[CaseState, Tracer], dict]) -> Callable[[CaseState], dict]:
        @functools.wraps(fn)
        def wrapper(state: CaseState) -> dict:
            tracer = get_tracer(state["run_id"])
            t0 = time.time()
            tracer.log("node_start", node=name)
            update = fn(state, tracer)
            tracer.log("node_end", node=name, latency_ms=int((time.time() - t0) * 1000),
                       updated=sorted(update.keys()))
            return update
        return wrapper
    return deco


def _record_summary(kind: str, r: dict[str, Any]) -> str:
    if kind == "Condition":
        return f"{r.get('code')} {r.get('display')} (onset {r.get('onset')}, {r.get('clinical_status')})"
    if kind == "Procedure":
        return f"{r.get('date')} CPT {r.get('code')} {r.get('display')}"
    if kind == "MedicationRequest":
        return f"{r.get('medication')} from {r.get('authored_on')} ({r.get('status')})"
    if kind == "Observation":
        return f"{r.get('date')} {r.get('display')}: {r.get('value')}"
    if kind == "ImagingStudy":
        return f"{r.get('date')} {r.get('modality')} {r.get('body_site')}: {r.get('summary')}"
    if kind == "Encounter":
        return f"{r.get('date')} {r.get('type')}: {r.get('reason')}"
    if kind == "DocumentReference":
        return f"{r.get('date')} {r.get('title')} ({r.get('author')})"
    return json.dumps(r)[:160]


def _canon(arguments: str | None) -> str:
    try:
        return json.dumps(json.loads(arguments or "{}"), sort_keys=True).lower()
    except json.JSONDecodeError:
        return (arguments or "").strip().lower()


# ---------------------------------------------------------------- code nodes

@traced("load_order")
def load_order(state: CaseState, tracer: Tracer) -> dict:
    bundle = data.load_bundle(state["case_id"])
    insurer = bundle["coverage"]["insurer"]
    policy = data.load_policy()
    return {"patient": bundle["patient"], "order": bundle["order"], "insurer": insurer,
            "insurer_name": policy["insurers"].get(insurer, {}).get("name", insurer),
            "evidence": [], "tools_called": [], "search_seq": 0, "evidence_steps": 0,
            "evidence_incomplete": False, "messages": []}


@traced("check_auth")
def check_auth(state: CaseState, tracer: Tracer) -> dict:
    res = check_auth_required(state["insurer"], state["order"]["cpt"])
    tracer.log("decision", node="check_auth", auth_required=res["required"], reason=res["reason"])
    return {"auth_required": res["required"], "auth_reason": res["reason"]}


def route_after_auth(state: CaseState) -> str:
    return "get_policy" if state["auth_required"] else "set_status"


@traced("get_policy")
def get_policy(state: CaseState, tracer: Tracer) -> dict:
    criteria = data.insurer_criteria(state["insurer"])
    tracer.log("decision", node="get_policy", criteria=[c["id"] for c in criteria],
               insurer=state["insurer"])
    return {"criteria": criteria}


# ---------------------------------------------------------------- the agentic step

@traced("gather_evidence")
def gather_evidence(state: CaseState, tracer: Tracer) -> dict:
    max_steps = get_settings().max_steps
    steps = state.get("evidence_steps", 0)
    messages = list(state.get("messages") or [])
    if not messages:
        messages = [
            {"role": "system", "content": prompts.gather_system(state, state["criteria"], max_steps)},
            {"role": "user", "content": f"Gather evidence for case {state['case_id']}."},
        ]
    final_turn = steps + 1 >= max_steps
    if final_turn:
        messages.append({"role": "user", "content": "Step limit reached. Do not call tools. "
                         "Summarise the evidence you have per criterion, citing IDs."})
    res = llm.chat(messages, tracer=tracer, node="gather_evidence",
                   tools=None if final_turn else TOOL_SCHEMAS)
    msg = res.as_message()
    if msg.get("tool_calls") and not msg["content"]:
        msg["content"] = None
    messages.append(msg)
    update: dict[str, Any] = {"messages": messages, "evidence_steps": steps + 1}
    if not res.tool_calls:
        update["gather_summary"] = res.content
    if final_turn:
        update["evidence_incomplete"] = True
        tracer.log("guardrail", node="gather_evidence",
                   message=f"Step limit ({max_steps}) reached; evidence marked incomplete")
    return update


def route_after_gather(state: CaseState) -> str:
    last = (state.get("messages") or [{}])[-1]
    return "evidence_tools" if last.get("tool_calls") else "evaluate"


@traced("evidence_tools")
def evidence_tools(state: CaseState, tracer: Tracer) -> dict:
    messages = list(state["messages"])
    evidence = list(state.get("evidence") or [])
    known = {e["id"] for e in evidence}
    tools_called = list(state.get("tools_called") or [])
    seq = state.get("search_seq", 0)

    def add(eid: str, kind: str, summary: str, content: Any) -> None:
        if eid not in known:
            known.add(eid)
            evidence.append({"id": eid, "kind": kind, "summary": summary, "content": content})

    # Signatures of every earlier tool call, so exact repeats are not re-run (cheap loop guard).
    seen = {(c["function"]["name"], _canon(c["function"]["arguments"]))
            for m in messages[:-1] if m.get("role") == "assistant" for c in (m.get("tool_calls") or [])}

    for tc in messages[-1]["tool_calls"]:
        name = tc["function"]["name"]
        try:
            args = json.loads(tc["function"]["arguments"] or "{}")
        except json.JSONDecodeError:
            args = {}
        t0 = time.time()
        sig = (name, _canon(tc["function"]["arguments"]))
        if sig in seen:
            tools_called.append(name)
            tracer.log("guardrail", node="evidence_tools", tool=name, args=args,
                       message="Duplicate tool call skipped (same tool and arguments as an earlier call)")
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(
                {"note": "You already made this exact call; its result is earlier in the conversation. "
                         "Do not repeat it. If the evidence is absent, record it as absent and move on."})})
            continue
        seen.add(sig)
        result = run_tool(name, args, case_id=state["case_id"], order_date=state["order"]["date"])
        latency = int((time.time() - t0) * 1000)
        tools_called.append(name)

        if "error" not in result:
            seq += 1
            if name == "search_chart":
                sid = f"search-{seq}"
                result = {"search_id": sid, **result}
                ids = [r["id"] for r in result["results"]]
                add(sid, "Search", f"search_chart({result['resource_type']}, '{result['query']}') -> "
                    f"{result['count']} result(s)", {"resource_type": result["resource_type"],
                                                    "query": result["query"], "count": result["count"],
                                                    "result_ids": ids})
                for r in result["results"]:
                    add(r["id"], result["resource_type"], _record_summary(result["resource_type"], r), r)
                result_preview = (f"{result['count']} result(s): {', '.join(ids[:8])}" if ids
                                  else "0 results")
            elif name == "read_note":
                found = data.find_record(state["case_id"], args["note_id"])
                meta = found[1] if found else {}
                eid = args["note_id"]
                evidence = [e for e in evidence if e["id"] != eid]  # replace excerpt with full text
                known.discard(eid)
                add(eid, "DocumentReference", _record_summary("DocumentReference", meta),
                    {**{k: v for k, v in meta.items() if k != "file"}, "text": result["text"]})
                result_preview = preview(result["text"], 160)
            else:  # count_weeks
                cid = f"calc-{seq}"
                result = {"calc_id": cid, **result}
                add(cid, "Calculation", f"count_weeks: {result['n_dates']} dates, {result['first']} to "
                    f"{result['last']} = {result['span_weeks']} weeks", result)
                result_preview = f"{result['span_weeks']} weeks ({result['first']} to {result['last']})"
        else:
            result_preview = result["error"]

        tracer.log("tool_call", node="evidence_tools", tool=name, args=args,
                   result_preview=result_preview, error="error" in result, latency_ms=latency)
        content = json.dumps(result, default=str)
        if len(content) > 8000:
            content = content[:8000] + "…(truncated)"
        messages.append({"role": "tool", "tool_call_id": tc["id"], "content": content})

    return {"messages": messages, "evidence": evidence, "tools_called": tools_called, "search_seq": seq}


# ---------------------------------------------------------------- structured judgement

@traced("evaluate")
def evaluate(state: CaseState, tracer: Tracer) -> dict:
    evidence = state.get("evidence") or []
    messages = prompts.evaluate_messages(state, state["criteria"], evidence, state.get("gather_summary", ""))
    parsed: EvaluationOutput | None = None
    for attempt in range(2):  # first try + one repair turn
        res = llm.chat(messages, tracer=tracer, node="evaluate")
        try:
            parsed = EvaluationOutput.model_validate(llm.extract_json(res.content))
            break
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            err = preview(str(exc), 600)
            tracer.log("guardrail", node="evaluate", message=f"Invalid model output (attempt {attempt + 1})",
                       error=err)
            messages = messages + [{"role": "assistant", "content": res.content},
                                   {"role": "user", "content": prompts.REPAIR.format(error=err)}]

    if parsed is None:
        results = [{"id": c["id"], "status": "insufficient_evidence", "evidence_ids": [],
                    "rationale": "Evaluation output could not be validated after one repair attempt."}
                   for c in state["criteria"]]
        return {"criterion_results": results, "red_flag": {"present": False}, "summary":
                "Automatic evaluation failed; clinician to review the chart directly."}

    valid_ids = {e["id"] for e in evidence}
    by_id = {e["id"]: e for e in evidence}
    required_weeks = data.load_policy()["insurers"][state["insurer"]]["conservative_therapy_weeks"]
    results = []
    for r in parsed.criteria:
        item = r.model_dump()
        item["guardrail_notes"] = []
        bad = [i for i in item["evidence_ids"] if i not in valid_ids]
        if bad:
            item["evidence_ids"] = [i for i in item["evidence_ids"] if i in valid_ids]
            item["guardrail_notes"].append(f"Dropped citations not in gathered evidence: {', '.join(bad)}")
            tracer.log("guardrail", node="evaluate", criterion=r.id,
                       message=f"Dropped citations not in gathered evidence: {bad}")
        if item["status"] == "met" and not item["evidence_ids"]:
            item["status"] = "insufficient_evidence"
            item["guardrail_notes"].append("Marked 'met' without a valid citation; downgraded")
            tracer.log("guardrail", node="evaluate", criterion=r.id,
                       message="'met' without valid citation -> insufficient_evidence")
        if item["id"] == "C2" and item["status"] == "met":
            # The comparison with the insurer's minimum is done in code: the model once cited
            # "5.0 weeks" from count_weeks and still called a 6-week requirement met.
            spans = [by_id[i]["content"].get("span_weeks") for i in item["evidence_ids"]
                     if by_id[i]["kind"] == "Calculation" and isinstance(by_id[i]["content"], dict)]
            spans = [w for w in spans if isinstance(w, (int, float))]
            if spans and max(spans) < required_weeks:
                item["status"] = "not_met"
                msg = (f"Cited count_weeks span is {max(spans)} weeks, below the required {required_weeks}; "
                       "'met' changed to not_met")
                item["guardrail_notes"].append(msg)
                tracer.log("guardrail", node="evaluate", criterion="C2", message=msg)
        results.append(item)

    for note in apply_red_flag_bypass(results, state["criteria"]):
        tracer.log("guardrail", node="evaluate", message=note)

    c4 = next(r for r in results if r["id"] == "C4")
    red_flag = parsed.red_flag.model_dump()
    red_flag["present"] = c4["status"] == "met"  # C4 is the source of truth
    if red_flag["present"] and not red_flag["evidence_ids"]:
        red_flag["evidence_ids"] = c4["evidence_ids"]
    red_flag["evidence_ids"] = [i for i in red_flag["evidence_ids"] if i in valid_ids]
    return {"criterion_results": results, "red_flag": red_flag, "summary": parsed.summary}


# ---------------------------------------------------------------- status (code only) + pause

@traced("set_status")
def set_status(state: CaseState, tracer: Tracer) -> dict:
    ev_by_id = {e["id"]: e for e in state.get("evidence") or []}
    if not state["auth_required"]:
        status, reason, missing = "no_auth_required", state["auth_reason"], []
        criteria_out: list[dict] = []
        summary = (f"{state['auth_reason']}. No evidence search was needed. The coordinator can schedule the "
                   f"study after clinician sign-off.")
    else:
        results = state["criterion_results"]
        status, reason, missing = decide_status(results, state["criteria"], state.get("evidence_incomplete", False))
        summary = state.get("summary", "")
        crit_by_id = {c["id"]: c for c in state["criteria"]}
        criteria_out = []
        for r in results:
            c = crit_by_id[r["id"]]
            criteria_out.append({
                "id": r["id"], "title": c["title"], "text": c["text"], "status": r["status"],
                "rationale": r["rationale"], "guardrail_notes": r.get("guardrail_notes", []),
                "evidence": [{"id": i, "kind": ev_by_id[i]["kind"], "summary": ev_by_id[i]["summary"]}
                             for i in r["evidence_ids"] if i in ev_by_id],
            })
        criteria_out.sort(key=lambda x: x["id"])

    packet = Packet(
        case_id=state["case_id"], run_id=state["run_id"], patient=state["patient"], insurer=state["insurer"],
        insurer_name=state["insurer_name"], order=state["order"], auth_required=state["auth_required"],
        auth_reason=state["auth_reason"], status=status, status_reason=reason, criteria=criteria_out,
        missing_items=missing, red_flag=state.get("red_flag") or {}, summary=summary,
        evidence_steps=state.get("evidence_steps", 0), evidence_incomplete=state.get("evidence_incomplete", False),
        tools_called=state.get("tools_called") or [],
    ).model_dump()
    tracer.log("result", node="set_status", status=status, status_reason=reason,
               missing_items=[m["code"] for m in missing], output=packet,
               tokens_in_total=tracer.tokens_in, tokens_out_total=tracer.tokens_out,
               elapsed_ms_total=tracer.totals()["elapsed_ms"])
    return {"status": status, "status_reason": reason, "missing_items": missing, "packet": packet}


def clinician_review(state: CaseState) -> dict:
    """Pause for the ordering clinician. Not wrapped in @traced: on resume LangGraph re-runs
    the node from the top, so only the post-interrupt part logs."""
    raw = interrupt({"packet": state["packet"],
                     "allowed_decisions": ["sign_off", "return_for_info", "decline_to_submit"]})
    decision = ClinicianDecision.model_validate(raw).model_dump()
    decision["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tracer = get_tracer(state["run_id"])
    tracer.log("clinician_decision", node="clinician_review", **decision)
    return {"clinician_review": decision}


def build_graph(checkpointer: Any = None):
    g = StateGraph(CaseState)
    g.add_node("load_order", load_order)
    g.add_node("check_auth", check_auth)
    g.add_node("get_policy", get_policy)
    g.add_node("gather_evidence", gather_evidence)
    g.add_node("evidence_tools", evidence_tools)
    g.add_node("evaluate", evaluate)
    g.add_node("set_status", set_status)
    g.add_node("clinician_review", clinician_review)

    g.add_edge(START, "load_order")
    g.add_edge("load_order", "check_auth")
    g.add_conditional_edges("check_auth", route_after_auth, ["get_policy", "set_status"])
    g.add_edge("get_policy", "gather_evidence")
    g.add_conditional_edges("gather_evidence", route_after_gather, ["evidence_tools", "evaluate"])
    g.add_edge("evidence_tools", "gather_evidence")
    g.add_edge("evaluate", "set_status")
    g.add_edge("set_status", "clinician_review")
    g.add_edge("clinician_review", END)
    return g.compile(checkpointer=checkpointer if checkpointer is not None else MemorySaver())
