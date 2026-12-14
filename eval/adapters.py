"""Read a run folder (pipeline or baseline) into one common shape for scoring."""
from __future__ import annotations

import json
from pathlib import Path


def _sc_text(sc: dict, stack_names: dict | None = None) -> str:
    """Text an interviewer sees for a scorecard, including the 'tests <stack>' tag the pack prints."""
    parts = []
    for c in sc.get("competencies", []):
        parts += [(stack_names or {}).get(s, "") for s in c.get("stack_ids", [])]
        a = c.get("anchors", {})
        parts += [c.get("name", ""), c.get("question", ""), a.get("one", ""), a.get("two", ""), a.get("three", ""), a.get("four", "")]
    parts += sc.get("red_flags", [])
    return " \n".join(parts)


def load_run(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    if (run_dir / "baseline.json").exists():
        return _load_baseline(run_dir)
    facts = json.loads((run_dir / "facts.json").read_text(encoding="utf-8"))
    plan = json.loads((run_dir / "staffing_plan.json").read_text(encoding="utf-8"))
    pack = json.loads((run_dir / "pack.json").read_text(encoding="utf-8"))
    log = json.loads((run_dir / "run_log.json").read_text(encoding="utf-8"))
    weeks = {p["id"]: int(p["weeks"].split("-")[1]) - int(p["weeks"].split("-")[0]) + 1 for p in plan["phases"]}
    roles = {}
    for r in plan["roles"]:
        roles[r["role_family"]] = {
            "active_phases": [l["phase"] for l in r["loads"] if l["fte"] > 0],
            "loads": {l["phase"]: l["fte"] for l in r["loads"]},
            "person_weeks": r["person_weeks"],
        }
    return {
        "kind": "pipeline",
        "status": plan["status"],
        "roles": roles,
        "phase_weeks": weeks,
        "claimed_total_pw": plan["total_person_weeks"],
        "claimed_variance_pct": plan["budget_variance_pct"],
        "scorecards": {sc["role_family"]: _sc_text(sc, {s["id"]: s["name"] for s in facts["stack"]}) for sc in pack["scorecards"]},
        "scorecards_raw": pack["scorecards"],
        "open_questions": " \n".join(f"{q['topic']} {q['question']}" for q in facts.get("open_questions", [])),
        "check_rounds": {"extract": log["summary"]["extract_rounds"], "write": log["summary"]["write_rounds"]},
        "cost_usd": log["summary"]["cost_usd"],
        "seconds": log["summary"]["seconds"],
        "pack_md": (run_dir / "team-sizing-pack.md").read_text(encoding="utf-8"),
    }


def _load_baseline(run_dir: Path) -> dict:
    b = json.loads((run_dir / "baseline.json").read_text(encoding="utf-8"))
    meta = json.loads((run_dir / "run_log.json").read_text(encoding="utf-8"))
    weeks = {p["id"]: int(p["end_week"]) - int(p["start_week"]) + 1 for p in b.get("phases", [])}
    roles = {}
    for r in b.get("roles", []):
        loads = {k: float(v) for k, v in (r.get("fte_by_phase") or {}).items() if float(v) > 0}
        roles[r["role_family"]] = {
            "active_phases": list(loads),
            "loads": loads,
            "person_weeks": float(r.get("person_weeks") or 0),
        }
    return {
        "kind": "baseline",
        "status": b.get("status", "ready"),
        "roles": roles,
        "phase_weeks": weeks,
        "claimed_total_pw": b.get("total_person_weeks"),
        "claimed_variance_pct": b.get("budget_variance_pct"),
        "scorecards": {sc["role_family"]: _sc_text(sc) for sc in b.get("scorecards", [])},
        "scorecards_raw": b.get("scorecards", []),
        "open_questions": " \n".join(str(q) for q in b.get("open_questions", [])),
        "check_rounds": None,
        "cost_usd": meta.get("cost_usd"),
        "seconds": meta.get("seconds"),
        "pack_md": json.dumps(b, indent=1),
    }
