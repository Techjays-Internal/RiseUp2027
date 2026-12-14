import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pepsight.tracing.trace import TRACES_DIR

RESULTS_DIR = Path(__file__).resolve().parents[2] / "evals" / "results"


@dataclass(frozen=True)
class TraceSummary:
    path: Path
    started_at: str
    question: str
    outcome: str
    tokens: int
    seconds: float

    @property
    def label(self) -> str:
        question = self.question if len(self.question) <= 70 else self.question[:67] + "..."
        return f"{self.started_at} | {self.outcome or '?'} | {question}"


@dataclass(frozen=True)
class EvalRunSummary:
    path: Path
    run_at: str
    passed: int
    total: int
    avg_tokens: float
    avg_seconds: float
    avg_cost: float | None = None

    @property
    def label(self) -> str:
        return f"{self.run_at} | {self.passed}/{self.total} passed"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text())


def list_traces(directory: Path = TRACES_DIR) -> list[TraceSummary]:
    summaries = []
    for path in sorted(directory.glob("run-*.json"), reverse=True):
        try:
            trace = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        totals = trace.get("totals", {})
        summaries.append(
            TraceSummary(
                path=path,
                started_at=trace.get("started_at", ""),
                question=trace.get("question", ""),
                outcome=trace.get("outcome", ""),
                tokens=totals.get("input_tokens", 0) + totals.get("output_tokens", 0),
                seconds=totals.get("latency_ms", 0) / 1000,
            )
        )
    return summaries


def list_eval_runs(directory: Path = RESULTS_DIR) -> list[EvalRunSummary]:
    summaries = []
    for path in sorted(directory.glob("eval-*.json"), reverse=True):
        try:
            run = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        cases = run.get("cases", [])
        count = len(cases) or 1
        summaries.append(
            EvalRunSummary(
                path=path,
                run_at=run.get("run_at", ""),
                passed=run.get("passed", 0),
                total=run.get("total", 0),
                avg_tokens=sum(_case_tokens(c) for c in cases) / count,
                avg_seconds=sum(c.get("seconds", 0) for c in cases) / count,
                avg_cost=_average_cost(cases),
            )
        )
    return summaries


def case_rows(run: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "case": case["id"],
            "result": "PASS" if case["passed"] else "FAIL",
            "category": case.get("failure_category") or "",
            "calls": case.get("model_calls", 0),
            "tokens": _case_tokens(case),
            "cost": format_cost(case.get("cost_usd")),
            "secs": case.get("seconds", 0),
            "reason": case.get("reason", ""),
        }
        for case in run.get("cases", [])
    ]


def format_cost(cost: float | None) -> str:
    return "n/a" if cost is None else f"${cost:.3f}"


def step_title(step: dict[str, Any]) -> str:
    details = step["details"]
    seconds = f"{step['latency_ms'] / 1000:.1f}s"
    if step["kind"] == "model_error":
        return f"Step {step['index']} - model unreachable after retries - {seconds}"
    if step["kind"] == "model_call":
        tokens = f"{details['input_tokens']:,} in / {details['output_tokens']:,} out"
        requested = [call.get("name") or "?" for call in details.get("tool_calls", [])]
        decision = f"asks for {', '.join(requested)}" if requested else "writes the answer"
        retried = f" - {details['retries']} retries" if details.get("retries") else ""
        trimmed = details.get("trimmed_results")
        trimmed = f" - {trimmed} old results trimmed" if trimmed else ""
        return (
            f"Step {step['index']} - model {decision} - {seconds} - {tokens} tokens"
            f"{retried}{trimmed}"
        )
    if details.get("repeated"):
        return f"Step {step['index']} - tool {details['name']} (REPEAT, not run)"
    status = "ERROR" if details.get("is_error") else "ok"
    return f"Step {step['index']} - tool {details['name']} ({status}) - {seconds}"


def _case_tokens(case: dict[str, Any]) -> int:
    return case.get("input_tokens", 0) + case.get("output_tokens", 0)


def _average_cost(cases: list[dict[str, Any]]) -> float | None:
    costs = [c["cost_usd"] for c in cases if c.get("cost_usd") is not None]
    if not cases or len(costs) < len(cases):
        return None
    return sum(costs) / len(costs)
