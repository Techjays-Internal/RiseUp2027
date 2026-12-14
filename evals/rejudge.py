"""Re-grade an existing results file with the current judge rubric (no agent re-run).

    uv run python evals/rejudge.py traces/eval_results_X.json

Faithfulness scores are only comparable under the same rubric version. The baseline was judged with rubric v1,
which was then tightened twice against the hand labels (evals/judge_set/agreement_log.md). This re-runs the judge on
the inputs saved for every run (traces/judge_inputs/<run_id>.json), replaces the faithfulness verdicts, recomputes
the summary and writes a new file next to the old one: eval_results_X.rejudged-<rubric>.json.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from priorauth import data
from priorauth.config import TRACES_DIR, judge_model
from priorauth.evaluation import aggregate, categorize
from priorauth.judge import RUBRIC_VERSION, judge
from priorauth.tracing import read_trace


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("-j", "--concurrency", type=int, default=6)
    args = ap.parse_args()
    src = Path(args.results)
    res = json.loads(src.read_text())

    def regrade(r: dict) -> dict:
        path = TRACES_DIR / "judge_inputs" / f"{r['run_id']}.json"
        if not path.exists():
            return r
        item = json.loads(path.read_text())
        v = judge(item)
        reasons = [f"{k}: {x['reason']}" for k, x in v.get("items", {}).items() if not x["pass"]]
        r["dimensions"]["faithfulness"] = {"passed": v.get("passed"), "reasons": reasons,
                                           "items": {k: x["pass"] for k, x in v.get("items", {}).items()}}
        r["judge"], r["judge_cost_usd"] = v, v.get("cost_usd")
        trace = read_trace(r["run_id"])
        packet = next((x.get("output") for x in reversed(trace) if x.get("type") == "result"), None)
        r["categories"] = categorize(data.load_expected(r["case_id"]), packet, trace, r["checks"], r.get("error"),
                                     r["dimensions"])
        return r

    with ThreadPoolExecutor(args.concurrency) as pool:
        results = list(pool.map(regrade, res["results"]))
    res.update(aggregate(results), results=results, judge_model=judge_model(), judge_rubric=RUBRIC_VERSION,
               rejudged_from=src.name)
    out = src.with_name(f"{src.stem}.rejudged-{RUBRIC_VERSION}.json")
    out.write_text(json.dumps(res, indent=2, default=str))
    f = res["dimensions"].get("faithfulness", {})
    print(f"faithfulness {f.get('mean')}% (runs {f.get('per_run')}) under rubric {RUBRIC_VERSION} · "
          f"judge ${res.get('judge_cost_usd') or 0:.3f} · wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
