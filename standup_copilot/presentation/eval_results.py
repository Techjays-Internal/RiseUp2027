"""Eval results files: used by the CLI (writing + one-line summary)."""
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.usecases.run_eval_suite import SuiteResult

RESULTS_DIR = Path("evals/results")


def format_summary(passed: int, total: int, pass_rate: float, failed: int, errored: int,
                   engine: str, model: str) -> str:
    return (f"pass {passed}/{total} ({pass_rate:.0%}) · "
            f"fail {failed} · error {errored} · {engine} · {model}")


def summary_line(suite: SuiteResult) -> str:
    return format_summary(suite.passed, len(suite.results), suite.pass_rate, suite.failed,
                          suite.errored, suite.engine, suite.model)


def write_results(
    suite: SuiteResult, out_dir: Path, started: datetime, finished: datetime
) -> Path:
    """Writes ``<out_dir>/<YYYYmmdd-HHMMSS>-<engine>[-N].json`` and returns its path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = started.strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}-{suite.engine}.json"
    n = 1
    while path.exists():
        n += 1
        path = out_dir / f"{stamp}-{suite.engine}-{n}.json"
    payload = {
        "engine": suite.engine, "model": suite.model,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "passed": suite.passed, "failed": suite.failed, "errored": suite.errored,
        "pass_rate": suite.pass_rate,
        "results": [asdict(r) for r in suite.results],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
