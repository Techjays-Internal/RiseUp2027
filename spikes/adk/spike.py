"""STEP 0 spike: today's loop on ADK, offline. Run: .venv/bin/python spike.py"""
import asyncio, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from adk_sherlog import ScriptedLlm, investigate_async, trajectory
from agent.schemas import InvestigationReport, Period
from agent.store import LogStore, parse_time
from evals.graders.code import grade

CASES = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev")

def investigate(period, store, model, max_steps=20):
    """Plain sync function call; ADK Runner/Session hidden inside investigate_async."""
    body, events = asyncio.run(investigate_async(period, store, model, max_steps=max_steps))
    return body, events

if __name__ == "__main__":
    for cid in ["03_sqli_single_a", "09_low_and_slow", "01_benign_a"]:
        key = json.loads((CASES / cid / "answer.json").read_text())
        store = LogStore.from_parquet(CASES / cid / "window.parquet")
        period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
        t = time.time(); body, events = investigate(period, store, ScriptedLlm())
        rep = InvestigationReport(**body.model_dump(), period=period)
        g = grade(key, rep.model_dump(mode="json"), store)
        print(cid, "passed=", g["passed"], g["failed"], "verdict=", rep.verdict.value,
              "traj=", [n for n, _ in trajectory(events)], f"{time.time()-t:.2f}s")
