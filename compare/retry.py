"""Compare our hand-written retry loop with Tenacity. No model calls, about a minute.

Both engines run the same guarded tool with every fault mode, several times, and we record:
did it succeed, how many attempts, how long it took, and how long each engine's code is.

    python compare/retry.py            # 5 runs per fault mode per engine
    python compare/retry.py --reps 10
"""
import argparse
import inspect
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from warrantylens import tools  # noqa: E402
from warrantylens.harness import Run, Settings  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
MODES = [None, "flaky", "fail", "malformed", "empty", "slow"]
ENGINES = ["ours", "tenacity"]


def code_lines(fn) -> int:
    """Lines of code in a function, without blank lines, comments and the docstring."""
    src = inspect.getsource(fn).splitlines()[1:]
    lines = [l.strip() for l in src if l.strip() and not l.strip().startswith("#")]
    if lines and lines[0].startswith('"""'):
        doc_end = next(i for i, l in enumerate(lines) if l.endswith('"""') and (i > 0 or l.count('"""') == 2))
        lines = lines[doc_end + 1:]
    return len(lines)


def run_once(engine: str, mode) -> dict:
    settings = Settings(tool_timeout_s=0.5, backoff_base_s=0.25, retry_engine=engine)
    run = Run(claim_id="W-1001", settings=settings, faults={"check_supplier_contract": mode} if mode else {})
    start = time.perf_counter()
    result = run.wrap(tools.check_supplier_contract)(claim_id="W-1001", part_number="SM-220")
    elapsed = (time.perf_counter() - start) * 1000
    waits = [float(g["message"].split("retrying in ")[1].split(" s")[0]) for g in run.guards if g["kind"] == "tool_retry"]
    return {"ok": "error" not in result, "error": result.get("error"), "attempts": run.tool_log[0]["attempts"],
            "ms": round(elapsed), "waits_s": waits}


def main(reps: int) -> dict:
    rows = []
    for mode in MODES:
        for engine in ENGINES:
            runs = [run_once(engine, mode) for _ in range(reps)]
            rows.append({
                "fault": mode or "none", "engine": engine, "runs": reps,
                "success_rate": sum(r["ok"] for r in runs) / reps,
                "outcome": runs[0]["error"] or "OK",
                "avg_attempts": statistics.mean(r["attempts"] for r in runs),
                "avg_ms": round(statistics.mean(r["ms"] for r in runs)),
                "max_ms": max(r["ms"] for r in runs),
                "first_wait_s": [round(r["waits_s"][0], 3) for r in runs if r["waits_s"]],
            })
            print(f"{mode or 'none':10} {engine:9} ok={rows[-1]['success_rate']:.0%} "
                  f"attempts={rows[-1]['avg_attempts']:.1f} avg={rows[-1]['avg_ms']} ms")
    same = all(a["outcome"] == b["outcome"] and a["avg_attempts"] == b["avg_attempts"]
               for a, b in zip(rows[::2], rows[1::2]))
    out = {
        "kind": "retry",
        "ran_at": datetime.now().isoformat(timespec="seconds"),
        "reps": reps,
        "rows": rows,
        "same_behaviour": same,
        "code_lines": {"ours": code_lines(Run._retry_ours), "tenacity": code_lines(Run._retry_tenacity)},
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"retry-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSame outcome and attempts for every fault: {same}")
    print(f"Code lines: ours {out['code_lines']['ours']}, tenacity {out['code_lines']['tenacity']}")
    print(f"Saved {path}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=5)
    main(ap.parse_args().reps)
