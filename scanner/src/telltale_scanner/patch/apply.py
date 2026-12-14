"""Apply a plan to a copy of the snapshot (never to the user's working tree).

``apply_plan`` copies the snapshot to a fresh attempt directory, makes the planned edits
there and returns the per-file unified diffs. The target repo is only touched by the Write
node, which commits the patched files onto a new branch (``git_ops``).
"""

from __future__ import annotations

import difflib
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from telltale_core.manifest import Manifest, save_manifest
from telltale_core.models import FilePatch
from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.patch import config_edits, locate, parse_map
from telltale_scanner.patch.cst_edits import FileEdits, patch_source
from telltale_scanner.writer import MANIFEST_FILE

ALLOWED_CONFIG_FILES = (
    MANIFEST_FILE,
    ".env.example",
    "pyproject.toml",
    "requirements.txt",
)


def copy_tree(src: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def excluded(exclude: set[tuple[str, str | None]], file: str, symbol: str | None) -> bool:
    """Fix-loop exclusions: ``(file, symbol)``, ``(file, "*")`` or ``("*", "*")``."""
    return bool({(file, symbol), (file, "*"), ("*", "*")} & exclude)


def file_edits(
    steps: list[dict[str, Any]], parsers: dict[str, Any], exclude: set[tuple[str, str | None]]
) -> dict[str, FileEdits]:
    by_file: dict[str, FileEdits] = defaultdict(FileEdits)
    for s in steps:
        if s["action"] not in ("add_init", "add_decorator") or not s.get("file"):
            continue
        if s["action"] == "add_decorator" and excluded(exclude, s["file"], s.get("symbol")):
            continue
        e = by_file[s["file"]]
        if s["action"] == "add_init":
            e.init_where, e.init_symbol = s["where"], s.get("symbol")
        else:
            name = parse_map.parser_name(s["symbol"])
            e.decorators[s["symbol"]] = {
                "endpoint": s["endpoint_id"],
                "kind": s.get("kind"),
                "parse": name if s.get("parse") and name in parsers else None,
            }
    return dict(by_file)


def unified(a: str, b: str, file: str) -> FilePatch:
    lines = list(
        difflib.unified_diff(
            a.splitlines(keepends=True), b.splitlines(keepends=True), f"a/{file}", f"b/{file}"
        )
    )
    added = sum(1 for ln in lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in lines if ln.startswith("-") and not ln.startswith("---"))
    return FilePatch(file=file, added_lines=added, removed_lines=removed, diff="".join(lines))


def diff_trees(base: Path, patched: Path, files: list[str]) -> list[FilePatch]:
    out = []
    for f in sorted(set(files)):
        a = (base / f).read_text(encoding="utf-8") if (base / f).is_file() else ""
        b = (patched / f).read_text(encoding="utf-8") if (patched / f).is_file() else ""
        if a != b:
            out.append(unified(a, b, f))
    return out


def apply_plan(
    snapshot: Path,
    dest: Path,
    steps: list[dict[str, Any]],
    manifest: Manifest,
    *,
    otlp_endpoint: str,
    runner: LLMRunner | None = None,
    feedback: dict[str, Any] | None = None,
    history: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Copy ``snapshot`` to ``dest`` and apply ``steps``. Returns a JSON-able result.

    ``history`` (H03): earlier fix-loop attempts, already fitted to the prompt token budget
    (``harness.context.fit_history``); passed to the parse-mapping prompt."""
    feedback = feedback or {}
    exclude = {(f, s) for f, s in feedback.get("exclude", [])}
    copy_tree(snapshot, dest)
    warnings: list[str] = []

    # parse= mappings first: the decorator names its mapping
    targets = []
    for s in steps:
        if s["action"] == "add_decorator" and s.get("parse"):
            if excluded(exclude, s["file"], s["symbol"]):
                continue
            fn = locate.function_in_file(snapshot / s["file"], s["symbol"])
            if fn is not None:
                targets.append((s, fn, snapshot / s["file"]))
    # fields that didn't validate are dropped; kept in parse_records (report), not warnings
    parsers, parse_records = parse_map.generate(
        targets, runner, feedback.get("drop_parse"), history=history
    )

    applied: list[str] = []
    changed: list[str] = []
    for file, edits in file_edits(steps, parsers, exclude).items():
        path = dest / file
        source = path.read_text(encoding="utf-8")
        new, done = patch_source(source, edits)
        if new != source:
            path.write_text(new, encoding="utf-8")
            changed.append(file)
        applied += [f"{file}:{d}" for d in done]

    actions = {s["action"] for s in steps}
    if "add_dependency" in actions:
        try:
            dep = config_edits.add_dependency(dest)
        except ValueError as exc:
            warnings.append(str(exc))
            dep = None
        if dep:
            changed.append(dep)
            applied.append(f"{dep}:dependency")
    if "env_example" in actions and (env := config_edits.add_env_example(dest, otlp_endpoint)):
        changed.append(env)
        applied.append(f"{env}:env")
    if "write_manifest" in actions:
        merged = dict(manifest.parsers)
        merged.update({k: v for k, v in parsers.items()})
        final = manifest.model_copy(update={"parsers": merged})
        save_manifest(dest / MANIFEST_FILE, final)
        changed.append(MANIFEST_FILE)
    patches = diff_trees(snapshot, dest, changed)
    left_out = [
        f"{s['file']}:{s['symbol']}"
        for s in steps
        if s["action"] == "add_decorator" and excluded(exclude, s["file"], s.get("symbol"))
    ]
    return {
        "applied_feedback": {k: v for k, v in feedback.items() if k != "errors"},
        "excluded": left_out,
        "dir": str(dest),
        "patches": [p.model_dump(mode="json") for p in patches],
        "parsers": {k: v.model_dump(mode="json", exclude_none=True) for k, v in parsers.items()},
        "parse_records": parse_records,
        "applied": applied,
        "warnings": warnings,
    }
