"""Pass/fail eval over the meeting series.

  python -m evals.run          grade the current state/log.json
  python -m evals.run --run    reset, run the agent over every meeting in order, then grade
  python -m evals.run --run --langgraph    same, with the LangGraph version (tracker/graph_agent.py)
  python -m evals.run --run --limit 3        only the first 3 meetings (later cases will fail)
"""
import json
import re
import sys
import time
from pathlib import Path

from tracker import tools

ROOT = Path(__file__).resolve().parent.parent
CASES = json.loads((ROOT / "evals" / "cases.json").read_text())
AFTER = ROOT / "state" / "after"  # log snapshot after each meeting, written by --run


def matches(item: dict, m: dict) -> bool:
    words = set(re.findall(r"\w+", item["text"].lower()))
    return (all(w in words for w in m.get("words", []))
            and (not m.get("any") or any(w in words for w in m["any"]))
            and all(item.get(k) == m[k] for k in ("type", "owner", "due", "status", "meeting") if k in m))


FILLER = {"uh", "um", "er", "ah", "hmm", "like", "crosstalk", "inaudible"}


def norm(text: str) -> str:
    return " " + " ".join(w for w in re.findall(r"\w+", text.lower()) if w not in FILLER) + " "


def quotes_grounded(items: list[dict]) -> bool:
    """Every write carries a quote, and each quote really occurs in its meeting's transcript."""
    texts = {}
    for i in items:
        if not i.get("quote"):
            return False
        path = ROOT / "data" / "meetings" / i["meeting"]
        texts.setdefault(i["meeting"], norm(path.read_text(encoding="utf-8")) if path.exists() else "")
        if norm(i["quote"]) not in texts[i["meeting"]]:
            return False
    return True


def grade(case: dict, store: dict) -> bool:
    if after := case.get("after"):  # grade the log as it was right after that meeting
        snap = AFTER / f"{after}.json"
        if not snap.exists():
            return False
        store = json.loads(snap.read_text())
    items = store["items"]
    if case["check"] == "alerts":
        return sorted({a["meeting"] for a in store.get("alerts", [])}) == case["meetings"]
    if case["check"] == "quotes":
        return quotes_grounded(items)
    found = [i for i in items if matches(i, case["match"])]
    if case["check"] == "absent":
        return not found
    if case["check"] == "count":
        return len(found) == case["count"]
    if sm := case.get("supersedes_match"):  # check == "exists" with a link to the replaced item
        olds = {i["id"] for i in items if matches(i, sm)}
        found = [i for i in found if i.get("supersedes") in olds]
    return bool(found)


def main() -> int:
    run_stats = []
    if "--run" in sys.argv:
        # imported here so grading alone needs no gateway
        if "--langgraph" in sys.argv:
            from tracker.graph_agent import run
        else:
            from tracker.agent import run
        tools.STATE.unlink(missing_ok=True)
        AFTER.mkdir(parents=True, exist_ok=True)
        for old in AFTER.glob("*.json"):
            old.unlink()
        limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
        for meeting in sorted((ROOT / "data" / "meetings").glob("*.md"))[:limit]:
            run_stats.append({"meeting": meeting.name, **{k: v for k, v in run(str(meeting)).items() if k != "summary"}})
            (AFTER / f"{meeting.name}.json").write_text(json.dumps(tools.load()))
    store = tools.load()
    results = [{"id": c["id"], "desc": c["desc"], "pass": grade(c, store)} for c in CASES]
    for r in results:
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['id']}  {r['desc']}")
    passed = sum(r["pass"] for r in results)
    print(f"\n{passed}/{len(results)} passed")
    for s in run_stats:
        print(f"{s['meeting']}: {s['steps']} steps, {s['input_tokens']} in / {s['output_tokens']} out tokens, {s['latency_ms']} ms")
    out = ROOT / "evals" / "results"
    out.mkdir(exist_ok=True)
    (out / f"{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(
        json.dumps({"engine": "langgraph" if "--langgraph" in sys.argv else "loop", "passed": passed, "total": len(results), "results": results, "runs": run_stats}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
