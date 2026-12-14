#!/usr/bin/env python3
"""Check that the closure report checklist, the skill and the quick guide list the same closure report sections, and that the test-record templates match the skill's optional record fields.
Usage: python3 check_inputs_agree.py <submission folder>
"""
import csv, re, sys, os

PF = "projects"; RF = "records"


def header(path):
    with open(path, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


def table_fields(md, after, before=None):
    """First-column field names of Markdown tables between two headings."""
    text = open(md, encoding="utf-8").read()
    start = text.find(after)
    end = text.find(before, start + 1) if before else -1
    block = text[start:end if end > 0 else None] if start >= 0 else ""
    out = []
    for line in block.splitlines():
        m = re.match(r"\|\s*([a-z0-9_]+(?:,\s*[a-z0-9_]+)*)\s*\|", line)
        if m:
            out += [x.strip() for x in m.group(1).split(",")]
    return out


def skill_fields(skill_md, row):
    for line in open(skill_md, encoding="utf-8"):
        if line.startswith(f"| `{row}"):
            return [x.strip() for x in line.split("|")[3].split(",")]
    return []


def main(root):
    t = os.path.join(root, "data/test_records_templates")
    sources = {
        "template CSV": {PF: header(f"{t}/projects_template.csv"), RF: header(f"{t}/records_template.csv")},
        "template guide": {PF: table_fields(f"{t}/how_to_fill_the_templates.md", "## projects_template.csv", "## records_template.csv"),
                           RF: table_fields(f"{t}/how_to_fill_the_templates.md", "## records_template.csv")},
        "skill SKILL.md": {PF: skill_fields(f"{root}/skill/plays-and-traps/SKILL.md", "projects.csv"),
                           RF: skill_fields(f"{root}/skill/plays-and-traps/SKILL.md", "records.csv")},
    }
    sys.path.insert(0, f"{root}/skill/plays-and-traps/scripts")
    import check_inputs
    sources["skill check_inputs.py"] = {PF: check_inputs.PROJECT_FIELDS, RF: check_inputs.RECORD_FIELDS}
    guide = os.path.join(root, "docs/quick_guide.md")
    # The quick guide lists closure reports only: the CSV records are test data, not a PM input.
    if os.path.exists(guide) and "projects.csv" in open(guide, encoding="utf-8").read():
        print("FAIL quick guide mentions projects.csv: the CSVs are test data only"); fails_guide = 1
    else:
        fails_guide = 0
    ref = sources["template CSV"]
    fails = fails_guide
    for name, s in sources.items():
        for kind in (PF, RF):
            missing = [f for f in ref[kind] if f not in s[kind]]
            extra = [f for f in s[kind] if f not in ref[kind]]
            ok = not missing and not extra
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} {name} / {kind}: {len(s[kind])} fields"
                  + (f", missing {missing}" if missing else "") + (f", extra {extra}" if extra else ""))
    # Closure report sections: checklist, SKILL.md and check_reports.py must name the same four
    import check_reports
    secs = list(check_reports.SECTIONS)
    checklist = open(os.path.join(root, "data/template/closure_report_checklist.md"), encoding="utf-8").read()
    skill = open(f"{root}/skill/plays-and-traps/SKILL.md", encoding="utf-8").read()
    docs = [("closure report checklist", checklist), ("skill SKILL.md", skill)]
    if os.path.exists(guide):
        docs.append(("quick guide", open(guide, encoding="utf-8").read()))
    for name, text in docs:
        missing = [x for x in secs if x not in text]
        fails += bool(missing)
        print(f"{'PASS' if not missing else 'FAIL'} {name} / closure report sections: {len(secs) - len(missing)} of {len(secs)}"
              + (f", missing {missing}" if missing else ""))
    print(f"RESULT: {'ALL AGREE' if not fails else str(fails) + ' mismatches'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "..")
