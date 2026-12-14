#!/usr/bin/env python3
"""Mirror project Markdown docs into the Obsidian vault and keep a wikilink index.

Usage:
  sync_docs_to_obsidian.py            # hook mode: reads Claude Code hook JSON on stdin, syncs that one file
  sync_docs_to_obsidian.py --all      # full resync of every project .md doc (used by the Stop hook)

Every .md file in the project outside the vault (and outside ignored dirs) is copied to
notes/Riseup/Project-Docs/<name>.md with a "mirrored from" banner, and
notes/Riseup/Project-Docs.md is regenerated with a [[wikilink]] to each copy.
Never raises: a sync failure must never block Claude.
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VAULT = ROOT / "notes" / "Riseup"
MIRROR_DIR = VAULT / "Project-Docs"
INDEX = VAULT / "Project-Docs.md"
IGNORED_DIRS = {"notes", ".claude", ".git", ".venv", "venv", "node_modules", "data_store", "traces", "__pycache__"}
IGNORED_FILES = {"CLAUDE.md"}
FM_RE = re.compile(r"\A---\n.*?\n---\n?", re.S)


def is_project_doc(path: Path) -> bool:
    try:
        rel = path.resolve().relative_to(ROOT)
    except ValueError:
        return False
    if path.suffix.lower() != ".md" or rel.name in IGNORED_FILES:
        return False
    return not any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts[:-1])


def mirror_name(rel: Path) -> str:
    # Unique filenames keep their stem; when several docs share a filename
    # (e.g. examples/ex01/expected.md, examples/ex02/expected.md) the mirror
    # name is built from the relative path so none overwrite each other.
    stems = [p.resolve().relative_to(ROOT).stem for p in all_docs()]
    if stems.count(rel.stem) <= 1:
        return rel.stem
    return "-".join(rel.with_suffix("").parts)


def title_of(text: str, fallback: str) -> str:
    for line in FM_RE.sub("", text).splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def sync_one(path: Path) -> None:
    rel = path.resolve().relative_to(ROOT)
    text = path.read_text(encoding="utf-8")
    body = FM_RE.sub("", text, count=1)
    today = dt.date.today().isoformat()
    out = (
        "---\n"
        "tags:\n  - rise-up-2027\n  - standup-copilot\n  - project-doc\n"
        f"source: \"{rel.as_posix()}\"\n"
        f"updated: {today}\n"
        "---\n\n"
        f"> [!info] Mirrored from `{rel.as_posix()}` — edit the source file, not this copy.\n"
        "> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]\n\n"
        + body.lstrip("\n")
    )
    MIRROR_DIR.mkdir(parents=True, exist_ok=True)
    target = MIRROR_DIR / f"{mirror_name(rel)}.md"
    if not target.exists() or target.read_text(encoding="utf-8") != out:
        target.write_text(out, encoding="utf-8")


def remove_orphans() -> None:
    if not MIRROR_DIR.exists():
        return
    for mirror in MIRROR_DIR.glob("*.md"):
        m = re.search(r'^source: "(.+)"$', mirror.read_text(encoding="utf-8"), re.M)
        if not m:
            continue
        src = ROOT / m.group(1)
        # Drop mirrors whose source is gone, or whose name no longer matches
        # the source's current mirror name (e.g. after a filename collision).
        if not src.exists() or mirror.stem != mirror_name(Path(m.group(1))):
            mirror.unlink()


def write_index() -> None:
    rows = []
    for mirror in sorted(MIRROR_DIR.glob("*.md")) if MIRROR_DIR.exists() else []:
        text = mirror.read_text(encoding="utf-8")
        m = re.search(r'^source: "(.+)"$', text, re.M)
        src = m.group(1) if m else "?"
        rows.append(f"- [[Project-Docs/{mirror.stem}|{title_of(text, mirror.stem)}]] — `{src}`")
    today = dt.date.today().isoformat()
    created = today
    if INDEX.exists():
        m = re.search(r"^created: (\S+)$", INDEX.read_text(encoding="utf-8"), re.M)
        created = m.group(1) if m else today
    out = (
        "---\n"
        "tags:\n  - rise-up-2027\n  - standup-copilot\n  - moc\n"
        f"created: {created}\n"
        f"updated: {today}\n"
        "---\n\n"
        "# Project Docs\n\n"
        "> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]]\n\n"
        "Every Markdown draft and document in the project repo (specs, plans, README, DECISIONS, …), "
        "mirrored automatically by a Claude Code hook. Edit the source files; the copies are overwritten.\n\n"
        + ("\n".join(rows) if rows else "_No project docs yet._")
        + "\n"
    )
    if not INDEX.exists() or INDEX.read_text(encoding="utf-8") != out:
        INDEX.write_text(out, encoding="utf-8")


def all_docs():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".")]
        for f in filenames:
            p = Path(dirpath) / f
            if is_project_doc(p):
                yield p


def main() -> None:
    if "--all" in sys.argv:
        for p in all_docs():
            sync_one(p)
    else:
        data = json.load(sys.stdin)
        ti = data.get("tool_input") or {}
        tr = data.get("tool_response") or {}
        fp = ti.get("file_path") or (tr.get("filePath") if isinstance(tr, dict) else None)
        if not fp:
            return
        p = Path(fp)
        if not (p.exists() and is_project_doc(p)):
            return
        sync_one(p)
    remove_orphans()
    write_index()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never block Claude on a sync failure
        print(f"obsidian doc sync skipped: {e}", file=sys.stderr)
    sys.exit(0)
