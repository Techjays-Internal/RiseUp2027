"""F8: concurrent runs (asyncio.gather + thread-per-run workers) with no cross-talk; FastAPI SSE streaming of events.
Run: ../.venv/bin/python f8_concurrency.py"""
import asyncio, json, pathlib, sys, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import httpx
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from adk_sherlog import ScriptedLlm, investigate_async
from agent.schemas import Period
from agent.store import LogStore, parse_time
from evals.graders.code import grade
from agent.schemas import InvestigationReport
CASES = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev")
IDS = ["03_sqli_single_a", "09_low_and_slow", "01_benign_a", "05_xss", "08_two_campaigns"]

class SlowLlm(ScriptedLlm):          # 0.1s "network latency" per model call, async
    async def generate_content_async(self, req, stream=False):
        await asyncio.sleep(0.1)
        async for r in super().generate_content_async(req, stream): yield r

def load(cid):
    key = json.loads((CASES / cid / "answer.json").read_text()); store = LogStore.from_parquet(CASES / cid / "window.parquet")
    return key, store, Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))

async def one(cid):
    key, store, period = load(cid)
    body, _ = await investigate_async(period, store, SlowLlm())
    return cid, grade(key, InvestigationReport(**body.model_dump(), period=period).model_dump(mode="json"), store)["passed"]

async def main():
    t = time.time(); await one(IDS[0]); single = time.time() - t
    t = time.time(); res = await asyncio.gather(*[one(c) for c in IDS * 4]); conc = time.time() - t
    print(f"1 run: {single:.2f}s ; 20 concurrent asyncio runs: {conc:.2f}s ; all pass & right case: {all(p for _, p in res)} ({len(res)} runs)")
    def worker(cid): return asyncio.run(one(cid))        # scheduler/worker style: sync entry point, a loop per thread
    t = time.time()
    with ThreadPoolExecutor(5) as ex: res2 = list(ex.map(worker, IDS * 2))
    print(f"10 runs in 5 threads (asyncio.run each): {time.time()-t:.2f}s, all pass: {all(p for _, p in res2)}")
    # FastAPI streaming (SSE) of ADK events for one investigation, via in-process ASGI
    app = FastAPI()
    @app.get("/investigate/{cid}")
    async def inv(cid: str):
        key, store, period = load(cid); q: asyncio.Queue = asyncio.Queue()
        async def run():
            await investigate_async(period, store, SlowLlm(), on_event=lambda e: q.put_nowait(e)); q.put_nowait(None)
        task = asyncio.create_task(run())
        async def gen():
            while (e := await q.get()) is not None:
                part = e.content.parts[0] if e.content and e.content.parts else None
                kind = "tool_call:" + part.function_call.name if part and part.function_call else ("tool_result:" + part.function_response.name if part and part.function_response else "other")
                yield f"data: {kind}\n\n"
            await task
        return StreamingResponse(gen(), media_type="text/event-stream")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        t = time.time(); got = []
        async with c.stream("GET", "/investigate/03_sqli_single_a") as r:
            async for line in r.aiter_lines():
                if line.startswith("data:"): got.append((round(time.time() - t, 2), line[6:]))
        print("FastAPI SSE events (t, event):", got)
asyncio.run(main())
