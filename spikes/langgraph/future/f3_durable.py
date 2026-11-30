"""F3: scheduled investigate(period) with crash + resume + idempotent retry on a SQLite checkpointer.
thread_id = period key -> same period never re-executed once complete; a crashed period resumes after the last completed step.
Usage: python f3_durable.py driver"""
import json, os, sqlite3, subprocess, sys, pathlib, tempfile
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from common import ScriptChat, tool_loop

def build(db, execlog, crash_at):
    def mk(name):
        def f(args):
            with open(execlog, "a") as fh: fh.write(name + "\n")        # side-effect counter (real tools: read-only DB queries)
            if crash_at == name: os._exit(137)                          # simulate SIGKILL mid-run, after this tool started
            return f"{name} ok"
        return f
    llm = ScriptChat(script=[("log_stats", {}), ("match_signatures", {}), ("query_logs", {}), "report: attack"])
    cp = SqliteSaver(sqlite3.connect(db, check_same_thread=False))
    return tool_loop(llm, {n: mk(n) for n in ["log_stats", "match_signatures", "query_logs"]}, checkpointer=cp), cp

if __name__ == "__main__":
    if sys.argv[1] == "driver":
        d = pathlib.Path(tempfile.mkdtemp()); db, log = str(d / "cp.sqlite"), str(d / "exec.log")
        def run(*a, **e):
            p = subprocess.run([sys.executable, __file__, *a], env={**os.environ, **e}, capture_output=True, text=True); return p.returncode, p.stdout.strip().replace("\n", " ")
        period = "2026-12-03T10:00/10:05"
        print("run 1 (crash in match_signatures):", run("go", db, log, period, CRASH="match_signatures"))
        print("exec log after crash:", open(log).read().split())
        print("run 2 (resume same period, new process):", run("go", db, log, period))
        print("exec log after resume (log_stats NOT re-run):", open(log).read().split())
        print("run 3 (scheduler fires again, same period):", run("go", db, log, period))
        print("exec log after retry (unchanged = idempotent):", open(log).read().split())
        print("run 4 (next period):", run("go", db, log, "2026-12-03T10:05/10:10"))
    else:
        db, log, period = sys.argv[2:5]
        g, cp = build(db, log, os.environ.get("CRASH")); cfg = {"configurable": {"thread_id": period}}
        st = g.get_state(cfg)
        print("  [state] next=", st.next, "n_msgs=", len((st.values or {}).get("messages", [])))
        if st.values and not st.next: print("already complete:", st.values["messages"][-1].content); sys.exit(0)
        r = g.invoke(None if st.next else {"messages": [HumanMessage(f"investigate {period}")]}, cfg, durability=os.environ.get("DUR", "sync"))
        print("done:", r["messages"][-1].content, "| resumed" if st.next else "| fresh")
