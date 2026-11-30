"""The same pause and crash tests as check_resume.py, on the OpenAI Agents SDK. No model involved.

  python evals/check_resume_sdk.py

Written to test the claim "LangGraph can pause and resume, the Agents SDK cannot". The claim was
false: both checks below pass. Each step runs in its own process.

  A  pause before finish, save the run state to a file, new process, approve  -> accepted
  C  process killed in the middle of a run, new process, same SQLite session  -> continues

Not covered here: a reviewer saying no (check B on the LangGraph side).
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
sys.path.insert(0, ROOT)

from agents import (Agent, FunctionTool, ModelSettings, Runner, SQLiteSession, ToolsToFinalOutputResult,  # noqa: E402
                    set_tracing_disabled)
from agents.items import ModelResponse  # noqa: E402
from agents.models.interface import Model  # noqa: E402
from agents.run_state import RunState  # noqa: E402
from agents.usage import Usage  # noqa: E402
from openai.types.responses import ResponseFunctionToolCall  # noqa: E402

from evals.run_evals import corpus_for  # noqa: E402
from storycheck import prompts  # noqa: E402
from storycheck.desk import TOOLS, Desk  # noqa: E402

set_tracing_disabled(True)
CASE = next(c for c in json.loads((Path(ROOT) / "evals" / "cases.json").read_text(encoding="utf-8"))["cases"]
            if c["id"] == "s04_vague_and_precise_fit")
CALLS = 0
DIE_AT = 0


def typ(i):
    return i.get("type") if isinstance(i, dict) else getattr(i, "type", None)


def get(i, k):
    return i.get(k) if isinstance(i, dict) else getattr(i, k, None)


class Scripted(Model):
    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,
                           tracing, *, previous_response_id=None, conversation_id=None, prompt=None):
        global CALLS
        CALLS += 1
        if DIE_AT and CALLS == DIE_AT:
            os._exit(1)
        items = input if isinstance(input, list) else []
        n = sum(1 for i in items if typ(i) == "function_call")
        results = []
        for i in items:
            if typ(i) == "function_call_output":
                try:
                    results.append(json.loads(get(i, "output")))
                except Exception:
                    pass
        ids = list(dict.fromkeys(a["id"] for r in results for a in r.get("articles", [])))
        texts = [(r["id"], r["text"]) for r in results if "text" in r]
        if n == 0:
            name, args = "search_coverage", {"query": CASE["topic"]}
        elif n == 1:   # the confirming second search the desk now requires
            name, args = "search_coverage", {"query": "Ashbury stadium march"}
        elif n in (2, 3):
            name, args = "read_article", {"article_id": ids[n - 2]}
        else:
            name, args = "finish", {"status": "ok", "summary": "People marched against the stadium plan.",
                                    "claims": [{"claim": "Residents marched against the demolition of the stadium.",
                                                "evidence": [{"article_id": i, "quote": t[:90]} for i, t in texts]}],
                                    "conflicts": []}
        call = ResponseFunctionToolCall(arguments=json.dumps(args), call_id=f"call_{n}", name=name,
                                        type="function_call", id=f"fc_{n}", status="completed")
        return ModelResponse(output=[call], usage=Usage(), response_id=None)

    def stream_response(self, *a, **k):
        raise NotImplementedError


def build(desk, approve_finish):
    def make(spec):
        name = spec["function"]["name"]

        async def invoke(ctx, args_json):
            return json.dumps(desk.call(name, json.loads(args_json or "{}")), ensure_ascii=False)

        return FunctionTool(name=name, description=spec["function"]["description"],
                            params_json_schema=spec["function"]["parameters"], on_invoke_tool=invoke,
                            strict_json_schema=False, needs_approval=approve_finish and name == "finish")

    def stop(context, tool_results):
        return ToolsToFinalOutputResult(is_final_output=desk.finished, final_output=desk.stop_reason or None)

    return Agent(name="story-check", instructions=prompts.SYSTEM, model=Scripted(), tools=[make(s) for s in TOOLS],
                 tool_use_behavior=stop, reset_tool_choice=False,
                 model_settings=ModelSettings(tool_choice="required", parallel_tool_calls=False))


def walk(o, found):
    if isinstance(o, dict):
        if o.get("type") in ("function_call", "function_call_output") and o.get("call_id"):
            found.append(o)
        for v in o.values():
            walk(v, found)
    elif isinstance(o, list):
        for v in o:
            walk(v, found)


def restore(desk, blob) -> int:
    found = []
    walk(blob, found)
    answered = {i["call_id"] for i in found if i["type"] == "function_call_output"}
    seen, n = set(), 0
    for i in found:
        if i["type"] == "function_call" and i["call_id"] in answered and i["call_id"] not in seen:
            seen.add(i["call_id"])
            desk.call(i["name"], json.loads(i["arguments"]))
            n += 1
    return n


async def main(path, action):
    global DIE_AT
    desk = Desk(corpus_for(CASE, None), CASE["topic"])
    waiting, replayed, note = False, 0, ""
    if action == "start":
        agent = build(desk, True)
        r = await Runner.run(agent, prompts.user(desk.topic), max_turns=18)
        if r.interruptions:
            waiting = True
            Path(path).write_text(r.to_state().to_string(), encoding="utf-8")
    elif action == "approve":
        agent = build(desk, True)
        s = Path(path).read_text(encoding="utf-8")
        replayed = restore(desk, json.loads(s))
        state = await RunState.from_string(agent, s)
        for item in state.get_interruptions():
            state.approve(item)
        r = await Runner.run(agent, state, max_turns=18)
        waiting = bool(r.interruptions)
    elif action == "start-and-die":
        DIE_AT = 4
        agent = build(desk, False)
        await Runner.run(agent, prompts.user(desk.topic), max_turns=18, session=SQLiteSession("c", path))
    elif action == "continue":
        agent = build(desk, False)
        session = SQLiteSession("c", path)
        saved = await session.get_items()
        note = f"session held {len(saved)} items: {[typ(i) for i in saved]}"
        replayed = restore(desk, saved)
        r = await Runner.run(agent, [], max_turns=18, session=session)
    print(json.dumps({"model_calls": CALLS, "replayed": replayed, "waiting": waiting, "finished": desk.finished,
                      "status": (desk.report or {}).get("status"), "read": len(desk.read), "note": note}))


def run_step(path: str, action: str):
    r = subprocess.run([sys.executable, __file__, path, action], capture_output=True, text=True)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    return json.loads(lines[-1]) if lines else None


def orchestrate() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="storycheck-resume-sdk-"))
    state, sess = str(tmp / "run_state.json"), str(tmp / "session.sqlite")
    results = []

    def check(label, got, want):
        ok = isinstance(got, dict) and all(got.get(k) == v for k, v in want.items())
        results.append((label, ok, json.dumps(got)))

    check("A1 run stops before the report is submitted", run_step(state, "start"),
          {"waiting": True, "finished": False, "model_calls": 5})
    check("A2 new process: approve -> accepted, no model call repeated", run_step(state, "approve"),
          {"finished": True, "status": "ok", "model_calls": 0, "replayed": 4})
    results.append(("C1 process killed as it makes model call 4 of 5", run_step(sess, "start-and-die") is None, "null"))
    check("C2 new process: continues from the saved session, 2 calls not 5", run_step(sess, "continue"),
          {"finished": True, "status": "ok", "model_calls": 2, "replayed": 3})
    for label, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}\n        {detail}")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} Agents SDK resume checks passed.")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    if len(sys.argv) == 3:
        asyncio.run(main(sys.argv[1], sys.argv[2]))
    else:
        sys.exit(orchestrate())
