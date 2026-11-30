"""F8: 5 concurrent async investigations (each own ToolBox/state, 0.3s model latency) + streamed events + FastAPI SSE endpoint."""
import asyncio, json, time
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, Tool, RunContext
from pydantic_ai.models.function import FunctionModel, DeltaToolCall
from agent.tools import _clean

class Out(BaseModel):
    summary: str
class Deps(BaseModel):
    window: str

async def policy(m, info):
    await asyncio.sleep(0.3)                       # simulated LLM latency
    n = len(returned(m))
    return call("log_stats", {}, 1) if n == 0 else call(info.output_tools[0].name, {"summary": f"window {m[0].parts[-1].content}"}, 9)

async def sstream(m, info):
    await asyncio.sleep(0.3)
    n = len(returned(m))
    if n == 0: yield {0: DeltaToolCall(name="log_stats", json_args="{}", tool_call_id="c1")}
    else: yield {0: DeltaToolCall(name=info.output_tools[0].name, json_args='{"summary": "streamed"}', tool_call_id="c9")}

def build(tb):
    tools = [Tool.from_schema(function=(lambda _n=n, **kw: tb.call(_n, kw)), name=n, description=d, json_schema=_clean(mm.model_json_schema())) for n, (d, mm, _f) in tb.registry.items()]
    return Agent(FunctionModel(policy, stream_function=sstream), output_type=Out, tools=tools)

async def investigate(i):
    tb, _, _ = toolbox()
    r = await build(tb).run(f"W{i}")
    return r.output.summary

async def stream(i):
    tb, _, _ = toolbox(); evs = []
    async with build(tb).run_stream_events(f"S{i}") as events:
        async for ev in events:
            evs.append(type(ev).__name__)
    return evs

async def main():
    t = time.perf_counter(); outs = await asyncio.gather(*[investigate(i) for i in range(5)])
    dt = time.perf_counter() - t
    print(f"5 concurrent runs in {dt:.2f}s (sequential would be ~3.0s); outputs distinct & correct:", outs == [f"window W{i}" for i in range(5)], outs)
    print("event types streamed:", await stream(0))
asyncio.run(main())

# FastAPI SSE
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
app = FastAPI()
@app.get("/investigate/{w}")
async def inv(w: str):
    async def gen():
        tb, _, _ = toolbox()
        async with build(tb).run_stream_events(w) as events:
            async for ev in events:
                yield f"data: {type(ev).__name__}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
with TestClient(app) as c:
    r = c.get("/investigate/api1"); print("FastAPI SSE:", r.status_code, r.text.replace("\n", " ")[:200])
