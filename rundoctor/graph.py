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
from .config import (CONFIDENCE_OK, MAX_COST_PER_RUN_USD, MAX_ERROR_STREAK, MAX_INVESTIGATE_STEPS,
                     MAX_LLM_CALLS_PER_RUN, MAX_REPEAT_CALLS, MAX_RETRIEVE_ROUNDS,
                     MAX_SCREENSHOTS_PER_ROUND, MAX_TOOL_CALLS_PER_RUN, MIN_CONFIDENCE)
from .context import build_context, cut_text
from .llm import ask_json
from .schemas import DiagnoseOutput, Diagnosis, InvestigateDecision
from .tools import ToolError, has_screenshot, load_notes, load_run, run_tool, spec_check

MAX_ASK_ROUNDS = 2


class State(TypedDict, total=False):
    run_id: str
    interactive: bool          # True in the UI (operator can answer); False in CLI/evals
    events: list[dict]         # the run's log in the common event format
    notes: list[dict]          # uploaded free text / screenshots of an unknown step (untrusted)
    profile: dict
    evidence: list[dict]       # everything gathered so far, shown to the model
    calls_made: list[str]      # "tool(args)" strings, for loop detection
    repeat_calls: int          # times the model asked for a call it had already made
    error_streak: int          # tool errors in a row in the Investigate loop
    screenshots_seen: list[int]
    investigate_steps: int
    retrieve_rounds: int
    ask_rounds: int
    preliminary: dict          # first diagnosis (logs only)
    latest: dict               # most recent diagnosis
    stage: str                 # "preliminary" until a screenshot or operator answer is used
    questions: list[dict]
    diagnosis: dict            # final, validated Diagnosis
    budget_stop: str           # set when a per-run cap stopped the investigation (why)
    operator_skipped: bool     # the operator chose not to answer (UI)


def _tracer(config):
    return config["configurable"]["tracer"]


def _llm(config):
    return config["configurable"]["llm"]


def _budget_used_up(state: State, config, kind: str) -> str | None:
    """The per-run guardrail. Before a model call (kind="llm") or a tool call (kind="tool"):
    if a cap is used up, say which (and trace it once); otherwise None. A used-up tool cap
    stops evidence gathering but still allows a final diagnosis from what was gathered.
    Caps: MAX_LLM_CALLS_PER_RUN, MAX_TOOL_CALLS_PER_RUN, MAX_COST_PER_RUN_USD (estimated)."""
    t = _tracer(config).totals()
    why = None
    if t["est_cost_usd"] >= MAX_COST_PER_RUN_USD:
        why = f"estimated cost ${t['est_cost_usd']:.3f} reached the ${MAX_COST_PER_RUN_USD:.2f} cap"
    elif kind == "llm" and t["llm_calls"] >= MAX_LLM_CALLS_PER_RUN:
        why = f"{t['llm_calls']} model calls reached the cap of {MAX_LLM_CALLS_PER_RUN}"
    elif kind == "tool" and t["tool_calls"] >= MAX_TOOL_CALLS_PER_RUN:
        why = f"{t['tool_calls']} tool calls reached the cap of {MAX_TOOL_CALLS_PER_RUN}"
    if why and why != state.get("budget_stop"):  # trace each stop once
        _tracer(config).add("guard", guard="budget_stop", reason=why, **{
            k: t[k] for k in ("llm_calls", "tool_calls", "est_cost_usd")})
    return why


def _call_tool(state: State, config, name: str, **args) -> dict:
    """Run a tool through the harness (schema check, timeout, retries), time it and trace it.
    Errors come back as {"error": {code, message, hint, retryable}} for the model to act on."""
    tracer = _tracer(config)

    def on_retry(attempt, error, delay):
        tracer.add("retry", target=name, attempt=attempt, error=str(error)[:160],
                   wait_s=delay)

    t0 = time.perf_counter()
    result = run_tool(name, args, on_retry=on_retry)
    err = result.get("error") or {}
    tracer.add("tool_call", tool=name, args=args, latency_s=round(time.perf_counter() - t0, 2),
               result_summary=json.dumps(result)[:160], brief=_brief(name, result),
               error=err.get("message"), error_code=err.get("code"))
    return result


_KEY_WORDS = ("birth", "dob", "member", "name", "error", "found", "session", "dialog", "expir",
              "warning", "alert")


def _brief(name: str, r: dict) -> str:
    """A one-line, human-readable summary of a tool result (for the terminal and the UI)."""
    if "error" in r:
        return f"error {r['error']['code']}: {r['error']['message']}"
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
    try:
        run, steps = load_run(run_id)  # a bad or unknown run ID raises ToolError and stops here
    except ToolError as e:
        if e.code not in ("MALFORMED_LOG", "RUN_DATA_MISSING"):
            raise
        # The run exists but its log can't be read. Carry on with no events: the tools will
        # return the same error to the model, which should then answer INSUFFICIENT_EVIDENCE.
        _tracer(config).add("adapter", summary=f"step log unreadable: {e.message}",
                            log_problems=[e.message], error_code=e.code)
        return {"events": []}
    events = [{"source": "steps.json", "step": s["step"], "action": s["action"],
               "field": s.get("field"), "value": s.get("value"), "result": s.get("result"),
               "error_code": s.get("error_code"), "message": s.get("message"),
               "screenshot": s.get("screenshot") if has_screenshot(run_id, s) else None}
              for s in steps]
    notes = load_notes(run_id)  # from uploads only: free text and unplaced screenshots
    shots = sum(1 for e in events if e["screenshot"])
    missing = sum(1 for s in steps if s.get("screenshot")) - shots
    summary = f"steps.json: {len(events)} step events; {shots} screenshots"
    if missing:
        summary += f"; {missing} screenshot file(s) named in the log are missing"
    if run["log_problems"]:
        summary += f"; {len(run['log_problems'])} malformed log entr(y/ies) skipped"
    if not events:
        summary += " (the step log is empty)"
    if notes:
        summary += f"; {len(notes)} uploaded note(s) / extra screenshot(s)"
    _tracer(config).add("adapter", summary=summary, log_problems=run["log_problems"])
    return {"events": events, "notes": notes}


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
        # Spec-check notes (OCR step, typed dob, timeouts, lookup errors): deterministic and
        # needed on nearly every run, so they are given up front instead of via get_step.
        "spec_check": {e["step"]: notes for e in events if (notes := spec_check(e))},
    }
    # Uploaded notes start the evidence (untrusted, like OCR text). An uploaded screenshot that
    # was really read counts as screenshot evidence, so the answer can be "confirmed".
    notes = state.get("notes", [])
    read_a_screenshot = any("untrusted_ocr_text" in n for n in notes)
    return {"profile": prof, "evidence": list(notes), "calls_made": [], "screenshots_seen": [],
            "repeat_calls": 0, "error_streak": 0, "investigate_steps": 0, "retrieve_rounds": 0,
            "ask_rounds": 0, "stage": "confirmed" if read_a_screenshot else "preliminary"}


def investigate(state: State, config) -> State:
    """One pass of the log-only loop: the model picks a log tool (or 'diagnose').

    Loop detection: a call that was already made (same tool, same arguments, whether it worked
    or failed) is not run again. The first time, the model gets a note; after MAX_REPEAT_CALLS
    repeats, or MAX_ERROR_STREAK tool errors in a row, the loop ends and the agent diagnoses."""
    tracer = _tracer(config)
    tracer.add("node", node="investigate")
    if why := _budget_used_up(state, config, "llm"):
        return {"budget_stop": why, "investigate_steps": MAX_INVESTIGATE_STEPS}
    decision = ask_json(_llm(config), prompts.INVESTIGATE, _context(state, config) + "\nWhat next?",
                        InvestigateDecision, tracer, "investigate")
    update: State = {"investigate_steps": state["investigate_steps"] + 1}
    if decision.action == "diagnose":
        update["investigate_steps"] = MAX_INVESTIGATE_STEPS  # done
        return update

    call = f"{decision.action}({decision.step})"
    if call in state["calls_made"]:  # same tool, same args
        repeats = state["repeat_calls"] + 1
        if repeats >= MAX_REPEAT_CALLS:
            tracer.add("guard", guard="loop_break", call=call, repeats=repeats)
            return {**update, "repeat_calls": repeats, "investigate_steps": MAX_INVESTIGATE_STEPS}
        tracer.add("guard", guard="repeat_call", call=call)
        note = {"source": "agent", "note": f"{call} was already called; its result is above. "
                "Don't ask for it again: choose another step or diagnose."}
        return {**update, "repeat_calls": repeats, "evidence": state["evidence"] + [note]}

    run_id = state["run_id"]
    if why := _budget_used_up(state, config, "tool"):
        return {**update, "budget_stop": why, "investigate_steps": MAX_INVESTIGATE_STEPS}
    if decision.action == "get_timeline":
        result = _call_tool(state, config, "get_timeline", run_id=run_id)
    else:
        result = _call_tool(state, config, "get_step", run_id=run_id, step=decision.step)
    item = {"source": f"{decision.action}({run_id}{', ' + str(decision.step) if decision.step else ''})",
            "data": result, "brief": _brief(decision.action, result)}
    streak = state["error_streak"] + 1 if "error" in result else 0
    update.update({"evidence": state["evidence"] + [item], "error_streak": streak,
                   "calls_made": state["calls_made"] + [call]})
    if streak >= MAX_ERROR_STREAK:
        tracer.add("guard", guard="error_streak", errors_in_a_row=streak)
        update["investigate_steps"] = MAX_INVESTIGATE_STEPS
    return update


def _stopped_diagnosis(why: str) -> dict:
    """What to answer when the budget ran out before any diagnosis was made."""
    return {"reason": f"Stopped by the per-run guardrail: {why}.",
            "category": "INSUFFICIENT_EVIDENCE", "failing_step": None,
            "root_cause": "The investigation was stopped by its per-run budget before a "
                          "diagnosis could be made.",
            "hypotheses": [], "evidence": [], "confidence": 0.0,
            "fix": "Re-run the diagnosis; if it stops again, check the trace for what used up "
                   "the budget.",
            "prevention": "-", "log_gap": "-", "screenshots_wanted": [], "questions": []}


def _diagnose(state: State, config, node: str) -> State:
    _tracer(config).add("node", node=node)
    if why := _budget_used_up(state, config, "llm"):
        # Clean stop: keep the last diagnosis if there is one; never guess without one.
        update: State = {"budget_stop": why}
        if not state.get("latest"):
            update["latest"] = _stopped_diagnosis(why)
            if node == "diagnose":
                update["preliminary"] = update["latest"]
        return update
    system = prompts.DIAGNOSE.format(
        stage="Preliminary (logs only)" if node == "diagnose" else "Re-diagnose with new evidence")
    out = ask_json(_llm(config), system, _context(state, config), DiagnoseOutput, _tracer(config),
                   node)
    d = out.model_dump()
    _tracer(config).add("diagnosis", node=node, category=d["category"],
                        failing_step=d["failing_step"], confidence=d["confidence"],
                        hypotheses=d["hypotheses"], reason=d["reason"], stage=state["stage"])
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
    got_one, why = False, None
    for step in steps:
        if why := _budget_used_up(state, config, "tool"):
            break
        result = _call_tool(state, config, "get_screenshot_text", run_id=state["run_id"], step=step)
        seen.append(step)
        source = f"get_screenshot_text({state['run_id']}, {step})"
        if "error" in result:  # the tool failed: tell the model what happened and what to do
            evidence.append({"source": source, "error": result["error"]})
            continue
        got_one = got_one or bool(result.get("available") and result.get("text"))
        item = {"source": source, "available": result["available"]}
        if result.get("text"):
            item["untrusted_ocr_text"] = cut_text(result["text"])
        if result.get("note"):
            item["note"] = result["note"]
        evidence.append(item)
    # "confirmed" only once a screenshot has really been read
    update: State = {"evidence": evidence, "screenshots_seen": seen,
                     "stage": "confirmed" if got_one else state["stage"],
                     "retrieve_rounds": state["retrieve_rounds"] + 1}
    if why:
        update["budget_stop"] = why
    return update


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
    reply = interrupt({"questions": questions, "round": update["ask_rounds"],
                       "max_rounds": MAX_ASK_ROUNDS})
    answers = [a for a in (reply or {}).get("answers", []) if str(a.get("answer", "")).strip()]
    _tracer(config).add("questions", questions=questions, answered=bool(answers),
                        answers=[{"ask": a.get("ask"), "answer": str(a["answer"])[:300]}
                                 for a in answers])
    if not answers:  # the operator skipped: finish with the best answer so far
        return {**update, "operator_skipped": True}
    note = {"source": f"operator answers, round {update['ask_rounds']} (untrusted data)",
            "answers": [{"question": a.get("ask"), "answer": cut_text(str(a["answer"]))}
                        for a in answers]}
    return {**update, "evidence": state["evidence"] + [note], "stage": "confirmed"}


def output(state: State, config) -> State:
    """Build the final, validated Diagnosis. Low confidence -> INSUFFICIENT_EVIDENCE."""
    _tracer(config).add("node", node="output")
    d = dict(state["latest"])
    if state.get("budget_stop"):  # say so in the answer, not only in the trace
        d["evidence"] = list(d["evidence"]) + [
            f"Note: the investigation stopped early ({state['budget_stop']})."]
    if d["confidence"] < MIN_CONFIDENCE and d["category"] != "INSUFFICIENT_EVIDENCE":
        _tracer(config).add("guard", guard="insufficient_evidence", confidence=d["confidence"])
        d["root_cause"] = f"Insufficient evidence to confirm. Best guess: {d['root_cause']}"
        d["category"] = "INSUFFICIENT_EVIDENCE"
    if d["category"] == "INSUFFICIENT_EVIDENCE":
        d["failing_step"] = None  # "can't tell" names no step; the best guess stays in root_cause
        # Say what is missing in the root cause itself: it may be read on its own in a ticket.
        # Done here, not by a prompt rule, because wording rules changed WHEN the model abstains
        # (DECISIONS.md, 2026-12-17).
        if missing := d.get("missing_evidence", "").strip().rstrip("."):
            d["root_cause"] = f"{d['root_cause'].rstrip('. ')}. Missing evidence: {missing}."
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
    if latest["confidence"] >= CONFIDENCE_OK or state.get("budget_stop"):
        return "output"
    if _pending_screenshots(state) and state["retrieve_rounds"] < MAX_RETRIEVE_ROUNDS:
        return "retrieve_evidence"
    if state["ask_rounds"] < (MAX_ASK_ROUNDS if state.get("interactive") else 1):
        return "ask_operator"
    return "output"


def after_ask(state: State) -> str:
    if not state.get("interactive") or state.get("operator_skipped"):
        return "output"
    return "rediagnose"


def _context(state: State, config) -> str:
    """The run's facts for one model call (see context.py); its size goes in the trace."""
    text, stats = build_context(state)
    _tracer(config).add("context", **stats)
    return text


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
