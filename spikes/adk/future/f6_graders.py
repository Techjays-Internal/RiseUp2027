"""Custom ADK eval metric that delegates to OUR evals.graders.code.grade (referenced by dotted path from the eval config)."""
import json, pathlib
from google.adk.evaluation.evaluator import EvaluationResult, PerInvocationResult
from google.adk.evaluation.eval_metrics import EvalStatus
from agent.store import LogStore
from evals.graders.code import grade
CASES = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev")

def sherlog_grade(eval_metric, actual, expected, scenario) -> EvaluationResult:
    per = []
    for inv in actual:
        case_id = inv.user_content.parts[0].text.split("case=")[1].split()[0]
        key = json.loads((CASES / case_id / "answer.json").read_text())
        report = json.loads(inv.final_response.parts[0].text)
        g = grade(key, report, LogStore.from_parquet(CASES / case_id / "window.parquet"))
        per.append(PerInvocationResult(actual_invocation=inv, score=1.0 if g["passed"] else 0.0,
                                       eval_status=EvalStatus.PASSED if g["passed"] else EvalStatus.FAILED))
    s = sum(p.score for p in per) / len(per)
    return EvaluationResult(overall_score=s, overall_eval_status=EvalStatus.PASSED if s == 1 else EvalStatus.FAILED, per_invocation_results=per)
