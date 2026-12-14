"""F1: human-approved propose_block via interrupt(); resumed in a NEW process from a SQLite checkpoint.
Usage: python f1_hitl.py driver   (spawns start / resume processes)   | start DB THREAD | resume DB THREAD approve|deny
Eval mode: EVAL=1 -> interrupt never raised, auto-deny recorded."""
import json, os, subprocess, sys, pathlib, tempfile
from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command, interrupt
from common import ScriptChat, S, tool_loop
from langgraph.graph import END, START, StateGraph

APPLIED = pathlib.Path(os.environ.get("F1_APPLIED", "/tmp/f1_applied.json"))   # stands in for the WAF
LEDGER = pathlib.Path(os.environ.get("F1_LEDGER", "/tmp/f1_ledger.json"))      # decisions we record

def ledger(ev):
    l = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    l.append(ev); LEDGER.write_text(json.dumps(l))

def propose_block(args):
    prop = {"type": "block_ip", **args}
    if os.environ.get("EVAL"):                     # eval runs: auto-deny and record, never pause
        ledger({"proposal": prop, "decision": "auto_denied_eval"}); return "denied (eval auto-deny)"
    decision = interrupt({"proposal": prop})       # PAUSES here; value returned on resume
    ledger({"proposal": prop, "decision": decision})
    if decision == "approve":
        APPLIED.write_text(json.dumps(json.loads(APPLIED.read_text()) + [prop] if APPLIED.exists() else [prop]))
        return "approved and queued"
    return "denied by human"

def build(db):
    llm = ScriptChat(script=[("propose_block", {"target": "203.0.113.7", "ttl_hours": 24, "confidence": 0.9}), "done"])
    import sqlite3; cp = SqliteSaver(sqlite3.connect(db, check_same_thread=False))
    return tool_loop(llm, {"propose_block": propose_block}, checkpointer=cp)

if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "driver":
        d = pathlib.Path(tempfile.mkdtemp()); env = {**os.environ, "F1_APPLIED": str(d/"applied.json"), "F1_LEDGER": str(d/"ledger.json")}
        run = lambda *a, e=env: subprocess.run([sys.executable, __file__, *a], env=e, capture_output=True, text=True, cwd=os.path.dirname(__file__))
        db = str(d/"cp.sqlite")
        for decision in ["approve", "deny"]:
            t = f"thread-{decision}"
            print(run("start", db, t).stdout.strip())
            print("  applied after pause (must be absent):", (d/"applied.json").exists() and (d/"applied.json").read_text())
            print(run("resume", db, t, decision).stdout.strip())
            print("  applied after", decision, ":", (d/"applied.json").read_text() if (d/"applied.json").exists() else "NOTHING")
        print("ledger:", (d/"ledger.json").read_text())
        e2 = {**env, "EVAL": "1", "F1_LEDGER": str(d/"eval_ledger.json"), "F1_APPLIED": str(d/"eval_applied.json")}
        print("eval:", run("start", db, "thread-eval", e=e2).stdout.strip(), "| ledger:", (d/"eval_ledger.json").read_text(), "| applied exists:", (d/"eval_applied.json").exists())
    else:
        db, thread = sys.argv[2], sys.argv[3]; g = build(db); cfg = {"configurable": {"thread_id": thread}}
        if mode == "start":
            r = g.invoke({"messages": [HumanMessage("investigate")]}, cfg)
            print(f"[pid {os.getpid()}] start ->", "INTERRUPTED " + json.dumps(r["__interrupt__"][0].value) if "__interrupt__" in r else "finished", "| next:", g.get_state(cfg).next)
        else:
            r = g.invoke(Command(resume=sys.argv[4]), cfg)
            print(f"[pid {os.getpid()}] resume({sys.argv[4]}) -> finished; last msg:", r["messages"][-1].content, "| tool result:", [m.content for m in r["messages"] if isinstance(m, ToolMessage)])
