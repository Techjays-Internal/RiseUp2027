"""F6b: ADK eval framework hosting OUR code grader as a custom metric. Run: ../.venv/bin/python f6_eval_bridge.py"""
import asyncio, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1])); sys.path.insert(0, str(pathlib.Path(__file__).parent))
from google.adk.evaluation.custom_metric_evaluator import _CustomMetricEvaluator
from google.adk.evaluation.eval_case import Invocation, IntermediateData
from google.adk.evaluation.eval_metrics import EvalMetric
from google.genai import types
from adk_sherlog import ScriptedLlm, investigate_async, trajectory
from agent.schemas import InvestigationReport, Period
from agent.store import LogStore, parse_time
CASES = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev")
async def main():
    invs = []
    for cid in ["03_sqli_single_a", "01_benign_a"]:
        key = json.loads((CASES / cid / "answer.json").read_text()); store = LogStore.from_parquet(CASES / cid / "window.parquet")
        period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
        body, ev = await investigate_async(period, store, ScriptedLlm())
        rep = InvestigationReport(**body.model_dump(), period=period)
        invs.append(Invocation(user_content=types.Content(role="user", parts=[types.Part(text=f"case={cid}")]),
            final_response=types.Content(role="model", parts=[types.Part(text=rep.model_dump_json())]),
            intermediate_data=IntermediateData(tool_uses=[types.FunctionCall(name=n, args=a) for n, a in trajectory(ev)])))
    m = EvalMetric(metric_name="sherlog_code_grader", custom_function_path="f6_graders.sherlog_grade")
    res = await _CustomMetricEvaluator(m, m.custom_function_path).evaluate_invocations(invs)
    print("ADK eval custom-metric result:", res.overall_score, res.overall_eval_status, [p.score for p in res.per_invocation_results])
asyncio.run(main())
