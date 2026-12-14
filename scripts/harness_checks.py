"""Harness checks (Week 2 Tuesday): break the tools and the LLM on purpose, check the result.

    python scripts/harness_checks.py                    # all checks, no LLM needed, ~5 s
    python scripts/harness_checks.py --fixtures DIR     # also write broken runs for CLI tests

Each check builds a broken copy of RUN-0001 in a temp folder (data/runs/ is never touched),
calls the tool through run_tool() exactly as the agent does, and checks that the model gets a
clear {"error": {code, message, hint, retryable}} or a clear note, and that nothing raises.

With --fixtures DIR, broken runs are written to DIR so the full agent can be run on them:
    RUNDOCTOR_RUNS_DIR=DIR python -m rundoctor RUN-9001
  RUN-9001  OCR misread run, the step 2 screenshot (the document) deleted
  RUN-9002  OCR misread run, one step-log entry malformed (no "step")
  RUN-9003  the step log is empty ([])
  RUN-9004  steps.json is not valid JSON
  RUN-9010  a long run: RUN-0001 with 40 extra uneventful steps (context checks, Wednesday)
"""

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import httpx
import openai
import pytesseract
from langchain_core.messages import AIMessage
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rundoctor import config, context, graph, retry, tools, trace  # noqa: E402
from rundoctor.llm import ask_json  # noqa: E402
from rundoctor.schemas import InvestigateDecision  # noqa: E402

REAL_BACKOFF = retry.backoff_delay  # kept before the checks swap in fast waits
SOURCE = config.ROOT / "data" / "runs" / "RUN-0001"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    results.append((name, bool(ok), detail))


def err(r: dict) -> dict:
    return r.get("error") or {}


def make_run(root: Path, run_id: str, change=None) -> Path:
    """Copy RUN-0001 to root/run_id, then apply `change(path)` to break it."""
    path = root / run_id
    shutil.copytree(SOURCE, path)
    if change:
        change(path)
    return path


def write_steps(path: Path, text: str) -> None:
    (path / "steps.json").write_text(text)


def drop_step_field(path: Path) -> None:
    steps = json.loads((path / "steps.json").read_text())
    del steps[3]["step"]
    write_steps(path, json.dumps(steps, indent=2))


def make_long(path: Path) -> None:
    """Insert 40 uneventful 'ok' steps after step 3 and renumber the rest (same failure)."""
    steps = json.loads((path / "steps.json").read_text())
    filler = [{"step": 0, "action": a, "field": "portal_page", "value": f"section {i // 2 + 1}",
               "result": "ok", "error_code": None, "message": None, "duration_ms": 300,
               "screenshot": None}
              for i, a in enumerate(["wait_for_element", "scroll"] * 20)]
    steps = steps[:3] + filler + steps[3:]
    for n, st in enumerate(steps, 1):
        st["step"] = n
    write_steps(path, json.dumps(steps, indent=2))
    run = json.loads((path / "run.json").read_text())
    run["final_error"]["step"], run["steps_logged"] = len(steps), len(steps)
    (path / "run.json").write_text(json.dumps(run, indent=2))


BROKEN = {  # run_id: (what is broken, how)
    "RUN-9001": ("document screenshot deleted", lambda p: (p / "screenshots/step_02.png").unlink()),
    "RUN-9002": ("one malformed log entry", drop_step_field),
    "RUN-9003": ("empty step log", lambda p: write_steps(p, "[]")),
    "RUN-9004": ("steps.json not valid JSON", lambda p: write_steps(p, '[{"step": 1, "act')),
    "RUN-9010": ("long run, 47 steps", make_long),
}


# ---------------- checks ----------------

def check_schemas() -> None:
    r = tools.run_tool("get_step", {"run_id": "RUN-0001", "step": "two"})
    check("schema: step='two'", err(r).get("code") == "BAD_ARGUMENTS", err(r).get("message", r))
    r = tools.run_tool("get_step", {"run_id": "RUN-0001", "step": None})
    check("schema: step missing (None)", err(r).get("code") == "BAD_ARGUMENTS", err(r).get("message", r))
    r = tools.run_tool("get_timeline", {"run_id": "../../etc/passwd"})
    check("schema: path in run_id", err(r).get("code") == "BAD_ARGUMENTS", err(r).get("message", r))
    r = tools.run_tool("get_timeline", {"run_id": "RUN-0001", "verbose": True})
    check("schema: unexpected argument", err(r).get("code") == "BAD_ARGUMENTS", err(r).get("message", r))
    r = tools.run_tool("get_step", {"run_id": "RUN-0001", "step": "2"})
    check("schema: step='2' accepted as 2", r.get("step") == 2, f"step={r.get('step')}")
    r = tools.run_tool("get_step", {"run_id": "RUN-0001", "step": 42})
    check("step not in log -> hint lists steps", err(r).get("code") == "STEP_NOT_FOUND"
          and "1, 2, 3" in err(r).get("hint", ""), err(r).get("hint", r))
    r = tools.run_tool("delete_run", {"run_id": "RUN-0001"})
    check("unknown tool", err(r).get("code") == "UNKNOWN_TOOL", err(r).get("message", r))


def check_killed_tools() -> None:
    real_cmd = pytesseract.pytesseract.tesseract_cmd
    pytesseract.pytesseract.tesseract_cmd = "/nonexistent/tesseract"
    try:
        r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-0001", "step": 2})
    finally:
        pytesseract.pytesseract.tesseract_cmd = real_cmd
    check("killed: Tesseract missing", err(r).get("code") == "OCR_UNAVAILABLE"
          and not err(r).get("retryable"), err(r).get("message", r))

    real_ocr, calls = pytesseract.image_to_string, []

    def flaky_ocr(image, timeout=0, **kw):
        calls.append(timeout)
        if len(calls) == 1:
            raise RuntimeError("Tesseract process timeout")
        return real_ocr(image)

    retries = []
    pytesseract.image_to_string = flaky_ocr
    try:
        r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-0001", "step": 2},
                           on_retry=lambda *a: retries.append(a))
    finally:
        pytesseract.image_to_string = real_ocr
    check("OCR times out once -> retried, ok", r.get("available") and len(retries) == 1
          and calls[0] == config.OCR_TIMEOUT_S,
          f"retries={len(retries)}, OCR timeout passed={calls[0]}s, text={r.get('text', '')[:30]!r}")

    def always_timeout(image, timeout=0, **kw):
        raise RuntimeError("Tesseract process timeout")

    retries.clear()
    pytesseract.image_to_string = always_timeout
    try:
        r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-0001", "step": 2},
                           on_retry=lambda *a: retries.append(a))
    finally:
        pytesseract.image_to_string = real_ocr
    check("OCR always times out -> OCR_TIMEOUT", err(r).get("code") == "OCR_TIMEOUT"
          and len(retries) == config.TOOL_ATTEMPTS - 1, f"retries={len(retries)}, {err(r).get('message')}")

    real = tools.TOOLS["get_timeline"]
    tools.TOOLS["get_timeline"] = (lambda run_id: time.sleep(3), real[1], real[2])
    t0 = time.perf_counter()
    try:
        r = tools.run_tool("get_timeline", {"run_id": "RUN-0001"}, timeout_s=0.3)
    finally:
        tools.TOOLS["get_timeline"] = real
    check("killed: tool hangs -> TOOL_TIMEOUT", err(r).get("code") == "TOOL_TIMEOUT",
          f"returned after {time.perf_counter() - t0:.1f}s (tool would have taken 3s x 2)")

    def crash(run_id):
        raise KeyError("status")

    tools.TOOLS["get_timeline"] = (crash, real[1], real[2])
    try:
        r = tools.run_tool("get_timeline", {"run_id": "RUN-0001"})
    finally:
        tools.TOOLS["get_timeline"] = real
    check("killed: tool crashes -> TOOL_CRASHED", err(r).get("code") == "TOOL_CRASHED",
          err(r).get("message", r))


def check_bad_data(root: Path) -> None:
    config.RUNS_DIR = root
    r = tools.run_tool("get_timeline", {"run_id": "RUN-9004"})
    check("malformed: steps.json not JSON", err(r).get("code") == "MALFORMED_LOG", err(r).get("message", r))

    make_run(root, "RUN-9005", lambda p: write_steps(p, '{"step": 1}'))
    r = tools.run_tool("get_timeline", {"run_id": "RUN-9005"})
    check("malformed: steps.json not a list", err(r).get("code") == "MALFORMED_LOG", err(r).get("message", r))

    r = tools.run_tool("get_timeline", {"run_id": "RUN-9002"})
    check("malformed: one bad entry skipped", len(r.get("steps", [])) == 6
          and len(r.get("log_problems", [])) == 1, f"{len(r.get('steps', []))} steps; {r.get('log_problems')}")

    make_run(root, "RUN-9006", lambda p: (p / "run.json").unlink())
    r = tools.run_tool("get_timeline", {"run_id": "RUN-9006"})
    check("malformed: run.json missing", err(r).get("code") == "RUN_DATA_MISSING", err(r).get("message", r))

    make_run(root, "RUN-9007", lambda p: (p / "screenshots/step_02.png").write_text("not a png"))
    r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-9007", "step": 2})
    check("malformed: screenshot not an image", err(r).get("code") == "SCREENSHOT_UNREADABLE",
          err(r).get("message", r))

    r = tools.run_tool("get_timeline", {"run_id": "RUN-9003"})
    check("empty: no steps logged", r.get("steps") == [] and "empty" in r.get("note", ""), r.get("note", r))
    r = tools.run_tool("get_step", {"run_id": "RUN-9003", "step": 2})
    check("empty: get_step on empty log", err(r).get("code") == "STEP_NOT_FOUND", err(r).get("message", r))

    make_run(root, "RUN-9008", lambda p: Image.new("RGB", (800, 600), "white")
             .save(p / "screenshots/step_02.png"))
    r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-9008", "step": 2})
    check("empty: blank screenshot -> no text", r.get("available") and r.get("text") == ""
          and "no text" in r.get("note", ""), r.get("note", r))

    r = tools.run_tool("get_screenshot_text", {"run_id": "RUN-9001", "step": 2})
    check("missing screenshot file", r.get("available") is False and "missing" in r.get("note", ""),
          r.get("note", r))
    r = tools.run_tool("get_timeline", {"run_id": "RUN-9001"})
    check("missing screenshot shown in timeline", r["steps"][1]["has_screenshot"] is False,
          f"step 2 has_screenshot={r['steps'][1]['has_screenshot']}")


def Tracer():  # the real tracer, so totals() (used by the budget guard) works
    return trace.Tracer("RUN-TEST", "scripted")


class FlakyLLM:
    """Raises the given errors in order, then answers with a valid InvestigateDecision."""

    def __init__(self, errors):
        self.errors, self.calls = list(errors), 0

    def invoke(self, messages):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return AIMessage('{"reason": "ok", "action": "get_timeline", "step": null}',
                         usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})


def check_llm_retries() -> None:
    req = httpx.Request("POST", "http://127.0.0.1:8787/v1/chat/completions")
    conn = lambda: openai.APIConnectionError(request=req)  # noqa: E731
    tout = lambda: openai.APITimeoutError(request=req)  # noqa: E731
    status = lambda code: openai.APIStatusError(f"HTTP {code}", response=httpx.Response(code, request=req),  # noqa: E731
                                                body=None)

    llm, tr = FlakyLLM([conn(), status(503)]), Tracer()
    out = ask_json(llm, "s", "u", InvestigateDecision, tr, "investigate")
    retries = [e for e in tr.events if e["type"] == "retry"]
    check("LLM: connection error + 503 -> retried, ok", out.action == "get_timeline" and len(retries) == 2,
          f"{llm.calls} calls, waits {[e['wait_s'] for e in retries]}")

    llm, tr = FlakyLLM([tout(), tout(), tout()]), Tracer()
    try:
        ask_json(llm, "s", "u", InvestigateDecision, tr, "investigate")
        ok, detail = False, "no error raised"
    except openai.APITimeoutError:
        ok, detail = llm.calls == config.LLM_ATTEMPTS, f"gave up after {llm.calls} calls"
    check("LLM: always times out -> gives up", ok, detail)

    llm, tr = FlakyLLM([status(400)]), Tracer()
    try:
        ask_json(llm, "s", "u", InvestigateDecision, tr, "investigate")
        ok, detail = False, "no error raised"
    except openai.APIStatusError:
        ok, detail = llm.calls == 1, f"{llm.calls} call (400 is not retried)"
    check("LLM: 400 -> not retried", ok, detail)

    delays = [REAL_BACKOFF(n, 1.0) for n in (1, 2, 3)]
    check("backoff grows 1s, 2s, 4s (+jitter)", 1 <= delays[0] <= 1.25 and 2 <= delays[1] <= 2.5
          and 4 <= delays[2] <= 5, f"{delays}")


class ScriptedLLM:
    """Answers each call with the next InvestigateDecision from a script."""

    def __init__(self, decisions):
        self.decisions = list(decisions)

    def invoke(self, messages):
        action, step = self.decisions.pop(0)
        return AIMessage(json.dumps({"reason": "scripted", "action": action, "step": step}),
                         usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})


def run_investigate(run_id: str, decisions) -> tuple[dict, Tracer]:
    """Run adapt_input -> profile -> the Investigate loop with a scripted model."""
    tr = Tracer()
    cfg = {"configurable": {"tracer": tr, "llm": ScriptedLLM(decisions)}}
    state = {"run_id": run_id, "interactive": False}
    for node in (graph.adapt_input, graph.profile):
        state.update(node(state, cfg))
    while graph.after_investigate(state) == "investigate":
        state.update(graph.investigate(state, cfg))
    return state, tr


def guards(tr: Tracer) -> list[str]:
    return [e["guard"] for e in tr.events if e["type"] == "guard"]


def check_context_and_loops() -> None:
    # Short run: the whole timeline goes in the profile, one row per step.
    state, _ = run_investigate("RUN-0001", [("diagnose", None)])
    text, stats = context.build_context(state)
    check("context: short run -> full timeline in profile", stats["timeline_rows"] == 7,
          f"{stats['timeline_rows']} rows, {stats['context_chars']} chars")

    # Long run: middle steps collapse into summary rows; error, OCR step and the end are kept.
    state, _ = run_investigate("RUN-9010", [("diagnose", None)])
    text, stats = context.build_context(state)
    rows = context.compact_timeline(state["events"])
    kept = [r["step"] for r in rows if "step" in r]
    check("context: long run -> timeline shortened",
          stats["steps_logged"] == 47 and len(rows) < 15 and 2 in kept and 47 in kept,
          f"47 steps -> {len(rows)} rows; kept steps {kept}; {stats['context_chars']} chars")
    plain = len(json.dumps([context._line(e) for e in state["events"]], indent=1))
    check("context: long run -> timeline at most 1/3 of full size",
          len(json.dumps(rows, indent=1)) * 3 <= plain,
          f"{len(json.dumps(rows, indent=1))} vs {plain} chars")

    # Evidence budget: old log results are replaced by their one-line summary; newest kept.
    big = [{"source": f"get_step(RUN-0001, {i})", "data": {"blob": "x" * 3000},
            "brief": f"step {i} summary"} for i in range(1, 7)]
    shown, n = context.fit_evidence(big)
    check("context: evidence over budget -> oldest shortened",
          n > 0 and len(json.dumps(shown)) <= context.EVIDENCE_CHAR_BUDGET and "data" in shown[-1]
          and "data" in shown[-2], f"{n} of 6 shortened, {len(json.dumps(shown))} chars")
    long_ocr = context.cut_text("A" * 5000)
    check("context: long OCR text cut", len(long_ocr) < 1600 and "cut" in long_ocr,
          f"{len(long_ocr)} chars")

    # Loop detection: the same call twice -> a note; a third time -> the loop stops.
    state, tr = run_investigate("RUN-0001", [("get_step", 2)] * 3 + [("diagnose", None)])
    calls = sum(e["type"] == "tool_call" for e in tr.events)
    check("loop: same call repeated -> warned, then stopped",
          guards(tr) == ["repeat_call", "loop_break"] and calls == 1,
          f"guards {guards(tr)}, tool ran {calls}x")

    # Two failed calls in a row -> the loop stops (no more guessing at step numbers).
    state, tr = run_investigate("RUN-0001", [("get_step", 50), ("get_step", 60), ("get_step", 70),
                                             ("diagnose", None)])
    calls = sum(e["type"] == "tool_call" for e in tr.events)
    check("loop: 2 tool errors in a row -> stopped", guards(tr) == ["error_streak"] and calls == 2,
          f"guards {guards(tr)}, tool ran {calls}x")

    # A failed call is not retried with the same arguments either.
    state, tr = run_investigate("RUN-0001", [("get_step", 50), ("get_step", 50), ("diagnose", None)])
    check("loop: failed call repeated -> not run again", guards(tr) == ["repeat_call"]
          and sum(e["type"] == "tool_call" for e in tr.events) == 1, f"guards {guards(tr)}")


class EveryNodeLLM:
    """A scripted model for the whole graph: every reply is valid both as an Investigate
    decision (read the next step) and as a diagnosis (OCR_MISREAD @2, 0.60, wants screenshot 2)."""

    def __init__(self):
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        return AIMessage(json.dumps({
            "reason": "scripted", "action": "get_step", "step": self.calls,
            "category": "OCR_MISREAD", "failing_step": 2, "root_cause": "scripted",
            "hypotheses": [{"cause": "ocr", "confidence": 0.6}], "evidence": ["scripted"],
            "confidence": 0.6, "fix": "-", "prevention": "-", "log_gap": "-",
            "screenshots_wanted": [2], "questions": []}),
            usage_metadata={"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200})


def run_graph(caps: dict) -> tuple[dict, "trace.Tracer"]:
    """Run the whole graph on RUN-0001 with the scripted model and the given caps."""
    saved = {k: getattr(graph, k) for k in caps}
    for k, v in caps.items():
        setattr(graph, k, v)
    tr = Tracer()
    try:
        state = graph.build_graph().invoke(
            {"run_id": "RUN-0001", "interactive": False},
            {"configurable": {"thread_id": "t", "tracer": tr, "llm": EveryNodeLLM()},
             "recursion_limit": config.MAX_GRAPH_STEPS})
    finally:
        for k, v in saved.items():
            setattr(graph, k, v)
    return state["diagnosis"], tr


def check_guardrails() -> None:
    d, tr = run_graph({})
    t = tr.totals()
    check("budget: normal run -> no stop", "budget_stop" not in guards(tr)
          and d["category"] == "OCR_MISREAD", f"{t['llm_calls']} model calls, "
          f"{t['tool_calls']} tool calls, ${t['est_cost_usd']:.4f}, {d['category']}")

    d, tr = run_graph({"MAX_LLM_CALLS_PER_RUN": 3})
    t = tr.totals()
    check("budget: model-call cap -> clean stop, INSUFFICIENT_EVIDENCE",
          t["llm_calls"] == 3 and guards(tr).count("budget_stop") == 1
          and d["category"] == "INSUFFICIENT_EVIDENCE" and d["failing_step"] is None
          and "stopped early" in d["evidence"][-1],
          f"{t['llm_calls']} calls, {d['category']}, conf {d['confidence']}")

    d, tr = run_graph({"MAX_TOOL_CALLS_PER_RUN": 1})
    t = tr.totals()
    check("budget: tool-call cap -> stops gathering, still diagnoses",
          t["tool_calls"] == 1 and d["category"] == "OCR_MISREAD" and d["stage"] == "preliminary"
          and "budget_stop" in guards(tr), f"{t['tool_calls']} tool call, {d['category']} "
          f"@{d['failing_step']} {d['confidence']} {d['stage']}")

    d, tr = run_graph({"MAX_COST_PER_RUN_USD": 0.001})
    t = tr.totals()
    check("budget: cost cap -> clean stop", t["est_cost_usd"] >= 0.001 and t["llm_calls"] == 1
          and d["category"] == "INSUFFICIENT_EVIDENCE",
          f"${t['est_cost_usd']:.4f} after {t['llm_calls']} call(s), {d['category']}")

    # Read-only: every tool is read-only; a writing tool would need a person's confirmation.
    check("read-only: all registered tools are read-only",
          set(tools.TOOLS) <= tools.READ_ONLY_TOOLS, sorted(tools.TOOLS))
    ran = []
    tools.TOOLS["restart_bot"] = (lambda run_id: ran.append(run_id) or {"ok": True},
                                  tools.RunArgs, "test-only writing tool")
    try:
        r1 = tools.run_tool("restart_bot", {"run_id": "RUN-0001"})
        r2 = tools.run_tool("restart_bot", {"run_id": "RUN-0001"}, confirm=lambda n, a: False)
        r3 = tools.run_tool("restart_bot", {"run_id": "RUN-0001"}, confirm=lambda n, a: True)
    finally:
        del tools.TOOLS["restart_bot"]
    check("read-only: writing tool refused without confirmation",
          err(r1).get("code") == "CONFIRMATION_REQUIRED"
          and err(r2).get("code") == "CONFIRMATION_REQUIRED" and r3 == {"ok": True}
          and ran == ["RUN-0001"], f"no confirm: {err(r1).get('code')}; declined: "
          f"{err(r2).get('code')}; confirmed: {r3}; ran {len(ran)}x")


def check_missing_evidence() -> None:
    """An abstention's root cause says what is missing; an answer's root cause is left alone."""
    reply = {"category": "INSUFFICIENT_EVIDENCE", "failing_step": 6, "root_cause": "Can't tell.",
             "hypotheses": [], "evidence": [], "confidence": 0.4, "fix": "-", "prevention": "-",
             "log_gap": "-", "missing_evidence": "the step 6 screenshot."}

    def final(**change) -> str:
        state = {"run_id": "RUN-0001", "stage": "preliminary", "latest": {**reply, **change}}
        return graph.output(state, {"configurable": {"tracer": Tracer()}})["diagnosis"]["root_cause"]

    got = final()
    check("abstention: root cause names the missing evidence",
          got == "Can't tell. Missing evidence: the step 6 screenshot.", got)
    got = final(category="POPUP_BLOCKED", root_cause="A dialog?")
    check("abstention: low-confidence guess gets it too",
          got.startswith("Insufficient evidence to confirm. Best guess: A dialog?")
          and got.endswith("Missing evidence: the step 6 screenshot."), got)
    got = final(category="OCR_MISREAD", root_cause="7 read as 1.", confidence=0.9)
    check("abstention: a settled answer's root cause is unchanged", got == "7 read as 1.", got)


def check_operator_rounds() -> None:
    """The UI flow with a scripted model: pause for the operator, answer, pause again (round 2),
    skip -> finish. Uses a fresh graph and the real interrupt/resume."""
    from langgraph.types import Command
    g = graph.build_graph()
    tr = Tracer()
    cfg = {"configurable": {"thread_id": "ui", "tracer": tr, "llm": EveryNodeLLM()},
           "recursion_limit": config.MAX_GRAPH_STEPS}
    g.invoke({"run_id": "RUN-0001", "interactive": True}, cfg)
    pending = [i.value for t in g.get_state(cfg).tasks for i in t.interrupts]
    check("operator: low confidence -> paused with questions (round 1)",
          len(pending) == 1 and pending[0]["round"] == 1, pending[0] if pending else "no pause")
    g.invoke(Command(resume={"answers": [{"ask": "q", "answer": "The DOB on the document is 03/13/1970"}]}), cfg)
    pending = [i.value for t in g.get_state(cfg).tasks for i in t.interrupts]
    state = g.get_state(cfg).values
    got_answer = any("operator answers" in str(e.get("source")) for e in state["evidence"])
    check("operator: answer -> re-diagnosed, still low -> round 2",
          got_answer and len(pending) == 1 and pending[0]["round"] == 2,
          f"answer in evidence: {got_answer}; pending: {pending[0]['round'] if pending else None}")
    final = g.invoke(Command(resume={"answers": []}), cfg)
    pending = [i.value for t in g.get_state(cfg).tasks for i in t.interrupts]
    d = final.get("diagnosis") or {}
    check("operator: skip in round 2 -> finished, no third round",
          not pending and d.get("category") == "OCR_MISREAD" and final["ask_rounds"] == 2,
          f"{d.get('category')} {d.get('confidence')} after {final.get('ask_rounds')} rounds")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", help="also write the test runs RUN-9001..9004, RUN-9010 here")
    args = parser.parse_args()

    real_runs = config.RUNS_DIR
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for run_id, (_, change) in BROKEN.items():
            make_run(root, run_id, change)
        make_run(root, "RUN-0001")  # an unbroken copy, for the context and loop checks
        if args.fixtures:
            out = Path(args.fixtures)
            out.mkdir(parents=True, exist_ok=True)
            for run_id in BROKEN:
                shutil.rmtree(out / run_id, ignore_errors=True)
                shutil.copytree(root / run_id, out / run_id)

        check_schemas()
        retry.backoff_delay = lambda attempt, base=0.01: REAL_BACKOFF(attempt, 0.01)  # fast waits
        try:
            check_killed_tools()
            check_bad_data(root)
            check_llm_retries()
            check_context_and_loops()
            check_guardrails()
            check_missing_evidence()
            check_operator_rounds()
        finally:
            retry.backoff_delay, config.RUNS_DIR = REAL_BACKOFF, real_runs

    width = max(len(n) for n, _, _ in results)
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}  {str(detail)[:110]}")
    failed = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failed}/{len(results)} passed")
    if args.fixtures:
        print(f"Broken runs written to {args.fixtures}: " +
              ", ".join(f"{k} ({v[0]})" for k, v in BROKEN.items()))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
