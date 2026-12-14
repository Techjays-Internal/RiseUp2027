#!/usr/bin/env python3
"""Print the finding IDs accepted for one environment in the risk-acceptance register.

The pipeline (internal/config) treats a finding as accepted when its ID is listed in an accepted_risks
entry whose environments include the run's environment, whose optional `apps` include the run's app,
and whose optional `expires` date has not passed. CI passes the same IDs to Checkov as --skip-check.

Scoping in CI (fail closed):
- `--app <name>`: entries scoped with `apps:` apply only when <name> is listed; without --app (modules,
  shared roots) app-scoped entries never apply.
- Entries past their `expires` date never apply.
- `resources:` globs cannot be expressed as Checkov skips; an entry with resources applies to its app's
  root as a whole in CI, while the pipeline still enforces the resource globs on the plan.

Usage: risk-skips.py [--checkov] [--app <name>] <env> <config.yaml> [...] -> comma-separated IDs.
Standard library only: the register uses flow lists ([a, b]) on one line.
"""
import datetime
import re
import sys


def accepted(path, env, app=None, today=None):
    ids, entries, cur, inside = set(), [], None, False
    for line in open(path, encoding="utf-8"):
        if re.match(r"^accepted_risks:\s*$", line):
            inside = True
            continue
        if inside and re.match(r"^\S", line) and not line.startswith("#"):
            break  # next top-level key
        if not inside:
            continue
        m = re.match(r"^\s*-\s*ids:\s*\[(.*)\]", line)
        if m:
            cur = {"ids": [s.strip() for s in m.group(1).split(",") if s.strip()], "envs": [], "apps": None, "expires": None}
            entries.append(cur)
            continue
        m = re.match(r"^\s*environments:\s*\[(.*)\]", line)
        if m and cur is not None:
            cur["envs"] = [s.strip() for s in m.group(1).split(",") if s.strip()]
            continue
        m = re.match(r"^\s*apps:\s*\[(.*)\]", line)
        if m and cur is not None:
            cur["apps"] = [s.strip() for s in m.group(1).split(",") if s.strip()]
            continue
        m = re.match(r"^\s*expires:\s*[\"']?(\d{4}-\d{2}-\d{2})", line)
        if m and cur is not None:
            cur["expires"] = datetime.date.fromisoformat(m.group(1))
    today = today or datetime.date.today()
    for e in entries:
        if env not in e["envs"]:
            continue
        if e["apps"] is not None and (app is None or app not in e["apps"]):
            continue
        if e["expires"] is not None and today > e["expires"]:
            continue
        ids.update(e["ids"])
    return ids


def main():
    args = sys.argv[1:]
    checkov_only = "--checkov" in args
    args = [a for a in args if a != "--checkov"]
    app = None
    if "--app" in args:
        i = args.index("--app")
        app = args[i + 1]
        del args[i:i + 2]
    if len(args) < 2:
        sys.exit(__doc__)
    env, files = args[0], args[1:]
    ids = set()
    for f in files:
        ids |= accepted(f, env, app)
    if checkov_only:
        ids = {i for i in ids if i.startswith("CKV")}
    print(",".join(sorted(ids)))


if __name__ == "__main__":
    main()
