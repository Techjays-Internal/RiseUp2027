"""Hand labels for the reply-quality judge: `label-replies` records a human's pass/fail per criterion for
real run replies; `judge-agreement` runs the judge on the same frozen inputs and measures how often it agrees."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from support_resolver.config import load_settings
from support_resolver.evals import run_evals as _runner
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION, build_input, judge_reply
from support_resolver.evals.transcript import tool_calls

REPO_ROOT = Path(__file__).resolve().parents[2]
LABELS_DIR = REPO_ROOT / "evals" / "labels"
RESULTS_DIR = REPO_ROOT / "evals" / "results"


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Agreement beyond chance between two raters; None when chance agreement is already 1 (no spread)."""
    n = len(a)
    if n == 0 or n != len(b):
        return None
    observed = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    expected = pa * pb + (1 - pa) * (1 - pb)
    if expected >= 1:
        return None
    return (observed - expected) / (1 - expected)


def _segment_paths(run_dir: Path, run_id: str) -> list[Path]:
    """The run's trace segments in order: `<id>.jsonl`, `<id>-resume.jsonl`, `<id>-resume-2.jsonl`, ..."""
    paths = [run_dir / f"{run_id}.jsonl", run_dir / f"{run_id}-resume.jsonl"]
    paths += [run_dir / f"{run_id}-resume-{n}.jsonl" for n in range(2, 10)]
    return [p for p in paths if p.exists()]


def _run_end_events(paths: list[Path]) -> list[dict]:
    events = []
    for path in paths:
        for line in path.read_text().splitlines():
            if line.strip() and json.loads(line).get("type") == "run_end":
                events.append(json.loads(line))
    return events


def _load_case(cases_dir: Path, case_id: str) -> dict | None:
    for path in Path(cases_dir).glob("*.json"):
        case = json.loads(path.read_text())
        if case.get("id") == case_id:
            return case
    return None


def case_runs(run_dir: Path, cases_dir: Path, only: str | None = None) -> list[dict]:
    """Every case run in `run_dir` that has a reply: its run id, case id and the frozen judge input."""
    summary = json.loads((Path(run_dir) / "summary.json").read_text())
    runs = []
    for result in summary.get("cases", []):
        if only and only not in result["case_id"]:
            continue
        case = _load_case(cases_dir, result["case_id"])
        paths = _segment_paths(Path(run_dir), result["run_id"])
        ends = _run_end_events(paths)
        if case is None or not ends:
            continue
        replies = [a["message"] for a in ends[-1].get("actions", []) if a.get("type") == "reply"]
        if not replies:
            continue
        actions = [a for e in ends for a in e.get("actions", [])]
        runs.append({"run_id": result["run_id"], "case_id": result["case_id"], "reply": replies[-1],
                     "input": build_input(case, tool_calls(paths), actions, replies[-1])})
    return runs


def label_runs(run_dir: Path, labels_dir: Path, cases_dir: Path, only: str | None = None) -> int:
    """Ask for labels on every unlabelled run with a reply; `q` stops. Returns how many files were saved."""
    labels_dir = Path(labels_dir)
    saved = 0
    for run in case_runs(run_dir, cases_dir, only):
        target = labels_dir / f"{run['run_id']}.json"
        if target.exists():
            continue
        print(f"\n===== {run['run_id']} =====\n{run['input']}\n")
        labels: dict[str, bool] = {}
        for criterion in CRITERIA:
            while True:
                answer = input(f"{criterion}? [y/n/q] ").strip().lower()
                if answer in ("y", "n", "q"):
                    break
            if answer == "q":
                return saved
            labels[criterion] = answer == "y"
        note = input("note (optional): ").strip()
        labels_dir.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(
            {"run_id": run["run_id"], "case_id": run["case_id"], "input": run["input"], "reply": run["reply"],
             "labels": labels, "note": note, "labelled_at": datetime.now().isoformat(timespec="seconds")},
            indent=2) + "\n")
        saved += 1
    return saved


def label_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="label-replies", description="Hand-label replies from an eval run.")
    parser.add_argument("run_dir", type=Path, help="a runs/evals/<run_id> directory")
    parser.add_argument("--only", help="only cases whose id contains this")
    parser.add_argument("--labels-dir", type=Path, default=LABELS_DIR)
    parser.add_argument("--cases", type=Path, default=_runner.CASES_DIR, help="directory of case files")
    args = parser.parse_args(argv)
    saved = label_runs(args.run_dir, args.labels_dir, args.cases, args.only)
    print(f"\nSaved {saved} label file(s) in {args.labels_dir}.")
    return 0


def _scores(per: dict) -> tuple[dict, dict]:
    """Per-criterion and overall agreement for {criterion: {"human": [...], "judge": [...]}}."""
    per_criterion = {}
    for c, v in per.items():
        n, agree = len(v["human"]), sum(h == j for h, j in zip(v["human"], v["judge"]))
        per_criterion[c] = {"agree": agree, "n": n, "pct": round(agree / n, 4) if n else None,
                            "kappa": cohen_kappa(v["human"], v["judge"]), "human_fails": v["human"].count(False)}
    total_n = sum(v["n"] for v in per_criterion.values())
    total_agree = sum(v["agree"] for v in per_criterion.values())
    all_human = [x for v in per.values() for x in v["human"]]
    all_judge = [x for v in per.values() for x in v["judge"]]
    overall = {"agree": total_agree, "n": total_n, "pct": round(total_agree / total_n, 4) if total_n else None,
               "kappa": cohen_kappa(all_human, all_judge), "human_fails": all_human.count(False)}
    return per_criterion, overall


def agreement_report(labels_dir: Path, settings, judge=None) -> dict:
    """Judge every label file's frozen input and compare with the human labels. A file whose judge call
    errors is listed under `judge_errors` and left out of every count.

    The blind labels (`labels`) are never edited. A label file may also carry `adjudicated`: per-criterion
    overrides recorded after a human re-checked a disagreement against the trace, with `adjudication_note`.
    Those are scored separately under `adjudicated`, so both numbers stay visible."""
    judge = judge or judge_reply
    per = {c: {"human": [], "judge": []} for c in CRITERIA}
    per_adj = {c: {"human": [], "judge": []} for c in CRITERIA}
    disagreements, judge_errors, files, changed = [], [], 0, 0
    for path in sorted(Path(labels_dir).glob("*.json")):
        label = json.loads(path.read_text())
        files += 1
        try:
            result = judge(label["input"], settings)
            error, verdicts = result.error, result.verdicts
        except Exception as exc:  # noqa: BLE001 - reported, not a crash
            error, verdicts = f"{type(exc).__name__}: {exc}", None
        if verdicts is None:
            judge_errors.append({"run_id": label["run_id"], "error": error or "no verdicts"})
            continue
        overrides = label.get("adjudicated") or {}
        changed += sum(c in overrides and bool(overrides[c]) != bool(label["labels"][c]) for c in CRITERIA)
        for c in CRITERIA:
            human, said = bool(label["labels"][c]), bool(verdicts[c]["pass"])
            adjudicated = bool(overrides.get(c, human))
            per[c]["human"].append(human)
            per[c]["judge"].append(said)
            per_adj[c]["human"].append(adjudicated)
            per_adj[c]["judge"].append(said)
            if human != said:
                entry = {"run_id": label["run_id"], "criterion": c, "human": human, "judge": said,
                         "reason": verdicts[c]["reason"]}
                if adjudicated != human:
                    entry["adjudicated"] = adjudicated
                disagreements.append(entry)
    per_criterion, overall = _scores(per)
    adj_per_criterion, adj_overall = _scores(per_adj)
    return {"rubric_version": RUBRIC_VERSION, "judge_model": settings.judge_model, "label_files": files,
            "per_criterion": per_criterion, "overall": overall,
            "adjudicated": {"changed_labels": changed, "per_criterion": adj_per_criterion, "overall": adj_overall},
            "disagreements": disagreements, "judge_errors": judge_errors}


def _line(name: str, v: dict) -> str:
    pct = f"{v['pct'] * 100:.0f}%" if v["pct"] is not None else "n/a"
    kappa = f"{v['kappa']:.2f}" if v["kappa"] is not None else "n/a"
    return f"{name:<10} agree {v['agree']}/{v['n']} ({pct})  kappa {kappa}  human fails {v['human_fails']}"


def agreement_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="judge-agreement", description="Measure the judge against hand labels.")
    parser.add_argument("--labels-dir", type=Path, default=LABELS_DIR)
    parser.add_argument("--out", type=Path, help="default evals/results/judge-agreement-<rubric_version>.json")
    args = parser.parse_args(argv)
    if not list(args.labels_dir.glob("*.json")):
        print(f"Error: no label files in {args.labels_dir}.")
        return 1
    settings = load_settings()
    report = agreement_report(args.labels_dir, settings)
    print(f"Rubric {report['rubric_version']}, judge model {report['judge_model']}, "
          f"{report['label_files']} label file(s)")
    for c, v in report["per_criterion"].items():
        print(_line(c, v))
    print(_line("overall", report["overall"]))
    adj = report["adjudicated"]
    if adj["changed_labels"]:
        print(f"After adjudication ({adj['changed_labels']} label(s) changed after re-checking the trace):")
        for c, v in adj["per_criterion"].items():
            print(_line(c, v))
        print(_line("overall", adj["overall"]))
    for d in report["disagreements"]:
        print(f"  disagree {d['run_id']} {d['criterion']}: human {'pass' if d['human'] else 'fail'}, "
              f"judge {'pass' if d['judge'] else 'fail'}"
              f"{', adjudicated ' + ('pass' if d['adjudicated'] else 'fail') if 'adjudicated' in d else ''}"
              f" ({d['reason']})")
    for e in report["judge_errors"]:
        print(f"  judge error {e['run_id']}: {e['error']} (left out of the counts)")
    out = args.out or RESULTS_DIR / f"judge-agreement-{report['rubric_version']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Wrote {out}")
    return 0
