"""Generate ``docs/progress/FINAL_REPORT.md`` (M15-T03).

Sources:
  * ``docs/progress/STATUS.md``: one row per module (plan modules and follow-ups): status,
    tasks done, test cases passing, merge commit. The report copies these numbers verbatim;
  * ``docs/progress/<ID>.md``: each module report's ``## Module summary`` (status line, known
    gaps / follow-ups, deviations);
  * the eval scorecards: every suite's latest dev run (the same merge ``make evals-doc`` uses
    for EVALS.md), so the metrics match EVALS.md.

Fails (exit 1, nothing written) when a module report is missing, has no ``## Module summary``
section, or is marked DONE in STATUS.md while its summary is still the empty template.
Modules that are IN PROGRESS are listed as such; regenerate when they finish.

    uv run python scripts/final_report.py [--out PATH] [--check]
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRESS = ROOT / "docs" / "progress"
OUT = PROGRESS / "FINAL_REPORT.md"
SECTION_KEYS = {
    "gaps": re.compile(r"known gaps|follow-ups|open items", re.I),
    "deviations": re.compile(r"deviations", re.I),
}


class ReportError(Exception):
    pass


@dataclass
class Module:
    id: str
    name: str
    depends: str
    status: str
    tasks: str
    tests: str
    merge: str
    summary_status: str = ""
    gaps: list[str] = field(default_factory=list)
    deviations: list[str] = field(default_factory=list)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _plain(text: str) -> str:
    """Markdown link ``[x](y)`` → ``x``."""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)


def parse_status(path: Path) -> list[Module]:
    if not path.is_file():
        raise ReportError(f"{path} is missing")
    rows = [ln for ln in path.read_text().splitlines() if ln.startswith("|")]
    if len(rows) < 3:
        raise ReportError(f"{path}: no module table")
    header = [h.lower() for h in _cells(rows[0])]

    def col(name: str) -> int:
        for i, h in enumerate(header):
            if h.startswith(name):
                return i
        raise ReportError(f"{path}: no '{name}' column")

    idx = {k: col(k) for k in ("module", "name", "depends", "status", "tasks", "test", "merge")}
    modules = []
    for ln in rows[2:]:
        c = _cells(ln)
        if len(c) < len(header):
            continue
        modules.append(
            Module(
                id=c[idx["module"]],
                name=_plain(c[idx["name"]]),
                depends=c[idx["depends"]],
                status=c[idx["status"]],
                tasks=c[idx["tasks"]],
                tests=c[idx["test"]],
                merge=c[idx["merge"]] or "–",
            )
        )
    return modules


def _summary_section(text: str) -> str | None:
    m = re.search(r"^## Module summary\s*$", text, re.M)
    if not m:
        return None
    rest = text[m.end() :]
    nxt = re.search(r"^## ", rest, re.M)
    return rest[: nxt.start()] if nxt else rest


def _blocks(summary: str) -> dict[str, list[str]]:
    """Bullet lists under bold headings like ``**Known gaps / follow-ups:**``."""
    out: dict[str, list[str]] = {k: [] for k in SECTION_KEYS}
    current = None
    for line in summary.splitlines():
        head = re.match(r"^\*\*([^*]+?):?\*\*:?\s*(.*)$", line.strip())
        if head:
            current = next((k for k, rx in SECTION_KEYS.items() if rx.search(head.group(1))), None)
            tail = head.group(2).strip()
            if current and tail and not tail.startswith("*("):
                out[current].append(tail)
            continue
        if current and re.match(r"^\s*[-*] ", line):
            out[current].append(re.sub(r"^\s*[-*] ", "", line).strip())
        elif current and line.strip().startswith("```"):
            current = None
    return out


def _summary_status(summary: str) -> str:
    m = re.search(r"^\|\s*Status\s*\|\s*(.+?)\s*\|\s*$", summary, re.M)
    if m:
        return m.group(1)
    m = re.search(r"^-\s*\*\*Status:\*\*\s*(.+)$", summary, re.M)
    return m.group(1).strip() if m else ""


def read_module_reports(modules: list[Module], progress: Path) -> None:
    problems = []
    for mod in modules:
        report = progress / f"{mod.id}.md"
        if not report.is_file():
            problems.append(f"{mod.id}: report {report.name} is missing")
            continue
        summary = _summary_section(report.read_text())
        if summary is None:
            problems.append(f"{mod.id}: {report.name} has no '## Module summary' section")
            continue
        # The template's hint line often stays above a filled table: emptiness = no status.
        empty = _summary_status(summary).upper() in ("", "TODO")
        if mod.status.upper() == "DONE" and empty:
            problems.append(f"{mod.id}: DONE in STATUS.md but its Module summary is not filled in")
            continue
        if not empty:
            mod.summary_status = _summary_status(summary)
            blocks = _blocks(summary)
            mod.gaps, mod.deviations = blocks["gaps"], blocks["deviations"]
    if problems:
        raise ReportError("; ".join(problems))


def eval_metrics() -> tuple[str, list[str]]:
    """(headline sentence, the targets table) from the latest dev scorecards, as EVALS.md."""
    try:
        from telltale_evals.evalsdoc import dev_cards, merged_latest, targets_table
        from telltale_evals.runner import load_targets
    except ImportError:
        return "telltale-evals not installed: run `make setup`.", []
    cards = dev_cards()
    if not cards:
        return "No scorecard yet: run `make evals`.", []
    final = merged_latest(cards)
    sm = final["summary"]
    model = next(
        (
            s["artifacts"].get("model_version")
            for s in final["suites"]
            if s["suite"] == "sensor.dev" and s.get("artifacts")
        ),
        None,
    )
    head = (
        f"Every suite's latest dev run (newest {final['date']}); decision model "
        f"**{model or 'none (rule fallback)'}**. Targets met **{sm['targets_pass']}/"
        f"{sm['targets_total']}**; weakened checks dropped **{sm['weakened_pass']}/"
        f"{sm['weakened_total']}**."
    )
    return head, targets_table(final, load_targets())


def _ratio(text: str) -> tuple[int, int] | None:
    m = re.match(r"\s*(\d+)\s*/\s*(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def render(modules: list[Module], status_path: Path, today: str | None = None) -> str:
    done = [m for m in modules if m.status.upper() == "DONE"]
    open_ = [m for m in modules if m.status.upper() != "DONE"]
    plan = [m for m in modules if re.fullmatch(r"M\d\d", m.id)]
    follow = [m for m in modules if m not in plan]
    t_done = t_total = c_done = c_total = 0
    for m in modules:
        if r := _ratio(m.tasks):
            t_done, t_total = t_done + r[0], t_total + r[1]
        if r := _ratio(m.tests):
            c_done, c_total = c_done + r[0], c_total + r[1]
    head, metrics = eval_metrics()
    lines = [
        "# Telltale — final report",
        "",
        f"*Generated by `scripts/final_report.py` on {today or date.today().isoformat()} from "
        f"[`STATUS.md`]({status_path.name}), the module reports and the eval scorecards. "
        "Do not edit by hand: fix the sources and regenerate.*",
        "",
        "## Overview",
        "",
        f"- Modules: **{len(modules)}** ({len(plan)} plan modules M00–M{len(plan) - 1:02d}, "
        f"{len(follow)} follow-ups: {', '.join(m.id for m in follow) or 'none'}).",
        f"- DONE: **{len(done)}/{len(modules)}**"
        + (f"; not done: {', '.join(f'{m.id} ({m.status})' for m in open_)}." if open_ else "."),
        f"- Tasks done (sum of STATUS.md): **{t_done}/{t_total}**; test cases passing: "
        f"**{c_done}/{c_total}**.",
        "",
        "## Modules",
        "",
        "| Module | Name | Status | Tasks | Test cases | Merge commit |",
        "|---|---|---|---|---|---|",
    ]
    for m in modules:
        lines.append(
            f"| {m.id} | {_cell(m.name)} | {m.status} | {_cell(m.tasks)} | {_cell(m.tests)} "
            f"| {m.merge} |"
        )
    lines += ["", "## Key metrics (from the scorecards; full detail in EVALS.md)", "", head, ""]
    lines += metrics or []
    lines += ["", "## Per module", ""]
    for m in modules:
        lines += [
            f"### {m.id} — {m.name}",
            "",
            f"- STATUS.md: {m.status}, tasks {m.tasks}, test cases {m.tests}, merge {m.merge}.",
        ]
        if m.summary_status:
            lines.append(f"- Module summary (as the module agent wrote it): {m.summary_status}")
        elif m.status.upper() != "DONE":
            lines.append("- Module summary: not written yet (module in progress).")
        if m.deviations:
            lines.append("- Deviations:")
            lines += [f"  - {d}" for d in m.deviations]
        if m.gaps:
            lines.append("- Known gaps / follow-ups:")
            lines += [f"  - {g}" for g in m.gaps]
        lines.append("")
    lines += [
        "## Known gaps",
        "",
        'The measured gaps are listed in [`EVALS.md`](../../EVALS.md) "Known gaps" and "Targets '
        'not met"; per-module gaps are above.',
        "",
        "## Next steps",
        "",
        "- Finish the modules not yet DONE (above) and regenerate this report.",
        "- Future growth (every deferred item in DECISIONS.md): "
        "[`docs/demo/DEMO_SCRIPT.md`](../demo/DEMO_SCRIPT.md#future-growth).",
        "",
    ]
    return "\n".join(lines)


def build(status: Path = PROGRESS / "STATUS.md", progress: Path = PROGRESS) -> str:
    modules = parse_status(status)
    read_module_reports(modules, progress)
    return render(modules, status)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--status", type=Path, default=PROGRESS / "STATUS.md")
    p.add_argument("--progress", type=Path, default=None, help="folder of module reports")
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--check", action="store_true", help="exit 1 if --out is stale")
    args = p.parse_args(argv)
    try:
        text = build(args.status, args.progress or args.status.parent)
    except ReportError as exc:
        print(f"final_report: FAILED: {exc}", file=sys.stderr)
        return 1
    if args.check:
        current = args.out.read_text() if args.out.is_file() else ""
        strip = re.compile(r"^\*Generated by .*$", re.M)
        if strip.sub("", current) != strip.sub("", text):
            print(f"final_report: {args.out} is stale; regenerate it", file=sys.stderr)
            return 1
        print("final_report: up to date")
        return 0
    args.out.write_text(text)
    print(f"final_report: wrote {args.out} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
