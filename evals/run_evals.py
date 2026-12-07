"""Run the golden set against the live agent and print a pass/fail table.

  uv run python evals/run_evals.py [--engine raw|fw|adk] [--model claude/haiku] [--only R01,A03] [--workers 2]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import ledger  # noqa: E402
from agent.cli import run  # noqa: E402
from agent.config import load_settings  # noqa: E402
from agent.prompts import ASK_SYSTEM, RECORD_SYSTEM, record_user  # noqa: E402
from agent.tools import Toolbox, always_yes  # noqa: E402
from agent.trace import Tracer  # noqa: E402
from evals.checks import check_ask, check_record  # noqa: E402


def _en(app: Path) -> dict:
    return json.loads((app / "lib/l10n/app_en.arb").read_text(encoding="utf-8"))


def run_case(case: dict, engine: str, model: str | None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "app"
        shutil.copytree(ROOT / "demo_app/lib", app / "lib")
        shutil.copytree(ROOT / "demo_app/decisions", app / "decisions")
        s = replace(load_settings(), app_dir=app, **({"model": model} if model else {}))
        tracer = Tracer(f"eval-{case['id']}")
        t0 = time.monotonic()
        if case["mode"] == "record":
            notes = case.get("notes") or (ROOT / case["notes_file"]).read_text(encoding="utf-8")
            call_id = Path(case.get("notes_file", case["id"])).stem
            tb = Toolbox(s, notes_text=notes, call_id=call_id, call_date="2026-12-05", confirmer=always_yes,
                         applied_by="eval")
            before = _en(app)
            out = run(engine, RECORD_SYSTEM, record_user(notes, call_id), tb, tracer, s)
            new = [d for d in ledger.load(s.log_path) if d.id in tb.decisions_written]
            fails = check_record(case["expect"], new, before, _en(app))
        else:
            out = run(engine, ASK_SYSTEM, case["question"], Toolbox(s, read_only=True), tracer, s)
            fails = check_ask(case["expect"], out)
        if out.startswith(("ERROR", "STOPPED")):
            fails.insert(0, out[:200])
        summary = json.loads(tracer.path.read_text().splitlines()[-1])
        return {"id": case["id"], "source": case.get("source", ""), "pass": not fails, "fails": fails, "seconds": round(time.monotonic() - t0, 1),
                "tokens": summary["prompt_tokens"] + summary["completion_tokens"],
                "model_calls": summary["model_calls"], "trace": summary["trace"], "output": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["raw", "fw", "adk"], default="fw")
    ap.add_argument("--model", default=None)
    ap.add_argument("--only", default=None, help="comma-separated case id prefixes")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    cases = yaml.safe_load((ROOT / "evals/cases.yaml").read_text(encoding="utf-8"))
    if a.only:
        cases = [c for c in cases if any(c["id"].startswith(p) for p in a.only.split(","))]
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(lambda c: run_case(c, a.engine, a.model), cases))

    model = a.model or load_settings().model
    print(f"\nengine={a.engine} model={model}\n")
    for r in results:
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['id']:<40} {r['seconds']:>6}s {r['tokens']:>7} tok")
        for f in r["fails"]:
            print(f"        - {f}")
    n = sum(r["pass"] for r in results)
    secs = [r["seconds"] for r in results]
    toks = [r["tokens"] for r in results]
    print(f"\n{n}/{len(results)} passed  |  avg {sum(secs)/len(secs):.1f}s, avg {sum(toks)/len(toks):.0f} tokens per case")
    out = ROOT / "evals/results" / f"{datetime.now():%Y%m%d-%H%M%S}-{a.engine}-{model.replace('/', '_')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"engine": a.engine, "model": model, "passed": n, "total": len(results),
                               "results": results}, indent=2, ensure_ascii=False))
    print(f"results: {out.relative_to(ROOT)}")
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
