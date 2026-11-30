"""Prove that a LangGraph run can stop, lose its process, and continue. No model involved.

  python evals/check_resume.py

Every step below runs in its own Python process. The only thing the processes share is one
SQLite file holding LangGraph's checkpoints. A scripted stand-in replaces the model (search,
search, read, read, finish), so this costs nothing and gives the same result every time.

  A  pause for approval, restart, approve          -> report accepted, 0 model calls repeated
  B  pause, restart, reviewer says no, then yes    -> the agent is asked again, then accepted
  C  process killed in the middle of a run         -> continues from the saved step
  D  MUTATION: resume without rebuilding the desk  -> report NOT accepted (shows the rebuild matters)
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from evals.run_evals import corpus_for  # noqa: E402
from storycheck import graph_agent, llm, prompts  # noqa: E402
from storycheck.desk import Desk  # noqa: E402
from storycheck.env import ROOT  # noqa: E402
from storycheck.trace import Tracer  # noqa: E402

CASE = next(c for c in json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))["cases"]
            if c["id"] == "s04_vague_and_precise_fit")
MODEL_CALLS = 0
DIE_AT_CALL = 0   # when set, the process dies as the model is called for the Nth time


def scripted_model(messages, tools=None, tool_choice=None, model=None) -> dict:
    """Stands in for the model. It looks only at the conversation, so it behaves the same in any process."""
    global MODEL_CALLS
    MODEL_CALLS += 1
    if DIE_AT_CALL and MODEL_CALLS == DIE_AT_CALL:
        os._exit(1)   # no clean-up at all, like a crash
    results = [json.loads(m["content"]) for m in messages if m.get("role") == "tool"]
    n = sum(1 for m in messages if m.get("tool_calls"))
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
    call = {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
    return {"message": {"role": "assistant", "content": None, "tool_calls": [call]}, "content": None,
            "tool_calls": [{"id": call["id"], "name": name, "args": args}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cached_tokens": 0}, "latency_ms": 0}


def step(db: str, thread: str, action: str) -> None:
    """One process: open the checkpoint file, do one thing, print what happened as JSON."""
    global DIE_AT_CALL
    llm.chat = scripted_model
    desk = Desk(corpus_for(CASE, None), CASE["topic"])
    saver = SqliteSaver(sqlite3.connect(db, check_same_thread=False))
    app = graph_agent.build(desk, Tracer("resume-check", quiet=True), checkpointer=saver,
                            approve_finish=not thread.startswith("c"))
    config = {"configurable": {"thread_id": thread}, "recursion_limit": 100}
    replayed = 0
    if action in ("start", "start-and-die"):
        DIE_AT_CALL = 4 if action == "start-and-die" else 0
        send = {"messages": [{"role": "system", "content": prompts.SYSTEM},
                             {"role": "user", "content": prompts.user(desk.topic)}],
                "pending": [], "steps": 0, "stop": ""}
    else:
        saved = app.get_state(config).values
        if action != "approve-without-rebuild":
            replayed = graph_agent.restore(desk, saved["messages"])
        send = None if action == "continue" else Command(resume="approve" if action.startswith("approve") else action)
    # "sync" = each step is on disk before the next one starts. With LangGraph's default ("async")
    # check C lost its saved steps when the process was killed, and started again from the top.
    out = app.invoke(send, config=config, durability="sync")
    print(json.dumps({"model_calls": MODEL_CALLS, "replayed": replayed, "waiting": "__interrupt__" in out,
                      "finished": desk.finished, "status": (desk.report or {}).get("status"),
                      "agreed": len((desk.report or {}).get("agreed", [])), "read": len(desk.read),
                      "steps": out.get("steps")}))


def run_step(db: str, thread: str, action: str) -> dict | None:
    r = subprocess.run([sys.executable, __file__, db, thread, action], capture_output=True, text=True)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    if r.returncode != 0 or not lines:
        return None if action == "start-and-die" and r.returncode == 1 else {"error": (r.stderr or r.stdout)[-400:]}
    return json.loads(lines[-1])


def main() -> int:
    db = str(Path(tempfile.mkdtemp(prefix="storycheck-resume-")) / "checkpoints.sqlite")
    results: list[tuple[str, bool, str]] = []

    def check(label: str, got, want: dict) -> None:
        ok = isinstance(got, dict) and all(got.get(k) == v for k, v in want.items())
        results.append((label, ok, json.dumps(got)))

    a1 = run_step(db, "a", "start")
    check("A1 run stops before the report is submitted", a1, {"waiting": True, "finished": False, "model_calls": 5})
    a2 = run_step(db, "a", "approve")
    check("A2 new process: approve -> accepted, no model call repeated", a2,
          {"finished": True, "status": "ok", "agreed": 1, "model_calls": 0, "replayed": 4, "read": 2})

    run_step(db, "b", "start")
    b2 = run_step(db, "b", "the crowd figure is not supported")
    check("B2 new process: reviewer says no -> agent asked again, waits again", b2,
          {"waiting": True, "finished": False, "model_calls": 1})
    b3 = run_step(db, "b", "approve")
    check("B3 new process: approve -> accepted", b3, {"finished": True, "status": "ok", "model_calls": 0})

    c1 = run_step(db, "c", "start-and-die")
    results.append(("C1 process killed as it makes model call 4 of 5", c1 is None, json.dumps(c1)))
    c2 = run_step(db, "c", "continue")
    check("C2 new process: continues from the saved step, 2 calls not 5", c2,
          {"finished": True, "status": "ok", "model_calls": 2, "replayed": 3})

    run_step(db, "d", "start")
    d2 = run_step(db, "d", "approve-without-rebuild")
    check("D2 MUTATION: desk not rebuilt -> report NOT accepted", d2, {"finished": False, "read": 0})

    for label, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}\n        {detail}")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed} of {len(results)} resume checks passed. Checkpoints: {db}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    if len(sys.argv) == 4:
        step(*sys.argv[1:])
    else:
        sys.exit(main())
