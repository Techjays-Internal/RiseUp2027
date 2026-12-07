"""F3: durable investigate(period) with DBOS (SQLite backend). Crash mid-run (os._exit in tool 3), restart process,
completed model/tool steps are replayed from the DB (not re-executed); same workflow ID = idempotent.
usage: f3_dbos.py crash | recover | again   (run in this order, each a new process)"""
import os, sys, json, pathlib
from common import *
from dbos import DBOS, DBOSConfig, SetWorkflowID
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.durable_exec.dbos import DBOSDurability
from pydantic_ai.models.function import FunctionModel

HERE = pathlib.Path(__file__).parent
EXEC_LOG = HERE / "f3_exec.log"          # side-effect log: one line per real tool execution
class Out(BaseModel):
    summary: str

def policy(messages, info):
    n = len(returned(messages))
    if n < 3:
        return call("step_tool", {"n": n + 1}, n + 1)
    return call(info.output_tools[0].name, {"summary": f"done after {n} tool results"}, 99)

agent = Agent(FunctionModel(policy, model_name="scripted"), output_type=Out, name="sherlog_f3", capabilities=[DBOSDurability()])

@DBOS.step()
def _do_step(n: int) -> str:
    with EXEC_LOG.open("a") as f: f.write(f"exec step_tool n={n} pid={os.getpid()}\n")
    if n == 3 and os.environ.get("CRASH") == "1":
        os._exit(1)                       # hard crash mid-run, like a SIGKILL/OOM
    return f"result {n}"

@agent.tool_plain
def step_tool(n: int) -> str:
    return _do_step(n)

@DBOS.workflow()
async def investigate(period_key: str) -> str:
    return (await agent.run(f"investigate {period_key}")).output.summary

if __name__ == "__main__":
    mode = sys.argv[1]
    cfg: DBOSConfig = {"name": "sherlog_f3", "system_database_url": f"sqlite:///{HERE}/f3_dbos.sqlite", "application_version": "v1"}
    DBOS(config=cfg)
    DBOS.launch()   # on launch DBOS auto-recovers PENDING workflows owned by this app version
    import asyncio
    if mode == "crash":
        EXEC_LOG.unlink(missing_ok=True)
        (HERE / "f3_dbos.sqlite").exists()
        with SetWorkflowID("window-2026-12-03T10:00"):
            asyncio.run(investigate("10:00"))
    elif mode in ("recover", "again"):
        import time
        if mode == "recover":
            time.sleep(3)  # recovery of the pending workflow runs in background threads
        h = DBOS.retrieve_workflow("window-2026-12-03T10:00")
        print("status:", h.get_status().status, "| result:", h.get_result())
        if mode == "again":                # same period ID submitted again by a retrying scheduler
            with SetWorkflowID("window-2026-12-03T10:00"):
                print("re-submit same ID ->", asyncio.run(investigate("10:00")))
        print("EXEC LOG:\n" + EXEC_LOG.read_text())
