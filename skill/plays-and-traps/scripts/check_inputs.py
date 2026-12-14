#!/usr/bin/env python3
"""Check plays-and-traps inputs. Reports problems; never fixes them.
Usage: python3 check_inputs.py projects.csv records.csv
"""
import csv, re, sys
from datetime import date

PROJECT_FIELDS = ["project_id", "project_name", "domain", "team_size", "product_ba_count", "dev_count",
                  "qa_count", "dm_arch_count", "client_participants", "planned_start", "planned_golive",
                  "actual_golive", "closure_date", "planned_budget_k", "actual_budget_k",
                  "change_requests_logged", "uat_defects", "prod_defects_escaped", "client_csat_5pt"]
RECORD_FIELDS = ["record_id", "project_id", "date", "phase", "forum", "speaker_group", "record_type", "text"]
PHASES = {"Discovery", "Design", "Build", "Test", "UAT", "Release", "Post Go-Live", "Hypercare"}  # Hypercare: older name for Post Go-Live
FORUMS = {"Backlog refinement", "Sprint retro", "QA defect triage", "Architecture review", "Client steering",
          "Client email", "Weekly status report", "Incident review"}
GROUPS = {"Product & BA", "Dev", "QA", "Delivery Manager/Architect", "Client"}
TYPES = {"Best practice", "Appreciation", "Lesson learnt", "Risk/issue", "Decision"}
ROLE_COLS = {"product_ba_count": "Product & BA", "dev_count": "Dev", "qa_count": "QA",
             "dm_arch_count": "Delivery Manager/Architect"}


def iso(v):
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def main(pfile, rfile):
    out = []
    with open(pfile, newline="", encoding="utf-8") as f:
        prows = list(csv.DictReader(f))
        pheader = list(prows[0].keys()) if prows else []
    with open(rfile, newline="", encoding="utf-8") as f:
        rrows = list(csv.DictReader(f))
        rheader = list(rrows[0].keys()) if rrows else []

    for name, have, want in (("projects", pheader, PROJECT_FIELDS), ("records", rheader, RECORD_FIELDS)):
        missing = [c for c in want if c not in have]
        if missing:
            out.append(f"MISSING COLUMN in {name}: {', '.join(missing)}")

    pids = set()
    pooled = {}
    for r in prows:
        pid = r.get("project_id", "")
        pids.add(pid)
        for c in PROJECT_FIELDS:
            if c in r and not (r[c] or "").strip():
                out.append(f"BLANK projects row {pid}: {c}")
        for c in ("planned_start", "planned_golive", "actual_golive", "closure_date"):
            v = (r.get(c) or "").strip()
            if v and not iso(v):
                out.append(f"DATE NOT YYYY-MM-DD projects row {pid}: {c}='{v}'")
        try:
            roles = sum(int(r[c]) for c in ROLE_COLS)
            if roles != int(r["team_size"]):
                out.append(f"CONFLICT projects row {pid}: role counts add to {roles}, team_size is {r['team_size']}")
            small = [c for c in ROLE_COLS if int(r[c]) < 3]
            if small:
                out.append(f"PRIVACY projects row {pid}: {len(small)} role groups under 3 people. Within this project, report only 'Internal team' and 'Client'")
            for c in ROLE_COLS:
                pooled[c] = pooled.get(c, 0) + int(r[c])
        except (KeyError, ValueError):
            out.append(f"CANNOT CHECK ROSTER projects row {pid}: a role count or team_size is blank or not a number")

    for c, g in ROLE_COLS.items():
        if c in pooled:
            ok = "may be named" if pooled[c] >= 3 else "DO NOT NAME (under 3 people even pooled)"
            out.append(f"PRIVACY pooled across projects: {g} = {pooled[c]} people, {ok}")

    seen = set()
    counts = {}
    for r in rrows:
        rid = r.get("record_id", "")
        if rid in seen:
            out.append(f"DUPLICATE record ID {rid}")
        seen.add(rid)
        if not re.fullmatch(r"[A-Z]{3}-R-\d{3}", rid):
            out.append(f"BAD ID FORMAT {rid}")
        if r.get("project_id") not in pids:
            out.append(f"UNKNOWN PROJECT {rid}: '{r.get('project_id')}'")
        counts[r.get("project_id")] = counts.get(r.get("project_id"), 0) + 1
        d = (r.get("date") or "").strip()
        if not d:
            out.append(f"BLANK {rid}: date")
        elif not iso(d):
            out.append(f"DATE NOT YYYY-MM-DD {rid}: '{d}'")
        for c, allowed in (("phase", PHASES), ("forum", FORUMS), ("speaker_group", GROUPS), ("record_type", TYPES)):
            v = (r.get(c) or "").strip()
            if not v:
                out.append(f"BLANK {rid}: {c}")
            elif v not in allowed:
                out.append(f"UNEXPECTED VALUE {rid}: {c}='{v}'")
        if not (r.get("text") or "").strip():
            out.append(f"BLANK {rid}: text")

    for pid in sorted(pids):
        n = counts.get(pid, 0)
        out.append(f"COUNT {pid}: {n} records")
        if n == 0:
            out.append(f"NO RECORDS for project {pid}")
        for forum in ("Client steering", "Sprint retro"):
            if not any(r["project_id"] == pid and r.get("forum") == forum for r in rrows):
                out.append(f"GAP {pid}: no '{forum}' records")

    print(f"Input check: {len(prows)} projects, {len(rrows)} records")
    for line in out:
        print(line)
    problems = [l for l in out if not l.startswith(("COUNT", "PRIVACY"))]
    print(f"RESULT: {len(problems)} findings to list under 'Inputs missing or flawed'")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 check_inputs.py projects.csv records.csv")
    main(sys.argv[1], sys.argv[2])
