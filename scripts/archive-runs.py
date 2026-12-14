#!/usr/bin/env python3
"""Archive infra-pilot runs for presenting later.

Run folders under .infra-pilot/runs/ are git-ignored and get cleaned, so every finished run is
copied to an archive with a readable summary:

  <archive>/
    TEST-RUNS.md                       index table of every archived run (newest first)
    <app>/<run-id>.md                  summary: stages and timings, plan, gates, cost, AI, health, issues
    <app>/<run-id>/                    artefacts: run.json, review.md, diagnosis.md, plan.txt,
                                       approval.json, terraform.log.gz, trace.jsonl.gz

The archive defaults to ../Vault/test-runs (the project knowledge base) when it exists, else
.infra-pilot/archive. Override with --dest or INFRA_PILOT_ARCHIVE_DIR. Idempotent: a run is
re-archived only when its run.json changed. Standard library only.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / ".infra-pilot" / "runs"
COPY = ["run.json", "review.md", "diagnosis.md", "plan.txt", "approval.json"]
GZIP = ["terraform.log", "trace.jsonl"]
ACCOUNT = re.compile(r"\b\d{12}\b")


HOME = str(Path.home())


def redact(text: str) -> str:
    """AWS account IDs become <account-id> and the home folder becomes ~; the archive may be shown in a presentation."""
    return ACCOUNT.sub("<account-id>", text.replace(HOME, "~"))


def secs(ns) -> str:
    if not ns:
        return "-"
    s = int(ns) / 1e9
    return f"{int(s // 60)}m{int(s % 60):02d}s" if s >= 60 else f"{s:.0f}s"


def default_dest() -> Path:
    env = os.environ.get("INFRA_PILOT_ARCHIVE_DIR")
    if env:
        return Path(env)
    vault = ROOT.parent / "Vault"
    return vault / "test-runs" if vault.is_dir() else ROOT / ".infra-pilot" / "archive"


def issues(run: dict, run_dir: Path) -> list[str]:
    out = []
    for st in run.get("stages") or []:
        if st.get("status") in ("failed", "blocked", "error"):
            out.append(f"Stage **{st['name']}** {st['status']}: {st.get('detail', '')}".strip())
    for h in run.get("health") or []:
        if not h.get("ok", True):
            out.append(f"Unhealthy **{h.get('service')}** ({h.get('runtime')}): running {h.get('running')}, "
                       f"HTTP {h.get('http_status')} {h.get('error', '')}".strip())
    g = run.get("gates") or {}
    for f in g.get("findings") or []:
        if f.get("blocking"):
            out.append(f"Blocking finding {f.get('id')} ({f.get('tool')}) on {f.get('resource', '')}")
    diag = run_dir / "diagnosis.md"
    if diag.exists():
        first = next((l.strip() for l in diag.read_text(errors="replace").splitlines()
                      if l.strip() and not l.startswith("#")), "")
        if first:
            out.append(f"AI diagnosis: {first[:300]}")
    tl = run_dir / "terraform.log"
    if tl.exists():
        errs = sorted({l.strip() for l in tl.read_text(errors="replace").splitlines() if l.strip().startswith("Error: ")})
        out += [f"Terraform: {e}" for e in errs[:5]]
    return out


def summarise(run: dict, run_dir: Path) -> str:
    rid, app = run.get("id", run_dir.name), run.get("app", run_dir.parent.name)
    plan, cost, review = run.get("plan") or {}, run.get("cost") or {}, run.get("review") or {}
    appr, gates = run.get("approval") or {}, run.get("gates") or {}
    total = sum(int(s.get("duration_ns") or 0) for s in run.get("stages") or [])
    toks_in = sum(int(c.get("input_tokens") or 0) for c in run.get("llm_calls") or [])
    toks_out = sum(int(c.get("output_tokens") or 0) for c in run.get("llm_calls") or [])
    L = [f"---\ntype: test-run\napp: {app}\nrun: {rid}\nkind: {run.get('kind', '')}\n"
         f"environment: {run.get('environment', '')}\noutcome: \"{run.get('outcome', '')}\"\n"
         f"updated: {datetime.now(timezone.utc).date()}\n---\n",
         f"# {app} · {run.get('kind', 'run')} · {rid}\n",
         "| | |\n|---|---|",
         f"| Started (UTC) | {run.get('started', '')} |",
         f"| Environment | {run.get('environment', '')} |",
         f"| Repository | `{run.get('repo', '')}` |",
         f"| Outcome | **{run.get('outcome', 'unknown')}** |",
         f"| Total stage time | {secs(total)} |",
         f"| Plan | +{plan.get('create', 0)} create · {plan.get('update', 0)} change · "
         f"{plan.get('replace', 0)} replace · {plan.get('delete', 0)} delete |",
         f"| Cost (built-in estimate) | ${cost.get('daily_usd', '-')}/day · ${cost.get('monthly_usd', '-')}/month"
         f"{' (saving, destroy)' if cost.get('destroy') else ''} |",
         f"| AI review | {review.get('risk_level', '-')} · {review.get('recommendation', appr.get('ai_recommendation', '-'))} |",
         f"| Approval | {appr.get('approver', '-')} ({appr.get('method', '-')}) |",
         f"| AI calls | {len(run.get('llm_calls') or [])} · {toks_in:,} in / {toks_out:,} out tokens |",
         "", "## Stages", "", "| Stage | Status | Time | Detail |", "|---|---|---|---|"]
    for st in run.get("stages") or []:
        L.append(f"| {st.get('name')} | {st.get('status')} | {secs(st.get('duration_ns'))} | {st.get('detail', '')} |")
    if gates.get("tools"):
        L += ["", "## Gates", "", "| Tool | Status | Findings | Time |", "|---|---|---|---|"]
        for t in gates["tools"]:
            L.append(f"| {t.get('tool')} | {t.get('status')} | {t.get('findings', 0)} | {secs(t.get('duration_ns'))} |")
    if run.get("health"):
        L += ["", "## Verify", "", "| Service | Runtime | Running | URL | HTTP | OK |", "|---|---|---|---|---|---|"]
        for h in run["health"]:
            L.append(f"| {h.get('service')} | {h.get('runtime')} | {h.get('running')} | {h.get('url', '')} | "
                     f"{h.get('http_status', '')} | {'yes' if h.get('ok') else 'no'} |")
    found = issues(run, run_dir)
    L += ["", "## Issues", ""] + ([f"- {i}" for i in found] if found else ["- none recorded"])
    if review.get("summary"):
        L += ["", "## AI review summary", "", review["summary"]]
    L += ["", "## Artefacts", "", f"`{rid}/`: " + ", ".join(sorted(p.name for p in (run_dir.iterdir()) if p.name in COPY + GZIP))]
    return redact("\n".join(L)) + "\n"


def archive_run(run_dir: Path, dest: Path) -> dict | None:
    rj = run_dir / "run.json"
    if not rj.exists():
        return None
    run = json.loads(rj.read_text())
    app = run.get("app", run_dir.parent.name)
    out_dir = dest / app / run_dir.name
    md = dest / app / f"{run_dir.name}.md"
    stamp = out_dir / ".source-mtime"
    mtime = str(rj.stat().st_mtime_ns)
    if not (stamp.exists() and stamp.read_text() == mtime and md.exists()):
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in COPY:
            src = run_dir / name
            if src.exists():
                (out_dir / name).write_text(redact(src.read_text(errors="replace")))
        for name in GZIP:
            src = run_dir / name
            if src.exists():
                with gzip.open(out_dir / (name + ".gz"), "wt") as fh:
                    fh.write(redact(src.read_text(errors="replace")))
        md.write_text(summarise(run, run_dir))
        stamp.write_text(mtime)
    total = sum(int(s.get("duration_ns") or 0) for s in run.get("stages") or [])
    return {"app": app, "id": run_dir.name, "kind": run.get("kind", ""), "env": run.get("environment", ""),
            "outcome": run.get("outcome", ""), "time": secs(total),
            "plan": run.get("plan") or {}, "cost": (run.get("cost") or {}).get("daily_usd", "")}


def link_prefix(dest: Path) -> str:
    """Obsidian links resolve from the vault root: prefix them when the archive sits in the Vault."""
    vault = ROOT.parent / "Vault"
    try:
        return str(dest.resolve().relative_to(vault.resolve())) + "/"
    except ValueError:
        return ""


def write_index(dest: Path, rows: list[dict]) -> None:
    rows.sort(key=lambda r: r["id"], reverse=True)
    pre = link_prefix(dest)
    L = ["---\ntype: index\nstatus: active\nupdated: " + str(datetime.now(timezone.utc).date()) + "\n---\n",
         "# Test runs (archive)\n",
         "Every infra-pilot run, archived automatically by `scripts/archive-runs.py` (the launcher calls it",
         "after each command). Each row links to a summary with stages, timings, gates, cost, verify results",
         "and issues; artefacts (run.json, review, diagnosis, plan, gzipped Terraform log and trace) sit beside it.",
         "Hand-written reports (evals, scans, benchmarks) go in `reports/`.\n",
         "| Run (UTC) | App | Kind | Env | Outcome | Plan (+/~/-) | Stage time | $/day |",
         "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        p = r["plan"]
        L.append(f"| [[{pre}{r['app']}/{r['id']}\\|{r['id']}]] | {r['app']} | {r['kind']} | {r['env']} | {r['outcome']} | "
                 f"+{p.get('create', 0)}/~{p.get('update', 0) + p.get('replace', 0)}/-{p.get('delete', 0)} | {r['time']} | {r['cost']} |")
    reports = sorted((dest / "reports").glob("*.md")) if (dest / "reports").is_dir() else []
    if reports:
        L += ["", "## Reports", ""] + [f"- [[{pre}reports/{p.stem}]]" for p in reports]
    (dest / "TEST-RUNS.md").write_text("\n".join(L) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dest", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    dest = a.dest or default_dest()
    if not RUNS.is_dir():
        return 0
    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    for app_dir in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        for run_dir in sorted(p for p in app_dir.iterdir() if p.is_dir() and re.fullmatch(r"\d{8}T\d{6}Z", p.name)):
            try:
                r = archive_run(run_dir, dest)
            except (OSError, ValueError) as e:
                print(f"archive-runs: skipped {run_dir}: {e}", file=sys.stderr)
                continue
            if r:
                rows.append(r)
    # keep rows of runs already archived whose source folders were cleaned
    for md in dest.glob("*/*.md"):
        if md.parent.name == "reports" or any(r["app"] == md.parent.name and r["id"] == md.stem for r in rows):
            continue
        meta = dict(re.findall(r"^(\w+): ?\"?(.*?)\"?$", md.read_text().split("---")[1], re.M)) if md.read_text().startswith("---") else {}
        rows.append({"app": md.parent.name, "id": md.stem, "kind": meta.get("kind", ""), "env": meta.get("environment", ""),
                     "outcome": meta.get("outcome", ""), "time": "-", "plan": {}, "cost": ""})
    write_index(dest, rows)
    if not a.quiet:
        print(f"archived {len(rows)} run(s) to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
