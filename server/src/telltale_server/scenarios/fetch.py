"""Fetch pinned target snapshots (M12-T01): ``scripts/fetch_targets.py``.

Each target is cloned at its pinned commit into ``fixtures/targets/<id>/src`` (gitignored),
its license file is checked, and ``fixtures/targets/<id>/SNAPSHOT.md`` (committed) records the
commit, license and date. ``fixtures/targets/LICENSES.md`` collects every result. A target
with a non-permissive or missing license is refused unless ``allow_license: true`` with a
reason. One failing target never stops the others.
"""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from telltale_server.scenarios.paths import repo_root
from telltale_server.scenarios.targets import PERMISSIVE_LICENSES, Registry, Target

GIT_TIMEOUT_S = 300


class FetchError(RuntimeError):
    """A target could not be fetched; the message says why."""


@dataclass
class FetchResult:
    id: str
    ok: bool
    commit: str | None = None
    declared: str | None = None
    detected: str | None = None
    license_file: str | None = None
    verdict: str = ""
    error: str | None = None
    skipped: bool = False  # already at the pinned commit


def detect_license(text: str) -> str | None:
    """SPDX id of a license text (the common permissive ones), else None."""
    t = " ".join(text.split()).lower()
    if "permission is hereby granted, free of charge" in t:
        return "MIT"
    if "apache license" in t and "version 2.0" in t:
        return "Apache-2.0"
    if "redistribution and use in source and binary forms" in t:
        return "BSD-3-Clause" if "neither the name" in t else "BSD-2-Clause"
    if "permission to use, copy, modify, and/or distribute this software" in t:
        return "ISC"
    if "this is free and unencumbered software released into the public domain" in t:
        return "Unlicense"
    if "gnu affero general public license" in t:
        return "AGPL-3.0"
    if "gnu lesser general public license" in t:
        return "LGPL"
    if "gnu general public license" in t:
        return "GPL"
    return None


def _git(*args: str, cwd: Path | None = None, timeout: int = GIT_TIMEOUT_S) -> str:
    try:
        proc = subprocess.run(  # noqa: S603
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={"GIT_TERMINAL_PROMPT": "0", "PATH": _path()},
        )
    except subprocess.TimeoutExpired:
        raise FetchError(f"git {args[0]} timed out after {timeout}s") from None
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip().splitlines()
        raise FetchError(f"git {args[0]} failed: {msg[-1] if msg else proc.returncode}")
    return proc.stdout.strip()


def _path() -> str:
    import os

    return os.environ.get("PATH", "/usr/bin:/bin:/usr/local/bin")


def _head(dest: Path) -> str | None:
    if not (dest / ".git").exists():
        return None
    try:
        return _git("rev-parse", "HEAD", cwd=dest)
    except FetchError:
        return None


def clone_at(url: str, commit: str, dest: Path) -> str:
    """Clone ``url`` at ``commit`` into ``dest``; returns HEAD (checked against ``commit``)."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    _git("init", "-q", cwd=dest)
    _git("remote", "add", "origin", url, cwd=dest)
    try:
        _git("fetch", "-q", "--depth", "1", "origin", commit, cwd=dest)
    except FetchError as first:
        # Some servers refuse fetching by SHA; fall back to a full fetch of all refs.
        try:
            _git("fetch", "-q", "--tags", "origin", cwd=dest)
        except FetchError:
            shutil.rmtree(dest, ignore_errors=True)
            raise first from None
        _git("checkout", "-q", "--detach", commit, cwd=dest)
    else:
        _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=dest)
    head = _git("rev-parse", "HEAD", cwd=dest)
    if head != commit:
        raise FetchError(f"HEAD {head} does not match pinned commit {commit}")
    return head


def license_verdict(target: Target, detected: str | None) -> tuple[bool, str]:
    """(allowed, verdict text) for a target given the detected license."""
    ok = detected is not None and detected in PERMISSIVE_LICENSES and detected == target.license
    if ok:
        return True, f"permissive ({detected})"
    why = (
        "no license file found"
        if detected is None and target.license not in PERMISSIVE_LICENSES
        else f"license {detected or 'unknown'} (declared {target.license}) is not a "
        "matching permissive license"
    )
    if target.allow_license:
        return True, f"allowed by override: {target.allow_license_reason} ({why})"
    return False, f"refused: {why}; set allow_license: true with a reason to fetch anyway"


def check_local(target: Target, root: Path) -> FetchResult:
    """A local (in-repo, ours) target: nothing to clone; check the source and its notice file
    and record the source digest as the pin."""
    src = target.src_dir(root)
    res = FetchResult(id=target.id, ok=False, declared=target.license, skipped=True)
    if not src.is_dir():
        res.error = f"{target.id}: local source missing at {src}"
        res.verdict = "missing"
        return res
    notice = src / target.license_file
    if not notice.is_file():
        res.error = f"{target.id}: {target.license_file} missing in the local source"
        res.verdict = "refused: no licence/notice file"
        return res
    res.ok = True
    res.commit = target.pin(root)
    res.license_file = target.license_file
    res.detected = target.license
    res.verdict = "ours (in-repo, written for the demo; D-12)"
    write_snapshot(target, res, root)
    return res


def fetch_target(target: Target, root: Path | None = None, *, force: bool = False) -> FetchResult:
    root = root or repo_root()
    if target.local:
        return check_local(target, root)
    assert target.repo_url and target.commit  # schema guarantees both for git targets
    dest = target.src_dir(root)
    res = FetchResult(id=target.id, ok=False, declared=target.license)
    if not target.permissive and not target.allow_license:
        res.verdict = (
            f"refused: declared license {target.license} is not permissive; "
            "set allow_license: true with a reason to fetch anyway"
        )
        res.error = res.verdict
        return res
    try:
        if not force and _head(dest) == target.commit:
            res.skipped = True
        else:
            clone_at(target.repo_url, target.commit, dest)
    except FetchError as exc:
        res.error = f"{target.id}: cannot fetch {target.repo_url}: {exc}"
        res.verdict = "fetch failed"
        return res
    res.commit = target.commit
    base = dest / target.subdir if target.subdir else dest
    lic = _find_license(dest, base, target.license_file)
    res.license_file = str(lic.relative_to(dest)) if lic else None
    text = lic.read_text(encoding="utf-8", errors="replace") if lic else None
    res.detected = detect_license(text) if text is not None else None
    allowed, res.verdict = license_verdict(target, res.detected)
    if not allowed:
        shutil.rmtree(dest, ignore_errors=True)
        res.error = f"{target.id}: {res.verdict}"
        return res
    res.ok = True
    write_snapshot(target, res, root)
    return res


def _find_license(dest: Path, base: Path, name: str) -> Path | None:
    for folder in (base, dest):
        for cand in (name, "LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
            p = folder / cand
            if p.is_file():
                return p
    return None


def write_snapshot(target: Target, res: FetchResult, root: Path) -> Path:
    path = root / "fixtures" / "targets" / target.id / "SNAPSHOT.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    if target.local:
        path.write_text(
            f"# {target.display_name} snapshot\n\n"
            "Written by `scripts/fetch_targets.py`. This target is **ours**: its source lives in\n"
            "this repo under `src/` and was written for the Telltale demo (DECISIONS.md D-12).\n"
            "Nothing is fetched; the pin is the sha256 digest of the source tree.\n\n"
            "| Field | Value |\n|---|---|\n"
            "| Source | in-repo (`fixtures/targets/" + target.id + "/src`) |\n"
            f"| Digest | `{res.commit}` |\n"
            f"| License | {target.license} ({target.license_file}) |\n"
            f"| Verdict | {res.verdict} |\n"
            f"| Checked | {today} |\n",
            encoding="utf-8",
        )
        return path
    path.write_text(
        f"# {target.display_name} snapshot\n\n"
        "Written by `scripts/fetch_targets.py`; the source itself (`src/`) is gitignored and\n"
        "re-fetched at the pinned commit.\n\n"
        "| Field | Value |\n|---|---|\n"
        f"| Repo | {target.repo_url} |\n"
        f"| Ref | {target.ref} |\n"
        f"| Commit | `{target.commit}` |\n"
        f"| Subdir | {target.subdir or '(repo root)'} |\n"
        f"| License | {res.detected or 'none'} (declared {target.license}) |\n"
        f"| License file | {res.license_file or '-'} |\n"
        f"| Verdict | {res.verdict} |\n"
        f"| Fetched | {today} |\n",
        encoding="utf-8",
    )
    return path


def write_licenses(registry: Registry, results: list[FetchResult], root: Path) -> Path:
    by_id = {r.id: r for r in results}
    today = dt.date.today().isoformat()
    lines = [
        "# Demo target licenses",
        "",
        "Written by `scripts/fetch_targets.py` from the license file in each pinned snapshot.",
        "Fetch refuses a non-permissive or missing license unless the target sets",
        "`allow_license: true` with `allow_license_reason` (M12-T01-B1).",
        "",
        "| Target | Status | Repo | Commit | Declared | Detected | File | Verdict | Checked |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in registry.targets:
        r = by_id.get(t.id)
        if r is None:
            continue
        repo = t.repo_url or f"in-repo `fixtures/targets/{t.id}/src`"
        pin = (t.commit or r.commit or "")[:12]
        lines.append(
            f"| {t.id} | {t.status} | {repo} | `{pin}` ({t.ref}) | {t.license} "
            f"| {r.detected or '-'} | {r.license_file or '-'} | {r.verdict} | {today} |"
        )
    path = root / "fixtures" / "targets" / "LICENSES.md"
    extra = path.with_name("LICENSES.notes.md")
    if extra.is_file():
        lines += ["", extra.read_text(encoding="utf-8").strip()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def fetch_all(
    registry: Registry,
    ids: list[str] | None = None,
    root: Path | None = None,
    *,
    force: bool = False,
    licenses_file: bool = True,
) -> list[FetchResult]:
    root = root or repo_root()
    chosen = [registry.get(i) for i in ids] if ids else registry.targets
    results = [fetch_target(t, root, force=force) for t in chosen]
    if licenses_file and not ids:
        write_licenses(registry, results, root)
    return results
