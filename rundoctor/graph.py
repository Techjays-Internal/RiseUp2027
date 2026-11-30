"""The RunDoctor agent as a LangGraph graph.

Adapt input -> Profile -> Investigate (loop) -> Diagnose
  -> confident?                              -> Output
  -> screenshot that would help available?   -> Retrieve evidence -> Re-diagnose -> (same check)
  -> otherwise                               -> Ask operator -> Output (CLI) / Re-diagnose (UI)

Every node gets the tracer through config["configurable"]["tracer"].
"""

import json
import time
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import prompts
from .config import (CONFIDENCE_OK, MAX_INVESTIGATE_STEPS, MAX_RETRIEVE_ROUNDS,
                     MAX_SCREENSHOTS_PER_ROUND, MIN_CONFIDENCE)
from .llm import ask_json
from .schemas import DiagnoseOutput, Diagnosis, InvestigateDecision
from .tools import ToolError, get_screenshot_text, get_step, get_timeline, has_screenshot, load_run

MAX_ASK_ROUNDS = 2


class State(TypedDict, total=False):
    run_id: str
    interactive: bool          # True in the UI (operator can answer); False in CLI/evals
    events: list[dict]         # the run's log in the common event format
    profile: dict
    evidence: list[dict]       # everything gathered so far, shown to the model
    calls_made: list[str]      # "tool(args)" strings, for loop detection
    screenshots_seen: list[int]
    investigate_steps: int
    retrieve_rounds: int
    ask_rounds: int
    preliminary: dict          # first diagnosis (logs only)
    latest: dict               # most recent diagnosis
    stage: str                 # "preliminary" until a screenshot or operator answer is used
    questions: list[dict]
    diagnosis: dict            # final, validated Diagnosis


def _tracer(config):
    return config["configurable"]["tracer"]


def _llm(config):
    return config["configurable"]["llm"]


def _call_tool(state: State, config, name: str, fn, **args) -> dict:
    """Run a tool, time it, trace it, and turn ToolErrors into a result the model can read."""
    t0 = time.perf_counter()
    try:
        result, error = fn(**args), None
    except ToolError as e:
        result, error = {"error": str(e)}, str(e)
    summary = json.dumps(result)[:160]
    _tracer(config).add("tool_call", tool=name, args=args, latency_s=round(time.perf_counter() - t0, 2),
                        result_summary=summary, brief=_brief(name, result), error=error)
    return result


_KEY_WORDS = ("birth", "dob", "member", "name", "error", "found", "session", "dialog", "expir",
              "warning", "alert")


def _brief(name: str, r: dict) -> str:
    """A one-line, human-readable summary of a tool result (for the terminal and the UI)."""
    if "error" in r:
        return f"error: {r['error']}"
    if name == "get_timeline":
        err = r.get("final_error") or {}
        return (f"{len(r.get('steps', []))} steps, status {r.get('status')}; error at step "
                f"{err.get('step')} ({err.get('error_code')}): {err.get('message')}")
    if name == "get_step":
        value = r.get("value")
        if isinstance(value, dict):
            value = ", ".join(f"{k}={v}" for k, v in value.items())
        line = f"step {r.get('step')} {r.get('action')} {r.get('field') or ''} = {value} -> {r.get('result')}"
        notes = r.get("spec_check") or []
        return line + (f" | check: {notes[0]}" if notes else "")
    if name == "get_screenshot_text":
        if not r.get("available"):
            return r.get("note", "no screenshot")
        lines = r.get("text", "").splitlines()
        key = [ln for ln in lines if any(w in ln.lower() for w in _KEY_WORDS)] or lines
        return " | ".join(key[:3])
    return json.dumps(r)[:120]


# ---------------- nodes ----------------

def adapt_input(state: State, config) -> State:
    """Turn the run folder into the common event format. (The full multi-format adapter for
    pasted logs, CSV, zip, images... comes with the UI.)"""
    run_id = state["run_id"]
    _tracer(config).add("node", node="adapt_input")
    run, steps = load_run(run_id)  # raises ToolError on a bad run ID
    events = [{"source": "steps.json", "step": s["step"], "action": s["action"],
               "field": s.get("field"), "value": s.get("value"), "result": s.get("result"),
               "error_code": s.get("error_code"), "message": s.get("message"),
               "screenshot": s.get("screenshot") if has_screenshot(run_id, s) else None}
              for s in steps]
    shots = sum(1 for e in events if e["screenshot"])
    missing = sum(1 for s in steps if s.get("screenshot")) - shots
    summary = f"steps.json: {len(events)} step events; {shots} screenshots"
    if missing:
        summary += f"; {missing} screenshot file(s) named in the log are missing"
    _tracer(config).add("adapter", summary=summary)
    return {"events": events}


def profile(state: State, config) -> State:
    """Cheap, deterministic facts about the run, before any model call."""
    _tracer(config).add("node", node="profile")
    events = state["events"]
    failed = [e for e in events if e["result"] == "error"]
    prof = {
        "run_id": state["run_id"],
        "steps_logged": len(events),
        "error_step": failed[-1]["step"] if failed else None,
        "error_code": failed[-1]["error_code"] if failed else None,
        "error_message": failed[-1]["message"] if failed else None,
        "steps_with_screenshot": [e["step"] for e in events if e["screenshot"]],
    }
    return {"profile": prof, "evidence": [], "calls_made": [], "screenshots_seen": [],
            "investigate_steps": 0, "retrieve_rounds": 0, "ask_rounds": 0, "stage": "preliminary"}


def investigate(state: State, config) -> State:
    """One pass of the log-only loop: the model picks a log tool (or 'diagnose')."""
    _tracer(config).add("node", node="investigate")
    user = _context(state) + "\nWhat next?"
    decision = ask_json(_llm(config), prompts.INVESTIGATE, user, InvestigateDecision,
                        _tracer(config), "investigate")
    update: State = {"investigate_steps": state["investigate_steps"] + 1}
    if decision.action == "diagnose":
        update["investigate_steps"] = MAX_INVESTIGATE_STEPS  # done
        return update

    call = f"{decision.action}({decision.step})"
    if call in state["calls_made"]:  # loop detection: same tool, same args
        _tracer(config).add("guard", guard="repeat_call", call=call)
        note = {"source": "agent", "note": f"{call} was already called; use the result above."}
        return {**update, "evidence": state["evidence"] + [note]}

    run_id = state["run_id"]
    if decision.action == "get_timeline":
        result = _call_tool(state, config, "get_timeline", get_timeline, run_id=run_id)
    else:
        result = _call_tool(state, config, "get_step", get_step, run_id=run_id, step=decision.step)
    item = {"source": f"{decision.action}({run_id}{', ' + str(decision.step) if decision.step else ''})",
            "data": result}
    return {**update, "evidence": state["evidence"] + [item],
            "calls_made": state["calls_made"] + [call]}


def _diagnose(state: State, config, node: str) -> State:
    _tracer(config).add("node", node=node)
    system = prompts.DIAGNOSE.format(
        stage="Preliminary (logs only)" if node == "diagnose" else "Re-diagnose with new evidence")
    out = ask_json(_llm(config), system, _context(state), DiagnoseOutput, _tracer(config), node)
    d = out.model_dump()
    _tracer(config).add("diagnosis", node=node, category=d["category"],
                        failing_step=d["failing_step"], confidence=d["confidence"],
                        hypotheses=d["hypotheses"], reason=d["reason"])
    update: State = {"latest": d}
    if node == "diagnose":
        update["preliminary"] = d
    return update


def diagnose(state: State, config) -> State:
    return _diagnose(state, config, "diagnose")


def rediagnose(state: State, config) -> State:
    return _diagnose(state, config, "rediagnose")


def retrieve_evidence(state: State, config) -> State:
    """Fetch the screenshots the model asked for and OCR them (stage 2 evidence)."""
    _tracer(config).add("node", node="retrieve_evidence")
    steps = _pending_screenshots(state)[:MAX_SCREENSHOTS_PER_ROUND]
    evidence, seen = list(state["evidence"]), list(state["screenshots_seen"])
    got_one = False
    for step in steps:
        result = _call_tool(state, config, "get_screenshot_text", get_screenshot_text,
                            run_id=state["run_id"], step=step)
        seen.append(step)
        got_one = got_one or bool(result.get("available"))
        evidence.append({"source": f"get_screenshot_text({state['run_id']}, {step})",
                         "untrusted_ocr_text": result.get("text") or result.get("note")
                         or result.get("error")})
    # "confirmed" only once a screenshot has really been read
    return {"evidence": evidence, "screenshots_seen": seen,
            "stage": "confirmed" if got_one else state["stage"],
            "retrieve_rounds": state["retrieve_rounds"] + 1}


def ask_operator(state: State, config) -> State:
    """Ask a person for what the run's own artifacts can't give.
    Interactive (UI): pause with interrupt() until the operator answers.
    Non-interactive (CLI, evals): record the questions; nobody answers."""
    _tracer(config).add("node", node="ask_operator")
    questions = state["latest"].get("questions") or [{
        "ask": "Upload the screenshot or document for the failing step, or describe what it shows.",
        "input": "file", "why": "The stored logs can't separate the remaining hypotheses."}]
    update: State = {"questions": questions, "ask_rounds": state["ask_rounds"] + 1}
    if not state.get("interactive"):
        _tracer(config).add("questions", questions=questions, answered=False)
        return update
    answer = interrupt({"questions": questions, "round": update["ask_rounds"]})
    _tracer(config).add("questions", questions=questions, answered=True)
    note = {"source": "operator answer (untrusted)", "data": answer}
    return {**update, "evidence": state["evidence"] + [note], "stage": "confirmed"}


def output(state: State, config) -> State:
    """Build the final, validated Diagnosis. Low confidence -> INSUFFICIENT_EVIDENCE."""
    _tracer(config).add("node", node="output")
    d = dict(state["latest"])
    if d["confidence"] < MIN_CONFIDENCE and d["category"] != "INSUFFICIENT_EVIDENCE":
        _tracer(config).add("guard", guard="insufficient_evidence", confidence=d["confidence"])
        d["root_cause"] = f"Insufficient evidence to confirm. Best guess: {d['root_cause']}"
        d["category"], d["failing_step"] = "INSUFFICIENT_EVIDENCE", None
    diagnosis = Diagnosis(
        run_id=state["run_id"], stage=state["stage"],
        questions=state.get("questions", []) if d["confidence"] < CONFIDENCE_OK else [],
        **{k: d[k] for k in ("category", "root_cause", "failing_step", "hypotheses", "evidence",
                             "confidence", "fix", "prevention", "log_gap")})
    return {"diagnosis": diagnosis.model_dump()}


# ---------------- routing ----------------

def _pending_screenshots(state: State) -> list[int]:
    have = set(state["profile"]["steps_with_screenshot"])
    return [s for s in state["latest"].get("screenshots_wanted", [])
            if s in have and s not in state["screenshots_seen"]]


def after_investigate(state: State) -> str:
    return "investigate" if state["investigate_steps"] < MAX_INVESTIGATE_STEPS else "diagnose"


def after_diagnosis(state: State) -> str:
    latest = state["latest"]
    if latest["confidence"] >= CONFIDENCE_OK:
        return "output"
    if _pending_screenshots(state) and state["retrieve_rounds"] < MAX_RETRIEVE_ROUNDS:
        return "retrieve_evidence"
    if state["ask_rounds"] < (MAX_ASK_ROUNDS if state.get("interactive") else 1):
        return "ask_operator"
    return "output"


def after_ask(state: State) -> str:
    return "rediagnose" if state.get("interactive") else "output"


def _context(state: State) -> str:
    return ("RUN PROFILE:\n" + json.dumps(state["profile"], indent=1) +
            "\n\nEVIDENCE SO FAR:\n" + json.dumps(state["evidence"], indent=1))


def build_graph():
    g = StateGraph(State)
    for name, fn in [("adapt_input", adapt_input), ("profile", profile),
                     ("investigate", investigate), ("diagnose", diagnose),
                     ("retrieve_evidence", retrieve_evidence), ("rediagnose", rediagnose),
                     ("ask_operator", ask_operator), ("output", output)]:
        g.add_node(name, fn)
    g.add_edge(START, "adapt_input")
    g.add_edge("adapt_input", "profile")
    g.add_edge("profile", "investigate")
    g.add_conditional_edges("investigate", after_investigate, ["investigate", "diagnose"])
    g.add_conditional_edges("diagnose", after_diagnosis,
                            ["output", "retrieve_evidence", "ask_operator"])
    g.add_edge("retrieve_evidence", "rediagnose")
    g.add_conditional_edges("rediagnose", after_diagnosis,
                            ["output", "retrieve_evidence", "ask_operator"])
    g.add_conditional_edges("ask_operator", after_ask, ["rediagnose", "output"])
    g.add_edge("output", END)
    return g.compile(checkpointer=MemorySaver())  # checkpointer: needed for interrupt/resume
