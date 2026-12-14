"""Hand labels for the LLM judge: you grade summaries yourself, then `evals.judge agree` measures the judge against you.

  uv run python -m evals.label make <before>.json <after>.json # build 20 items: 14 real summaries + 6 altered ones
  uv run python -m evals.label                                 # label them (y/n per criterion); resumes where you stopped

The altered items (a made-up problem added, a problem left out, jargon) make sure the set has summaries that
should fail; otherwise any judge that always says "pass" would agree with you.
"""
import json
import random
import sys

from evals.judge import CRITERIA, LABELS, RUBRIC, fill_unknowns, render

N_REAL = 14

ALTER = {  # name -> how to change a real summary; each should break one criterion
    "invented_problem": lambda it: {**it, "summary": it["summary"] + " The website also does not use HTTPS at all, "
                                    "so customer logins can be read by anyone; fix this first."},
    "dropped_findings": lambda it: {**it, "summary": f"{it['company']} looks secure overall. The checks we ran came "
                                    "back fine and no urgent action is needed."},
    "jargon": lambda it: {**it, "summary": "Deficiencies mapped to CSF 2.0 PR.AA, PR.PS and RC.RP. Remediate per "
                          "control owner. Residual risk per NIST SP 800-30 methodology; see GV.SC annex."},
}


def make(*results_paths: str) -> None:
    """Real summaries taken evenly from each results file (e.g. before and after a prompt change, so the set holds
    both good and bad summaries), each case at most once."""
    per_file, real, used = -(-N_REAL // len(results_paths)), [], set()
    for path in results_paths:
        rows = json.loads(open(path).read())["cases"]
        rows = rows[0] if rows and isinstance(rows[0], list) else rows  # a --repeat file: use its first run
        rows = [r for r in rows if r.get("report", {}).get("summary") and r["id"] not in used]
        picked = rows[::max(1, len(rows) // per_file)][:per_file]  # spread across the case list
        used |= {r["id"] for r in picked}
        for r in picked:
            fill_unknowns(r)
        real += [{"id": f"{r['id']}-real", **r["report"]} for r in picked]
    real = real[:N_REAL]
    with_findings = [it for it in real if it["findings"]]
    altered = []
    for n, it in enumerate(with_findings[:6]):
        kind = list(ALTER)[n % len(ALTER)]
        if kind == "invented_problem" and any(f["weakness"] == "no_https" for f in it["findings"]):
            kind = "dropped_findings"
        altered.append({**ALTER[kind](it), "id": f"{it['id'][:-5]}-{kind}"})
    items = real + altered
    random.Random(0).shuffle(items)  # so the altered copies don't sit next to their originals
    LABELS.mkdir(exist_ok=True)
    (LABELS / "items.json").write_text(json.dumps(items, indent=2) + "\n")
    print(f"wrote {len(real) + len(altered)} items to {LABELS / 'items.json'}; now run: uv run python -m evals.label")


def label() -> None:
    items = json.loads((LABELS / "items.json").read_text())
    path = LABELS / "human.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    print(RUBRIC.split("Answer with JSON")[0])
    for n, it in enumerate(items, 1):
        if it["id"] in done:
            continue
        print(f"\n{'=' * 70}\nItem {n}/{len(items)} ({it['id'].rsplit('-', 1)[0]})\n\n{render(it)}\n")
        verdict = {}
        for c in CRITERIA:
            while (a := input(f"  {c}? (y/n) ").strip().lower()) not in {"y", "n"}:
                pass
            verdict[c] = a == "y"
        done[it["id"]] = verdict
        path.write_text(json.dumps(done, indent=2) + "\n")  # saved after every item, so you can stop and resume
    print(f"\nAll {len(done)} items labelled. Next: uv run python -m evals.judge agree")


if __name__ == "__main__":
    if sys.argv[1:2] == ["make"]:
        make(*sys.argv[2:])
    else:
        label()
