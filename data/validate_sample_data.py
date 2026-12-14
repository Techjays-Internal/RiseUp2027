"""Validate the SYNTHETIC sample data. Writes validation_report.txt next to this script.

Checks:
  1. Record IDs are unique and follow <PID>-R-<nnn>; every record points to a known project.
  2. speaker_group, phase and forum use the agreed values.
  3. The answer key is NOT leaked into synthetic_records.csv.
  4. Group-size rule (minimum 3 people per reported tag):
       - role groups pooled across all projects must each have 3 or more people;
       - within one project, only "Internal team" and "Client" may be reported, and each must have 3 or more.
  5. No two free-text records are identical.
  6. Every Markdown file carries the SYNTHETIC label.
  7. Lists the deliberate gaps (blank fields, non-ISO dates) so they are visible, not accidental.
Standard library only. Run:  python3 validate_sample_data.py
"""

import csv
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_GROUP = 3
GROUPS = {"Product & BA": "product_ba_count", "Dev": "dev_count", "QA": "qa_count",
          "Delivery Manager/Architect": "dm_arch_count", "Client": "client_participants"}
PHASES = {"Discovery", "Design", "Build", "Test", "UAT", "Release", "Post Go-Live"}
FORUMS = {"Backlog refinement", "Sprint retro", "QA defect triage", "Architecture review",
          "Client steering", "Client email", "Weekly status report", "Incident review"}


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    out, fails = [], 0

    def check(ok, msg):
        nonlocal fails
        out.append(("PASS " if ok else "FAIL ") + msg)
        if not ok:
            fails += 1

    projects = read("synthetic_projects.csv")
    records = read("synthetic_records.csv")
    pids = {p["project_id"] for p in projects}

    ids = [r["record_id"] for r in records]
    check(len(ids) == len(set(ids)), f"record IDs unique ({len(ids)} records)")
    check(all(re.fullmatch(r"[A-Z]{3}-R-\d{3}", i) for i in ids), "record IDs match <PID>-R-<nnn>")
    check(all(r["project_id"] in pids and r["record_id"].startswith(r["project_id"]) for r in records),
          "every record points to a known project")
    check(all(r["speaker_group"] in GROUPS for r in records), "speaker_group values are the 5 agreed groups")
    check(all(r["phase"] in PHASES for r in records), "phase values are valid")
    check(all(r["forum"] in FORUMS for r in records), "forum values are valid")
    check("planted_codes" not in records[0], "answer key not leaked into synthetic_records.csv")

    out.append("")
    out.append("Group-size rule (minimum %d people per reported tag)" % MIN_GROUP)
    for g, col in GROUPS.items():
        pooled = sum(int(p[col]) for p in projects)
        per = ", ".join(f"{p['project_id']}={p[col]}" for p in projects)
        check(pooled >= MIN_GROUP, f"cross-project pool '{g}': {pooled} people ({per})")
    for p in projects:
        internal = int(p["team_size"])
        roster = sum(int(p[c]) for g, c in GROUPS.items() if g != "Client")
        check(roster == internal, f"{p['project_id']} roster adds up to team_size ({roster} = {internal})")
        check(internal >= MIN_GROUP and int(p["client_participants"]) >= MIN_GROUP,
              f"{p['project_id']} per-project tags: Internal team={internal}, Client={p['client_participants']}")
        small = [g for g, c in GROUPS.items() if int(p[c]) < MIN_GROUP]
        out.append(f"     note: {p['project_id']} groups under {MIN_GROUP} (report only pooled across projects): {', '.join(small) or 'none'}")

    out.append("")
    texts = [r["text"].strip().lower() for r in records]
    check(len(texts) == len(set(texts)), "no duplicate free-text records")

    mds = [m for m in glob.glob(os.path.join(HERE, "**", "*.md"), recursive=True)
           if os.sep + "template" + os.sep not in m
           and os.sep + "test_records_templates" + os.sep not in m]  # blank templates hold no data
    unlabelled = [os.path.relpath(m, HERE) for m in mds
                  if "SYNTHETIC" not in open(m, encoding="utf-8").read(400)]
    check(not unlabelled, f"all {len(mds)} Markdown files carry the SYNTHETIC label {unlabelled or ''}")

    out.append("")
    out.append("Deliberate gaps found (expected, by design)")
    for p in projects:
        blanks = [k for k, v in p.items() if v == ""]
        if blanks:
            out.append(f"  synthetic_projects.csv row {p['project_id']}: blank {', '.join(blanks)}")
    for r in records:
        blanks = [k for k, v in r.items() if v == ""]
        if blanks:
            out.append(f"  {r['record_id']}: blank {', '.join(blanks)}")
        if r["date"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["date"]):
            out.append(f"  {r['record_id']}: non-ISO date '{r['date']}'")
    forums = {(r["project_id"], r["forum"]) for r in records}
    for pid in sorted(pids):
        if (pid, "Client steering") not in forums:
            out.append(f"  {pid}: no 'Client steering' records")

    out.append("")
    out.append("Counts")
    for pid in sorted(pids):
        n = sum(r["project_id"] == pid for r in records)
        out.append(f"  {pid}: {n} records")
    for g in GROUPS:
        out.append(f"  {g}: {sum(r['speaker_group'] == g for r in records)} records")

    out.append("")
    out.append("RESULT: " + ("ALL CHECKS PASSED" if fails == 0 else f"{fails} CHECK(S) FAILED"))
    text = "SYNTHETIC DATA: illustration only, not evidence.\nValidation report\n\n" + "\n".join(out) + "\n"
    with open(os.path.join(HERE, "validation_report.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
