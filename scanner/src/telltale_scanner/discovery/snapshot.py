"""Snapshot: export a repo at a commit into a sandbox working directory (read-only on the repo).

``git archive`` writes the tree of one commit to a fresh directory, so the scanned repo's
working tree, index and refs are never touched. Works for a repo root or a sub-folder of a
repo (the sub-folder's tree is exported).
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

from telltale_scanner.discovery.source import list_python_files

MODES = ("full", "diff", "targeted")


class SnapshotError(ValueError):
    """User-facing snapshot error (not a git repo, unknown commit, ...)."""


@dataclass(frozen=True)
class RepoRef:
    path: Path  # the folder that was asked for
    toplevel: Path  # git work tree root
    prefix: str  # path of ``path`` inside the work tree ("" at the root)
    commit_sha: str


def _git(path: Path, *args: str, binary: bool = False) -> subprocess.CompletedProcess:
    git = shutil.which("git")
    if git is None:
        raise SnapshotError("git is not installed")
    return subprocess.run(
        [git, "-C", str(path), *args],
        capture_output=True,
        text=not binary,
        check=False,
        timeout=120,
    )


def resolve(repo_path: str | Path, commit: str = "HEAD") -> RepoRef:
    """Validate the repo and commit. Raises ``SnapshotError`` before anything is written."""
    path = Path(repo_path).expanduser().resolve()
    if not path.is_dir():
        raise SnapshotError(f"repo path does not exist or is not a folder: {path}")
    top = _git(path, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise SnapshotError(f"not a git repository: {path} (run `git init` and commit first)")
    prefix = _git(path, "rev-parse", "--show-prefix").stdout.strip().rstrip("/")
    rev = _git(path, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
    if rev.returncode != 0 or not rev.stdout.strip():
        raise SnapshotError(f"commit not found in {path}: {commit!r}")
    return RepoRef(
        path=path, toplevel=Path(top.stdout.strip()), prefix=prefix, commit_sha=rev.stdout.strip()
    )


def export(ref: RepoRef, dest: Path) -> list[str]:
    """Write the commit's tree to ``dest`` (must not exist); return all Python files."""
    if dest.exists():
        raise SnapshotError(f"snapshot directory already exists: {dest}")
    treeish = f"{ref.commit_sha}:{ref.prefix}" if ref.prefix else ref.commit_sha
    proc = _git(ref.toplevel, "archive", "--format=tar", treeish, binary=True)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        raise SnapshotError(f"git archive failed for {treeish}: {msg[:200]}")
    tmp = dest.with_name(dest.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
            tar.extractall(tmp, filter="data")
        tmp.rename(dest)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return list_python_files(dest)


def select_files(all_files: list[str], mode: str, files: list[str] | None) -> list[str]:
    """Files in scope: all (full) or the given list (diff/targeted), Python only."""
    if mode not in MODES:
        raise SnapshotError(f"unknown scan mode {mode!r} (use one of {', '.join(MODES)})")
    if mode == "full":
        return list(all_files)
    if not files:
        raise SnapshotError(f"{mode} scan needs a file list")
    wanted = {Path(f).as_posix().removeprefix("./") for f in files}
    return [f for f in all_files if f in wanted]
