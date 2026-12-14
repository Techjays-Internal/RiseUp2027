"""Re-apply the current code checks to a saved results file, without re-running the agent.

Use after fixing a grader: the answers and traces are the same, only the scoring
changes. The LLM judge's verdicts are kept as they were.

python -m evals.rescore evals/results/eval-...-baseline.json
"""

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from concurrent.futures import ThreadPoolExecutor

from dotenv import load_dotenv

from evals.grading import overall_passed, score_dimensions
from evals.judge import judge_answer, judge_model
from evals.run_evals import CASES_PATH, failure_category, load_cases
from pepsight.llm import make_client
from pepsight.tracing.trace import TRACES_DIR, Trace


def earlier_trace_paths(row: dict[str, Any], trace: Trace, case: dict[str, Any]) -> list[Path]:
    if row.get("earlier_traces"):
        return [Path(p) for p in row["earlier_traces"]]
    if not case.get("setup") or not trace.thread_id:
        return []
    same_thread = []
    for path in TRACES_DIR.glob("run-*.json"):
        if trace.thread_id in path.read_text()[:400]:
            other = Trace.load(path)
            if other.thread_id == trace.thread_id and other.started_at < trace.started_at:
                same_thread.append((other.started_at, path))
    return [path for _, path in sorted(same_thread)]


def earlier_traces(row: dict[str, Any], trace: Trace, case: dict[str, Any]) -> tuple:
    return tuple(Trace.load(path) for path in earlier_trace_paths(row, trace, case))


def rescore_row(row: dict[str, Any], case: dict[str, Any], judge=None) -> dict[str, Any]:
    trace = Trace.load(Path(row["trace"]))
    earlier = earlier_traces(row, trace, case)
    scores = score_dimensions(case, row["answer"], row["outcome"], trace, row["expected"], earlier)
    result = SimpleNamespace(answer=row["answer"], outcome=row["outcome"], trace=trace)
    dimensions = {name: score.as_dict() for name, score in scores.items()}
    if judge is not None:
        verdict = judge_answer(judge, case["question"], row["answer"], trace, earlier)
        dimensions["quality"] = verdict.as_dict()
    elif "quality" in row["dimensions"]:
        dimensions["quality"] = row["dimensions"]["quality"]
    failed = [name for name, score in scores.items() if score.passed is False]
    return {
        **row,
        "passed": overall_passed(scores),
        "reason": "; ".join(scores[name].reason for name in failed) or "all checks passed",
        "failure_category": failure_category(case, result, scores, row["expected"]),
        "dimensions": dimensions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Re-score saved eval results.")
    parser.add_argument("results", type=Path)
    parser.add_argument("--judge", action="store_true", help="Also re-run the LLM judge")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    load_dotenv()
    judge = make_client() if args.judge else None
    data = json.loads(args.results.read_text())
    cases = {case["id"]: case for case in load_cases(CASES_PATH, [])}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        data["cases"] = list(
            pool.map(lambda row: rescore_row(row, cases[row["id"]], judge), data["cases"])
        )
    data["passed"] = sum(row["passed"] for row in data["cases"])
    data.setdefault("settings", {})["rescored"] = True
    if judge is not None:
        data["settings"]["judge_model"] = judge_model()
    suffix = "-rejudged" if judge is not None else "-rescored"
    out = args.results.with_name(args.results.stem.replace("-rescored", "") + suffix + ".json")
    out.write_text(json.dumps(data, indent=2))
    print(f"{data['passed']}/{data['total']} passed after re-scoring. Written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
