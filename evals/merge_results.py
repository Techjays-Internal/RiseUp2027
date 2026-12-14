r"""Merge eval results files that were run in parallel processes into one file.

  # two halves of one run (--case lists split across processes)
  .venv\Scripts\python -m evals.merge_results out.json part1.json part2.json
  # independent full runs of the same agent -> one file with repeats (ids get #1, #2, ...)
  .venv\Scripts\python -m evals.merge_results out.json runA.json runB.json --as-repeats
  # cases that never ran (a usage limit returned 429): re-run them, then put them back by id
  .venv\Scripts\python -m evals.merge_results merged.json rerun.json --fill [--as-run 3]

Each process uses its own temporary database, so parallel runs cannot affect each other.
The summary (and the consistency report for repeats) is recomputed from the merged results.
"""
import argparse
import json
import sys
from pathlib import Path

from evals.run_evals import consistency, summarize


def merge(out: str, files: list[str], as_repeats: bool = False) -> dict:
    parts = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
    results = []
    for k, data in enumerate(parts, 1):
        for r in data["results"]:
            if as_repeats:
                r = {**r, "id": f"{r['id'].split('#')[0]}#{k}"}
            results.append(r)
    ids = [r["id"] for r in results]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate case ids: use --as-repeats for independent runs of the same cases")
    head = parts[0]
    merged = {k: v for k, v in head.items() if k not in ("summary", "results")}
    merged.update({"repeat": len(parts) if as_repeats else head.get("repeat", 1),
                   "merged_from": [Path(f).name for f in files], "results": results})
    summ = summarize(results)
    if merged["repeat"] > 1:
        summ["consistency"] = consistency(results)
    merged["summary"] = summ
    Path(out).write_text(json.dumps(merged, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    return summ


def fill(target: str, patch: str, as_run: int | None = None) -> dict:
    """Replace results in `target` with the re-run ones from `patch` (matched by id), e.g. case-runs
    that never ran because a usage limit returned 429. `as_run` renames patch ids to '<id>#<as_run>'.
    Every replaced id is recorded in "filled", so the file shows what was re-run."""
    data = json.loads(Path(target).read_text(encoding="utf-8"))
    new = json.loads(Path(patch).read_text(encoding="utf-8"))["results"]
    if as_run is not None:
        new = [{**r, "id": f"{r['id'].split('#')[0]}#{as_run}"} for r in new]
    by_id = {r["id"]: r for r in new}
    missing = set(by_id) - {r["id"] for r in data["results"]}
    if missing:
        raise SystemExit(f"not in {target}: {sorted(missing)}")
    data["results"] = [by_id.get(r["id"], r) for r in data["results"]]
    data.setdefault("filled", []).extend({"id": i, "from": Path(patch).name} for i in sorted(by_id))
    summ = summarize(data["results"])
    if data.get("repeat", 1) > 1:
        summ["consistency"] = consistency(data["results"])
    data["summary"] = summ
    Path(target).write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    return summ


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Merge parallel eval results files")
    p.add_argument("out")
    p.add_argument("files", nargs="+")
    p.add_argument("--as-repeats", action="store_true")
    p.add_argument("--fill", action="store_true", help="OUT exists: replace its results with the FILES' (by id)")
    p.add_argument("--as-run", type=int, help="with --fill: give the patch results the id suffix #N")
    a = p.parse_args(argv)
    if a.fill:
        for f in a.files:
            s = fill(a.out, f, a.as_run)
        print(f"{a.out}: {s['passed']}/{s['cases']} passed after filling")
        return 0
    s = merge(a.out, a.files, a.as_repeats)
    print(f"{a.out}: {s['passed']}/{s['cases']} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
