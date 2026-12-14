"""F8: concurrent async investigations + FastAPI streaming, no server socket (httpx ASGITransport). Also the REAL spike graph under ainvoke."""
import asyncio, json, time, sys, pathlib, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from common import ScriptChat, S

# (1) toy async graph: 20 runs x (3 model calls + 3 tool calls of 0.2s) -> sequential would be ~12s
async def amodel(s, config): return {"messages": [await llm.ainvoke(s["messages"], config)]}
async def atools(s):
    out = []
    for c in s["messages"][-1].tool_calls:
        await asyncio.sleep(0.2); out.append(ToolMessage(f"{c['name']} ok", tool_call_id=c["id"], name=c["name"]))
    return {"messages": out}
llm = ScriptChat(script=[("log_stats", {}), ("query_logs", {}), ("match_signatures", {}), "done"])   # ONE shared model object across runs: stateless by design
g = StateGraph(S); g.add_node("model", amodel); g.add_node("tools", atools); g.add_edge(START, "model")
g.add_conditional_edges("model", lambda s: "tools" if s["messages"][-1].tool_calls else END, ["tools", END]); g.add_edge("tools", "model"); app = g.compile()

async def main():
    t = time.perf_counter()
    rs = await asyncio.gather(*[app.ainvoke({"messages": [HumanMessage(f"run {i}")]}) for i in range(20)])
    print(f"20 concurrent runs: {time.perf_counter()-t:.2f}s wall (sequential ~{20*3*0.2:.0f}s); each run isolated:", all(r["messages"][0].content == f"run {i}" and len(r["messages"]) == 8 for i, r in enumerate(rs)))
    # (2) FastAPI + streaming events
    from fastapi import FastAPI; from fastapi.responses import StreamingResponse; import httpx
    api = FastAPI()
    @api.get("/investigate/{window}")
    async def inv(window: str):
        async def gen():
            async for upd in app.astream({"messages": [HumanMessage(window)]}, stream_mode="updates"):
                node = next(iter(upd)); yield f"data: {json.dumps({'window': window, 'node': node})}\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api), base_url="http://t") as c:
        t = time.perf_counter()
        resps = await asyncio.gather(*[c.get(f"/investigate/w{i}") for i in range(5)])
        ev = [[json.loads(l[6:]) for l in r.text.splitlines() if l.startswith("data:")] for r in resps]
        print(f"FastAPI: 5 concurrent streamed requests in {time.perf_counter()-t:.2f}s; events per request: {[len(e) for e in ev]}; windows kept separate:", all(all(x['window'] == f'w{i}' for x in e) for i, e in enumerate(ev)))
    # (3) the real spike graph (sync nodes, sync FakeChat) under ainvoke x3 concurrently, compared to sequential
    from spike import _load, build_graph, FakeChat, make_tools  # noqa
    from evals.fake_model import ScriptedModel
    from agent.tools import ToolBox; from agent.trace import Trace; from agent.prompts import SYSTEM_PROMPT, USER_TEMPLATE
    from langchain_core.messages import SystemMessage
    async def one(case):
        key, store, p = _load(case); tb = ToolBox(store, p.start, p.end); gr = build_graph(store, tb, FakeChat(policy=ScriptedModel()), Trace(directory=pathlib.Path(tempfile.mkdtemp())))
        st = {"messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(USER_TEMPLATE.format(start=p.start.isoformat(), end=p.end.isoformat()))], "report": None, "rejections": 0, "steps": 0, "incomplete": False}
        r = await gr.ainvoke(st); return case, r["report"].verdict.value
    cases = ["03_sqli_single_a", "09_low_and_slow", "01_benign_a"]
    seq = [await one(c) for c in cases]; par = await asyncio.gather(*[one(c) for c in cases])
    print("real spike graph via ainvoke: sequential", seq, "| concurrent", list(par), "| identical:", seq == list(par))
asyncio.run(main())
