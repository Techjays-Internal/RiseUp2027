#!/usr/bin/env python3
"""Fill the dashboard template with patterns.
patterns.json: {"projects": [...], "project_names": {code: name}, "patterns": [...], optional "title", "source", "worst"}
Each pattern. Required: no, name, type, label, seen_in, of, evidence{project: [ids]}, phase, what, quotes[{text, id}], check,
  diff_kind ("passes", "common" or "" for traps).
Optional: phases, early, early_story, diff, diff_extra, counter, pm_decision, pm_note, pm_text.
Usage: python3 build_dashboard.py patterns.json dashboard.html [--title "..."] [--source "..."]
"""
import json, os, sys

args = sys.argv[1:]
if len(args) < 2:
    sys.exit(__doc__)
data = json.load(open(args[0], encoding="utf-8"))
for flag in ("--title", "--source"):
    if flag in args:
        data[flag[2:]] = args[args.index(flag) + 1]
# pm_decision and pm_note are optional: the PM marks each item Use it or Not for my project in the dashboard.
tpl = open(os.path.join(os.path.dirname(__file__), "..", "references", "dashboard_template.html"), encoding="utf-8").read()
blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
open(args[1], "w", encoding="utf-8").write(tpl.replace("/*DATA*/null", blob))
print(f"Dashboard written to {args[1]}: {len(data['patterns'])} patterns, projects {', '.join(data['projects'])}")
