"""Offline verification: FunctionModel scripted policy == evals/fake_model.ScriptedModel."""
import json, pathlib, sys, tempfile
from datetime import datetime
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart, TextPart
from pydantic_ai.models.function import FunctionModel, AgentInfo
from pydantic_ai.models.test import TestModel
from agent.store import LogStore
from agent.schemas import Period
from agent.trace import Trace
from evals.fake_model import ScriptedModel
from evals.graders.code import grade
import spike

CASES = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev")
scripted = ScriptedModel()

def policy(messages, info: AgentInfo) -> ModelResponse:
    # Reuse the existing ScriptedModel by translating Pydantic AI history -> OpenAI-style dicts.
    msgs = []
    for m in messages:
        for p in m.parts:
            if isinstance(p, ToolCallPart):
                msgs.append({"role": "assistant", "tool_calls": [{"id": p.tool_call_id, "function": {"name": p.tool_name, "arguments": p.args_as_json_str()}}]})
            elif isinstance(p, ToolReturnPart):
                msgs.append({"role": "tool", "tool_call_id": p.tool_call_id, "content": json.dumps(p.content, default=str)})
    r = scripted(messages=msgs)
    c = r.choices[0].message.tool_calls[0] if r.choices[0].message.tool_calls else None
    name = c.function.name if c else None
    if name == "submit_report":
        name = info.output_tools[0].name       # PAI's final output tool is auto-generated from ReportBody
    return ModelResponse(parts=[ToolCallPart(name, json.loads(c.function.arguments), tool_call_id=c.id)])

def load(case):
    key = json.loads((CASES / case / "answer.json").read_text())
    p = key["period"]
    return key, LogStore.from_parquet(CASES / case / "window.parquet"), Period(start=datetime.fromisoformat(p["start"]), end=datetime.fromisoformat(p["end"]))

if __name__ == "__main__":
    for case in ["03_sqli_single_a", "09_low_and_slow", "01_benign_a"]:
        key, store, period = load(case)
        tr = Trace(directory=pathlib.Path(tempfile.mkdtemp(prefix="sherlog-pai-")))
        rep, res, tr = spike.investigate(period, store, model=FunctionModel(policy), trace=tr)
        g = grade(key, rep.model_dump(mode="json"), store)
        print(case, res.stop_reason, "steps", res.steps, "verdict", rep.verdict.value, "graded", g["passed"], g["failed"])
        if case == "03_sqli_single_a":
            print("\n".join(json.dumps({k: v for k, v in e.items() if k not in ("t", "run_id", "result_preview")}) for e in tr.events))
