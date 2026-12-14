"""Shared helpers for the future-requirement probes. Offline only: FunctionModel, no network."""
import json, pathlib, sys
from datetime import datetime
ROOT = pathlib.Path("/Users/amal/Projects/sherlog")
sys.path.insert(0, str(ROOT))
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from agent.store import LogStore
from agent.schemas import Period
from agent.tools import ToolBox

CASE = ROOT / "evals/cases/dev/03_sqli_single_a"

def load_case():
    key = json.loads((CASE / "answer.json").read_text())
    p = key["period"]
    return LogStore.from_parquet(CASE / "window.parquet"), Period(start=datetime.fromisoformat(p["start"]), end=datetime.fromisoformat(p["end"]))

def toolbox():
    store, period = load_case()
    return ToolBox(store, period.start, period.end), store, period

def call(name, args, i):
    return ModelResponse(parts=[ToolCallPart(name, args, tool_call_id=f"c{i}")])

def returned(messages):
    return [p for m in messages for p in getattr(m, "parts", []) if isinstance(p, ToolReturnPart)]
