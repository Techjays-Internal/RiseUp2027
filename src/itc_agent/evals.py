"""Golden-set eval: run every case, compare with answer.json, print pass/fail.

A case passes only if ALL checks pass:
  rows      every book row and every planted 2B row has the expected category (and link, where one applies)
  totals    the ITC numbers match (claim now, at risk, next period, not claimable, missing in books)
  emails    drafts go to exactly the suppliers that cost the client ITC, covering exactly their rows
  finished  the run ended normally (no step cap, no crash) with no row left open
"""

from __future__ import annotations

import json
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from rich.console import Console
from rich.table import Table

from .config import CASES_DIR, RESULTS_DIR, Settings
from .runner import run_case

console = Console(highlight=False)


def grade(result: dict, answer: dict) -> dict:
    wrong = []
    got = result["decisions"]
    for rid, exp in answer["rows"].items():
        d = got.get(rid)
        ok = d is not None and d["category"] == exp["category"] and (exp["linked_id"] is None or d.get("linked_id") == exp["linked_id"])
        if not ok:
            wrong.append({"row": rid, "expected": f"{exp['category']} {exp['linked_id'] or ''}".strip(), "got": f"{d['category']} {d.get('linked_id') or ''}".strip() if d else "none"})
    for rid, d in got.items():  # decisions on rows that should have been left alone (e.g. a paired 2B row marked missing)
        if rid not in answer["rows"]:
            wrong.append({"row": rid, "expected": "no decision", "got": d["category"]})
    totals_ok = all(abs(result["summary"].get(k, 0) - v) < 0.01 for k, v in answer["summary"].items())
    got_emails = {g: sorted(e["row_ids"]) for g, e in result["emails"].items()}
    emails_ok = got_emails == answer["emails"]
    finished = result["stop_reason"] == "completed" and not result["open_rows"] and not result["error"]
    checks = {"rows": not wrong, "totals": totals_ok, "emails": emails_ok, "finished": finished}
    n = len(answer["rows"])
    return {
        "case": answer["case"],
        "passed": all(checks.values()),
        "checks": checks,
        "row_accuracy": round(max(0, n - len(wrong)) / n, 3),
        "wrong_rows": wrong,
        "emails_expected": answer["emails"],
        "emails_got": got_emails,
        "tests": answer["tests"],
    }


def run_eval(engine: str = "graph", cases: list[str] | None = None, workers: int = 2, model: str | None = None, disable_tools: list[str] | None = None) -> dict:
    settings = Settings()
    model = model or settings.model
    names = cases or sorted(p.name for p in CASES_DIR.iterdir() if (p / "answer.json").exists())
    console.print(f"[bold]Eval[/bold] engine=[cyan]{engine}[/cyan] model=[magenta]{model if engine != 'rules' else 'none'}[/magenta] cases={len(names)} workers={workers}" + (f" [red]disabled tools: {', '.join(disable_tools)}[/red]" if disable_tools else ""))

    def one(name: str) -> dict:
        answer = json.loads((CASES_DIR / name / "answer.json").read_text())
        result = run_case(name, engine=engine, model=model, quiet=True, settings=settings, disable_tools=disable_tools)
        g = grade(result, answer)
        g["metrics"] = result["metrics"]
        g["run_dir"] = result["run_dir"]
        g["stop_reason"] = result["stop_reason"]
        mark = "[green]PASS[/green]" if g["passed"] else "[red]FAIL[/red]"
        console.print(f"  {mark} {name}  rows {g['row_accuracy']:.0%}  {result['metrics']['llm_calls']} calls  {result['metrics']['wall_ms'] / 1000:.1f}s")
        return g

    grades: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, workers if engine != "rules" else 1)) as ex:
        futures = {ex.submit(one, n): n for n in names}
        for f in as_completed(futures):
            try:
                grades.append(f.result())
            except Exception as e:  # one broken case must not hide the others
                grades.append({"case": futures[f], "passed": False, "checks": {}, "row_accuracy": 0.0, "wrong_rows": [], "error": f"{type(e).__name__}: {e}", "metrics": {}})
    grades.sort(key=lambda g: g["case"])

    table = Table(title=f"ITC agent eval: {engine}")
    for col in ("case", "result", "rows", "totals", "emails", "finished", "row acc.", "calls", "tokens", "secs"):
        table.add_column(col)
    yes = lambda b: "[green]✓[/green]" if b else "[red]✗[/red]"  # noqa: E731
    for g in grades:
        c, m = g.get("checks", {}), g.get("metrics", {})
        table.add_row(
            g["case"], "[green]PASS[/green]" if g["passed"] else "[red]FAIL[/red]",
            yes(c.get("rows")), yes(c.get("totals")), yes(c.get("emails")), yes(c.get("finished")),
            f"{g['row_accuracy']:.0%}", str(m.get("llm_calls", "")), f"{m.get('prompt_tokens', 0) + m.get('completion_tokens', 0):,}", f"{m.get('wall_ms', 0) / 1000:.1f}",
        )
    console.print(table)

    passed = sum(g["passed"] for g in grades)
    metrics = [g["metrics"] for g in grades if g.get("metrics")]
    overall = {
        "engine": engine,
        "model": model if engine != "rules" else "none",
        "disabled_tools": disable_tools or [],
        "when": datetime.now().isoformat(timespec="seconds"),
        "cases": len(grades),
        "passed": passed,
        "pass_rate": round(passed / len(grades), 3) if grades else 0,
        "row_accuracy": round(statistics.mean(g["row_accuracy"] for g in grades), 3) if grades else 0,
        "avg_llm_calls": round(statistics.mean(m["llm_calls"] for m in metrics), 1) if metrics else 0,
        "avg_tokens": round(statistics.mean(m["prompt_tokens"] + m["completion_tokens"] for m in metrics)) if metrics else 0,
        "avg_seconds": round(statistics.mean(m["wall_ms"] for m in metrics) / 1000, 1) if metrics else 0,
    }
    console.print(
        f"[bold]{passed}/{len(grades)} cases passed[/bold] · mean row accuracy {overall['row_accuracy']:.0%} · "
        f"avg {overall['avg_llm_calls']} model calls, {overall['avg_tokens']:,} tokens, {overall['avg_seconds']}s per case"
    )
    for g in grades:
        if not g["passed"]:
            why = g.get("error") or "; ".join(f"{w['row']}: expected {w['expected']}, got {w['got']}" for w in g["wrong_rows"][:4])
            if not g.get("error") and not g["checks"].get("emails"):
                why += f"{'; ' if why else ''}emails expected {list(g['emails_expected'])} got {list(g['emails_got'])}"
            console.print(f"  [red]{g['case']}[/red]: {why or g['checks']}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    label = f"{engine}" + (f"_{model.replace('/', '-')}" if engine != "rules" else "") + "".join(f"_no-{t}" for t in disable_tools or [])
    out = {"overall": overall, "cases": grades}
    (RESULTS_DIR / f"{stamp}_{label}.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    (RESULTS_DIR / f"latest_{label}.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out
