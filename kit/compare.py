"""Compare two runs of the same SOW and show where they disagree.

Extraction is the part that varies between runs; sizing is exact. Run the kit
twice and compare before committing to a number:

    python -m kit.compare runs/run-a runs/run-b
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

THRESHOLD_PW = 4.0  # a role differing by more than this many person-weeks needs a look


def _plan(d: Path) -> dict:
    return json.loads((Path(d) / "staffing_plan.json").read_text(encoding="utf-8"))


def _facts(d: Path) -> dict:
    return json.loads((Path(d) / "facts.json").read_text(encoding="utf-8"))


def compare(a: Path, b: Path) -> str:
    pa, pb, fa, fb = _plan(a), _plan(b), _facts(a), _facts(b)
    ra = {r["role_family"]: r for r in pa["roles"]}
    rb = {r["role_family"]: r for r in pb["roles"]}
    L = [f"# Run comparison: {Path(a).name} vs {Path(b).name}", "",
         f"Total: {pa['total_person_weeks']:g} vs {pb['total_person_weeks']:g} person-weeks"
         + (f" (SOW estimate {pa['budget_person_weeks']:g})" if pa.get("budget_person_weeks") else ""), "",
         "| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |", "|---|---|---|---|---|---|---|"]
    unstable = 0
    for role in sorted(set(ra) | set(rb)):
        x, y = ra.get(role), rb.get(role)
        xa = x["person_weeks"] if x else 0
        yb = y["person_weeks"] if y else 0
        ph = lambda r: ",".join(l["phase"] for l in r["loads"]) if r else "not staffed"  # noqa: E731
        flag = ""
        if not x or not y:
            flag = "**yes: staffed in one run only**"
        elif abs(xa - yb) > THRESHOLD_PW or ph(x) != ph(y):
            flag = "**yes**"
        unstable += bool(flag)
        L.append(f"| {role} | {xa:g} | {yb:g} | {yb - xa:+g} | {ph(x)} | {ph(y)} | {flag} |")
    L += ["", f"{unstable} role(s) differ by more than {THRESHOLD_PW:g} person-weeks or in phases.", ""]
    def _ws(facts):
        out: dict[str, list] = {}
        for w in facts["workstreams"]:
            out.setdefault(w["role_family"], []).append((w["title"], w["complexity"], ",".join(w["phases"])))
        return out
    wa, wb = _ws(fa), _ws(fb)
    L.append("Why they differ (workstreams as each run read the SOW):")
    L.append("")
    for role in sorted(set(ra) | set(rb)):
        if role in ("delivery_manager", "tech_lead"):
            continue
        sa, sb = wa.get(role, []), wb.get(role, [])
        if sorted(s[1:] for s in sa) != sorted(s[1:] for s in sb):
            L.append(f"- **{role}**")
            L.append(f"  - A: " + ("; ".join(f"{t} ({c}, {p})" for t, c, p in sa) or "none"))
            L.append(f"  - B: " + ("; ".join(f"{t} ({c}, {p})" for t, c, p in sb) or "none"))
    L.append("")
    L.append("Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.")
    return "\n".join(L)


def _safe_console():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None):
    _safe_console()
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 2:
        print("usage: python -m kit.compare <run-a> <run-b>")
        return 2
    print(compare(Path(argv[0]), Path(argv[1])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
