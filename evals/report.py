"""Build evals/REPORT.md from committed result files, so every number in it can be traced to a run.

  uv run python evals/report.py            # reads evals/report_runs.yaml, writes evals/REPORT.md

report_runs.yaml names the runs worth reporting (label -> results file). Judge calibration uses the newest
calibration file per judge model; judge results use `<run>-judged-<model>.json` next to each run.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.checks import failure_category, wilson  # noqa: E402

RESULTS = ROOT / "evals/results"


def _is_gateway(r: dict) -> bool:
    return any(failure_category(f) == "run error" for f in r["fails"])


def run_stats(data: dict) -> dict:
    res = data["results"]
    k, n = sum(r["pass"] for r in res), len(res)
    gateway = [r for r in res if not r["pass"] and _is_gateway(r)]
    ok = [r for r in res if not _is_gateway(r)] or res
    fails = Counter(failure_category(f) for r in res if not r["pass"] and not _is_gateway(r) for f in r["fails"])
    by_case: dict = {}
    for r in res:
        if not _is_gateway(r):  # a gateway timeout says nothing about the agent being flaky
            by_case.setdefault(r["id"], []).append(r["pass"])
    return {
        "passed": k, "total": n, "ci95": list(wilson(k, n)),
        "agent_failures": sum(not r["pass"] for r in res) - len(gateway), "gateway_failures": len(gateway),
        "avg_s": round(sum(r["seconds"] for r in ok) / len(ok), 1),
        "avg_tokens": round(sum(r["tokens"] for r in ok) / len(ok)),
        "avg_cost": round(sum(r.get("cost_usd", 0) for r in ok) / len(ok), 4),
        "failures": dict(sorted(fails.items())),
        "flaky": sorted(cid for cid, v in by_case.items() if len(v) > 1 and any(v) and not all(v)),
        "failed_cases": sorted({r["id"] for r in res if not r["pass"] and not _is_gateway(r)}),
        "repeat": data.get("repeat", 1), "model": data.get("model"), "engine": data.get("engine"),
    }


def compare(before: dict, after: dict) -> dict:
    """Per case: failed in some agent run before and in none after = fixed; the reverse = regressed.
    Gateway timeouts are ignored on both sides."""
    def failing(data):
        return {r["id"] for r in data["results"] if not r["pass"] and not _is_gateway(r)}
    ids = {r["id"] for r in after["results"]}
    b, a = failing(before), failing(after)
    return {"fixed": sorted((b - a) & ids), "regressed": sorted(a - b)}


def failing_traces(data: dict) -> list[tuple[str, int, Path]]:
    """(case, run, trace path) for agent failures whose trace still exists. runs/ is git-ignored, so the report
    copies these next to it: the failure analysis must be checkable from the submission."""
    out = []
    for r in data["results"]:
        t = Path(r.get("trace") or "")
        if not r["pass"] and not _is_gateway(r) and t.is_file():
            out.append((r["id"], r.get("run", 1), t))
    return out


def _pct(ci) -> str:
    return f"{ci[0]:.1%}–{ci[1]:.1%}"


def render(cases: list[dict], runs: dict, calibrations: dict, judged: dict, compare_pairs=None) -> str:
    out = [f"# Eval report\n\nGenerated {datetime.now():%Y-%m-%d %H:%M} by `uv run python evals/report.py` from the "
           "result files linked below. Nothing here is typed by hand.\n"]

    cats = sorted({c["category"] for c in cases})
    out.append(f"## Golden set\n\n{len(cases)} cases in `evals/cases.yaml` "
               f"({sum(c.get('smoke', False) for c in cases)} marked `smoke`: one per category).\n")
    out.append("| Category | dev | held-out | total |\n|---|---|---|---|")
    for cat in cats:
        d = sum(c["category"] == cat and c["split"] == "dev" for c in cases)
        h = sum(c["category"] == cat and c["split"] == "heldout" for c in cases)
        out.append(f"| {cat} | {d} | {h} | {d + h} |")

    out.append("\n## Runs\n\nGateway failures are SubAPI timeouts after 3 retries; they are counted in Pass but left out "
               "of the averages and the failure categories.\n")
    out.append("| Run | Model | Pass | 95% CI | Agent failures | Gateway failures | Avg latency | Avg tokens "
               "| Avg cost | Flaky cases | Results file |\n|---|---|---|---|---|---|---|---|---|---|---|")
    stats = {}
    for label, (fname, data) in runs.items():
        s = stats[label] = run_stats(data)
        out.append(f"| {label} | {s['model']} ×{s['repeat']} | {s['passed']}/{s['total']} | {_pct(s['ci95'])} | "
                   f"{s['agent_failures']} | {s['gateway_failures']} | {s['avg_s']} s | {s['avg_tokens'] / 1000:.1f}k | "
                   f"${s['avg_cost']:.4f} | {', '.join(s['flaky']) or '—'} | [`{fname}`](results/{fname}) |")

    out.append("\n## Failures by category (agent failures only)\n")
    out.append("| Run | Failure categories | Failing cases |\n|---|---|---|")
    for label, s in stats.items():
        f = ", ".join(f"{k} {v}" for k, v in s["failures"].items()) or "none"
        out.append(f"| {label} | {f} | {', '.join(s['failed_cases']) or '—'} |")
    out.append("\nRoot causes (from reading each failing trace) and the fixes: DECISIONS.md, 2026-12-17.")
    for pair in compare_pairs or []:
        b_label, a_label = pair
        c = compare(runs[b_label][1], runs[a_label][1])
        out.append(f"\n**{b_label} → {a_label}:** failed before, passed every run after: "
                   f"{', '.join(c['fixed']) or 'none'}; newly failing after: {', '.join(c['regressed']) or 'none'}. "
                   "(Passing after is not proof a fix caused it: read the root causes in DECISIONS.md.)")

    if calibrations:
        out.append("\n## Judge calibration\n\nAgreement with the hand labels in `evals/judge_labels.yaml`. A false "
                   "pass (judge passes what a person failed) is the costly mistake.\n")
        out.append("| Judge model | Agreement | False passes |\n|---|---|---|")
        for m, a in calibrations.items():
            out.append(f"| {m} | {a['agree']}/{a['n']} | {a['false_pass']} |")
    if judged:
        out.append("\n## Judge results (quality, separate from pass/fail)\n")
        out.append("| Run | Reasons faithful | Answers faithful |\n|---|---|---|")
        for label, j in judged.items():
            r, a = j.get("reason", [0, 0]), j.get("answer", [0, 0])
            out.append(f"| {label} | {r[0]}/{r[1]} | {a[0]}/{a[1]} |")
    return "\n".join(out) + "\n"


def main() -> int:
    import yaml
    cases = yaml.safe_load((ROOT / "evals/cases.yaml").read_text(encoding="utf-8"))
    manifest = yaml.safe_load((ROOT / "evals/report_runs.yaml").read_text(encoding="utf-8"))
    runs, judged = {}, {}
    for label, fname in manifest["runs"].items():
        runs[label] = (fname, json.loads((RESULTS / fname).read_text(encoding="utf-8")))
        j = RESULTS / fname.replace(".json", f"-judged-{manifest.get('judge', 'claude/opus').replace('/', '_')}.json")
        if j.exists():
            judged[label] = json.loads(j.read_text(encoding="utf-8"))["by_kind"]
    calibrations = {}
    for f in sorted(RESULTS.glob("*-judge-calibration-*.json")):  # newest last, so it wins
        d = json.loads(f.read_text(encoding="utf-8"))
        calibrations[d["model"]] = d["agreement"]
    import shutil
    traces_dir = ROOT / "evals/failing_traces"
    traces_dir.mkdir(exist_ok=True)
    copied = []
    for label, (_, data) in runs.items():
        for cid, run, t in failing_traces(data):
            shutil.copy(t, traces_dir / t.name)
            copied.append((label, cid, run, t.name))
    pairs = manifest.get("compare", [])
    md = render(cases, runs, calibrations, judged, pairs)
    if copied:
        md += ("\n## Traces of every agent failure\n\nCopied from the git-ignored `runs/` so each root cause above can "
               "be checked step by step.\n\n| Run | Case | Repeat | Trace |\n|---|---|---|---|\n")
        md += "".join(f"| {lab} | {cid} | {run} | [`{n}`](failing_traces/{n}) |\n" for lab, cid, run, n in copied)
    (ROOT / "evals/REPORT.md").write_text(md, encoding="utf-8")
    print("wrote evals/REPORT.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
