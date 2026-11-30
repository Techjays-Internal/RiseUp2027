"""Run one case with one engine; write trace.jsonl, result.json and report.md to runs/<run_id>/."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .config import CASES_DIR, RUNS_DIR, Settings
from .data import load_case
from .report import render_report
from .tools import Workspace
from .trace import Tracer

ENGINES = ("graph", "raw", "rules")


def resolve_case(case: str) -> Path:
    p = Path(case)
    if p.is_dir():
        return p
    if (CASES_DIR / case).is_dir():
        return CASES_DIR / case
    raise SystemExit(f"Case not found: {case}. Use a name from data/cases/ (e.g. case_00) or a folder path.")


def run_case(case: str, engine: str = "graph", model: str | None = None, max_steps: int | None = None, quiet: bool = False, settings: Settings | None = None, disable_tools: list[str] | None = None, on_event=None) -> dict:
    settings = settings or Settings()
    model = model or settings.model
    max_steps = max_steps or settings.max_steps
    case_dir = resolve_case(case)
    data = load_case(case_dir)
    ws = Workspace(data)
    ws.disabled_tools = set(disable_tools or [])
    run_id = f"{datetime.now():%Y%m%d-%H%M%S-%f}"[:-3] + f"_{data.name}_{engine}"
    run_dir = RUNS_DIR / run_id
    tracer = Tracer(run_dir, quiet=quiet, on_event=on_event)
    tracer.run_start(engine=engine, case=data.name, model=model if engine != "rules" else "none", max_steps=max_steps, base_url=settings.base_url, disabled_tools=sorted(ws.disabled_tools))

    final, stop_reason, error = "", "error", None
    try:
        if engine == "graph":
            from .engines.graph import run_graph
            final, stop_reason = run_graph(ws, tracer, settings, model, max_steps)
        elif engine == "raw":
            from .engines.raw_loop import run_raw
            final, stop_reason = run_raw(ws, tracer, settings, model, max_steps)
        elif engine == "rules":
            from .engines.rules import run_rules
            final, stop_reason = run_rules(ws, tracer)
        else:
            raise SystemExit(f"Unknown engine {engine}; choose from {ENGINES}")
    except Exception as e:  # keep the partial trace and report
        error = f"{type(e).__name__}: {e}"
        tracer.note("error", error)

    summary = ws.summary()
    totals = tracer.run_end(stop_reason, summary=summary, open_rows=ws.open_rows())
    result = {
        "run_id": run_id,
        "case": data.name,
        "engine": engine,
        "model": model if engine != "rules" else "none",
        "stop_reason": stop_reason,
        "error": error,
        "final_message": final,
        "summary": summary,
        "decisions": {k: v.model_dump() for k, v in sorted(ws.decisions.items())},
        "open_rows": ws.open_rows(),
        "emails": {g: d.model_dump() for g, d in sorted(ws.drafts.items())},
        "metrics": totals,
        "trace": str(tracer.path.relative_to(RUNS_DIR.parent)),
    }
    (run_dir / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n")
    (run_dir / "report.md").write_text(render_report(data, ws, result))
    result["run_dir"] = str(run_dir)
    return result
