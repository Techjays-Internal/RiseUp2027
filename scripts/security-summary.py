#!/usr/bin/env python3
"""Summarise the raw scanner outputs of scripts/security-scan.sh and compute the security score.

Usage:
  scripts/security-summary.py RAW_DIR [--root REPO] [--out DIR] [--label NAME]

RAW_DIR holds the raw outputs written by scripts/security-scan.sh:
  govulncheck.json gosec.json staticcheck.json govet.txt trivy.json gitleaks.json
  checkov-modules.json checkov-gha.json
The CI checks (action pinning, permissions, triggers) are read directly from REPO/.github/workflows
and REPO/deploy/github-actions. Manual review findings come from docs/security/manual-findings.json.

Score (docs/security/SECURITY-REPORT.md, section 3):
  * Every finding is normalised to critical / high / medium / low / info.
  * Points: critical 15, high 8, medium 3, low 1, info 0.
  * A finding accepted with a recorded reason (policies/security-accepted.json, the Checkov module
    baseline, the risk register's Checkov skips for ENVIRONMENT (default dev) as CI applies them, or
    a manual finding with status "accepted") costs 1 point whatever its severity.
    Findings suppressed in code with `#nosec G### -- reason` are counted, listed, and cost 0.
  * At most 5 findings of the same rule count per category (one noisy rule cannot dominate).
  * Category score = max(0, 100 - points). Overall score = mean of the five categories.
Exit code 1 when a high or critical finding is neither fixed nor accepted ("new"), else 0.
"""
import argparse
import collections
import json
import os
import pathlib
import re
import sys

POINTS = {"critical": 15, "high": 8, "medium": 3, "low": 1, "info": 0}
ACCEPTED_POINTS = 1
RULE_CAP = 5
CATEGORIES = ["dependencies", "code", "secrets", "iac", "ci"]

# Deliberately insecure or test-only material: reported, never scored.
FIXTURE_RX = re.compile(r"(^|/)(testdata|fixtures|tests/fixtures)/|^evals/fixtures/|^docs/examples/|^spikes/")

# Paths owned by the concurrent scalability work on 2026-12-05 (reported as a separate view).
OTHER_OWNER = ("internal/pipeline/", "internal/health/", "internal/build/", "modules/aws/ecs-service/",
               "modules/aws/rds-database/", "modules/aws/elasticache-redis/", "modules/aws/lambda-function/",
               "modules/aws/eks-")


STRIP = []  # extra path prefixes to strip (--strip), e.g. when raw outputs came from another copy


def rel(path, root):
    p = str(path)
    root = str(root).rstrip("/") + "/"
    for r in [root, os.path.realpath(root).rstrip("/") + "/"] + [x.rstrip("/") + "/" for x in STRIP]:
        if p.startswith(r):
            return p[len(r):]
    return p.lstrip("/")


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def json_stream(path):
    try:
        s = open(path).read()
    except OSError:
        return []
    dec, i, out = json.JSONDecoder(), 0, []
    while i < len(s):
        while i < len(s) and s[i].isspace():
            i += 1
        if i >= len(s):
            break
        try:
            o, i = dec.raw_decode(s, i)
        except ValueError:
            break
        out.append(o)
    return out


class Finding(dict):
    """tool, category, rule, severity, file, detail; status open|accepted|suppressed."""


def F(tool, category, rule, severity, file="", detail="", status="open"):
    return Finding(tool=tool, category=category, rule=rule, severity=severity.lower(), file=file, detail=detail, status=status)


# ------------------------------------------------------------------------------------------ parsers

def govulncheck(raw, root):
    called, imported = {}, {}
    for o in json_stream(raw / "govulncheck.json"):
        fnd = o.get("finding")
        if not fnd:
            continue
        top = (fnd.get("trace") or [{}])[0]
        mod = top.get("module", "")
        if top.get("function"):
            called[fnd["osv"]] = mod
        elif top.get("package"):
            imported.setdefault(fnd["osv"], mod)
    out = [F("govulncheck", "dependencies", osv, "high", "go.mod", f"{m} (vulnerable code is called)") for osv, m in called.items()]
    out += [F("govulncheck", "dependencies", osv, "low", "go.mod", f"{m} (package imported, vulnerable code not called)")
            for osv, m in imported.items() if osv not in called]
    return out


def gosec(raw, root):
    d = load_json(raw / "gosec.json", {})
    out = [F("gosec", "code", i["rule_id"], i["severity"], rel(i["file"], root) + ":" + str(i["line"]), i["details"][:100])
           for i in d.get("Issues") or []]
    nosec = (d.get("Stats") or {}).get("nosec", 0)
    return out, nosec


def staticcheck(raw, root):
    out = []
    for o in json_stream(raw / "staticcheck.json"):
        code = o.get("code", "")
        sev = "low" if code.startswith("SA") else "info"  # SA = likely bugs; ST/S/QF = style
        out.append(F("staticcheck", "code", code, sev, rel(o["location"]["file"], root) + ":" + str(o["location"]["line"]), o.get("message", "")[:100]))
    return out


def govet(raw, root):
    try:
        lines = [l for l in open(raw / "govet.txt").read().splitlines() if re.match(r"^\S+\.go:\d+", l)]
    except OSError:
        return []
    return [F("go vet", "code", "vet", "medium", l.split(": ")[0], l[:120]) for l in lines]


def trivy(raw, root):
    d = load_json(raw / "trivy.json", {})
    out, seen = [], set()
    for r in d.get("Results") or []:
        target = r.get("Target", "")
        for v in r.get("Vulnerabilities") or []:
            out.append(F("trivy", "dependencies", v["VulnerabilityID"], v["Severity"], target,
                         f'{v["PkgName"]} {v.get("InstalledVersion", "")} (fixed in {v.get("FixedVersion") or "-"})'))
        for s in r.get("Secrets") or []:
            out.append(F("trivy", "secrets", s["RuleID"], s["Severity"], f'{target}:{s.get("StartLine", "")}', s.get("Title", "")))
        for m in r.get("Misconfigurations") or []:
            if m.get("Status") != "FAIL":
                continue
            key = (target, m["ID"])  # Trivy repeats a module line once per caller: count it once
            if key in seen:
                continue
            seen.add(key)
            cat = "ci" if target.startswith(".github/") else "iac"
            out.append(F("trivy", cat, m["ID"], m["Severity"], target, m.get("Title", "")[:100]))
    return out


def gitleaks(raw, root):
    d = load_json(raw / "gitleaks.json", [])
    return [F("gitleaks", "secrets", x["RuleID"], "high", f'{x["File"]}:{x["StartLine"]}', "possible secret (value not shown)") for x in d or []]


def register_skips(root):
    """Checkov IDs accepted for ENVIRONMENT (default dev) in the risk register, as CI applies them."""
    import subprocess
    env = os.environ.get("ENVIRONMENT", "dev")
    try:
        out = subprocess.run([sys.executable, "-I", str(root / "scripts" / "risk-skips.py"), "--checkov", env,
                              str(root / "infra-pilot.yaml"), str(root / "infra-pilot.aws.yaml")],
                             capture_output=True, text=True, timeout=60, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {x.strip() for x in out.split(",") if x.strip()}


def checkov_modules(raw, root, baseline):
    d = load_json(raw / "checkov-modules.json", {})
    skips = register_skips(root)
    reports = d if isinstance(d, list) else [d]
    accepted = set()
    for f in (load_json(baseline, {}) or {}).get("failed_checks", []):
        for x in f["findings"]:
            for cid in x["check_ids"]:
                accepted.add((f["file"], x["resource"], cid))
    out = []
    for rep in reports:
        for c in (rep.get("results") or {}).get("failed_checks", []):
            key = (c["file_path"], c["resource"], c["check_id"])
            # Checkov gives no severity without its platform: a module finding fails CI, so it is high.
            out.append(F("checkov", "iac", c["check_id"], "high", "modules" + c["file_path"], c["resource"],
                         status="accepted" if key in accepted or c["check_id"] in skips else "open"))
    return out


def checkov_gha(raw, root):
    d = load_json(raw / "checkov-gha.json", {})
    reports = d if isinstance(d, list) else [d]
    return [F("checkov", "ci", c["check_id"], "medium", c["file_path"], c.get("check_name", "")[:100])
            for rep in reports for c in (rep.get("results") or {}).get("failed_checks", [])]


SHA_RX = re.compile(r"^\s*-?\s*uses:\s*([^@\s]+)@([0-9a-f]{40})\b")
USES_RX = re.compile(r"^\s*-?\s*uses:\s*([^@\s]+)@(\S+)")


def ci_checks(repo):
    """Workflow hygiene: actions pinned to a commit SHA, least-privilege permissions, no
    pull_request_target, checkout without persisted credentials, verified downloads."""
    out = []
    files = sorted((repo / ".github" / "workflows").glob("*.y*ml")) + sorted((repo / "deploy" / "github-actions").glob("*.y*ml"))
    for wf in files:
        r = rel(wf, repo)
        text = wf.read_text()
        lines = text.splitlines()
        for i, l in enumerate(lines, 1):
            m = USES_RX.match(l)
            if m and not SHA_RX.match(l) and not m.group(1).startswith("./"):
                out.append(F("ci-check", "ci", "unpinned-action", "medium", f"{r}:{i}", f"{m.group(1)}@{m.group(2)} is not pinned to a commit SHA"))
            if m and m.group(1) == "actions/checkout":
                block = "\n".join(lines[i:i + 4])
                if "persist-credentials: false" not in block:
                    out.append(F("ci-check", "ci", "checkout-persist-credentials", "low", f"{r}:{i}", "checkout leaves the token in .git/config"))
        if not re.search(r"^permissions:", text, re.M):
            out.append(F("ci-check", "ci", "no-top-level-permissions", "high", r, "workflow has no top-level permissions block"))
        if re.search(r"^\s*pull_request_target\s*:", text, re.M):
            out.append(F("ci-check", "ci", "pull-request-target", "high", r, "pull_request_target runs untrusted code with secrets"))
        for i, l in enumerate(lines, 1):
            if re.search(r"curl .*(releases/download|\.tar\.gz|\.zip)", l):
                window = "\n".join(lines[i - 1:i + 4])
                if "sha256sum" not in window and "shasum" not in window:
                    out.append(F("ci-check", "ci", "unverified-download", "medium", f"{r}:{i}", "binary downloaded without a checksum"))
        if "self-hosted" in text and "pull_request" in text and "head.repo.full_name == github.repository" not in text:
            out.append(F("ci-check", "ci", "fork-on-self-hosted", "high", r, "pull-request events from forks can reach a self-hosted runner"))
    return out


def manual(repo, label):
    d = load_json(repo / "docs" / "security" / "manual-findings.json", {})
    out = []
    for m in d.get("findings", []):
        status = m.get("status", "open")
        if label == "before":
            status = "open"  # every manual finding was open before the review
        if status == "fixed":
            continue
        out.append(F("manual", m["category"], m["id"], m["severity"], ", ".join(m.get("files", [])), m["title"], status=status))
    return out


# ------------------------------------------------------------------------------------------ scoring

def accepted_keys(repo):
    d = load_json(repo / "policies" / "security-accepted.json", {})
    keys = {}
    for a in d.get("accepted", []):
        keys[(a["tool"], a["rule"], a.get("file", ""))] = a["reason"]
    return keys


def apply_accepted(findings, keys):
    for f in findings:
        if f["status"] != "open":
            continue
        path = f["file"].split(":")[0]
        for (tool, rule, file), _ in keys.items():
            if tool == f["tool"] and rule == f["rule"] and (file == "" or path == file or path.startswith(file.rstrip("*"))):
                f["status"] = "accepted"
                break


def score(findings):
    per_cat = {c: 0 for c in CATEGORIES}
    used = collections.Counter()
    for f in findings:
        if f.get("fixture") or f["status"] == "suppressed":
            continue
        key = (f["category"], f["tool"], f["rule"])
        used[key] += 1
        if used[key] > RULE_CAP:
            continue
        per_cat[f["category"]] += ACCEPTED_POINTS if f["status"] == "accepted" else POINTS[f["severity"]]
    scores = {c: max(0, 100 - p) for c, p in per_cat.items()}
    scores["overall"] = round(sum(scores[c] for c in CATEGORIES) / len(CATEGORIES), 1)
    return scores, per_cat


def counts(findings):
    c = collections.Counter()
    for f in findings:
        if f.get("fixture"):
            c[(f["tool"], "fixture")] += 1
        else:
            c[(f["tool"], f["severity"] if f["status"] == "open" else f["status"])] += 1
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parent.parent))
    ap.add_argument("--out")
    ap.add_argument("--label", default="current")
    ap.add_argument("--baseline", help="Checkov module baseline (default policies/checkov-modules.baseline)")
    ap.add_argument("--strip", action="append", default=[], help="extra path prefix to strip from tool output")
    a = ap.parse_args()
    STRIP.extend(a.strip)
    raw, repo = pathlib.Path(a.raw), pathlib.Path(a.root)
    baseline = pathlib.Path(a.baseline) if a.baseline else repo / "policies" / "checkov-modules.baseline"

    findings = []
    findings += govulncheck(raw, repo)
    g, nosec = gosec(raw, repo)
    findings += g + staticcheck(raw, repo) + govet(raw, repo) + trivy(raw, repo) + gitleaks(raw, repo)
    findings += checkov_modules(raw, repo, baseline) + checkov_gha(raw, repo) + ci_checks(repo) + manual(repo, a.label)
    for f in findings:
        f["fixture"] = bool(FIXTURE_RX.search(f["file"]))
        f["other_owner"] = f["file"].startswith(OTHER_OWNER)
    if a.label != "before":
        apply_accepted(findings, accepted_keys(repo))

    scores, points = score(findings)
    scoped, _ = score([f for f in findings if not f["other_owner"]])
    new_blocking = [f for f in findings if not f["fixture"] and f["status"] == "open" and f["severity"] in ("critical", "high")]

    c = counts(findings)
    tools = sorted({t for t, _ in c})
    cols = ["critical", "high", "medium", "low", "info", "accepted", "fixture"]
    lines = [f"# Security scan summary ({a.label})", "", "| Tool | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for t in tools:
        lines.append(f"| {t} | " + " | ".join(str(c.get((t, k), 0)) for k in cols) + " |")
    lines += ["", f"gosec findings suppressed in code with a #nosec reason: {nosec}", "",
              "| Category | Points | Score | Score without paths under concurrent change |", "|---|---|---|---|"]
    for cat in CATEGORIES:
        lines.append(f"| {cat} | {points[cat]} | {scores[cat]} | {scoped[cat]} |")
    lines.append(f"| **overall** | | **{scores['overall']}** | **{scoped['overall']}** |")
    lines += ["", f"Open high/critical findings (not fixed, not accepted): {len(new_blocking)}"]
    for f in new_blocking:
        lines.append(f"- {f['severity'].upper()} {f['tool']} {f['rule']} {f['file']} {f['detail']}")
    text = "\n".join(lines) + "\n"
    print(text)
    if a.out:
        out = pathlib.Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"summary-{a.label}.md").write_text(text)
        (out / f"summary-{a.label}.json").write_text(json.dumps({
            "label": a.label, "scores": scores, "scores_without_concurrent_paths": scoped, "points": points,
            "gosec_nosec": nosec, "findings": findings}, indent=1) + "\n")
    return 1 if new_blocking else 0


if __name__ == "__main__":
    sys.exit(main())
