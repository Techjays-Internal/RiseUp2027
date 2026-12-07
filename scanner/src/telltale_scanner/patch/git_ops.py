"""Git operations on the TARGET repo: dirty check and an atomic commit onto a new branch.

The commit is built with plumbing (a private index file, ``hash-object``, ``write-tree``,
``commit-tree``) and published with one ``update-ref`` that refuses to overwrite an existing
branch. The user's working tree, index and current branch are never touched; an interrupted
scan leaves no branch behind (only unreachable objects that ``git gc`` removes).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from telltale_scanner.discovery.snapshot import RepoRef

BRANCH_PREFIX = "telltale/instrument-"
TELLTALE_DIR = ".telltale"  # local scan state; untracked, ignored by the dirty check


class GitError(RuntimeError):
    """A git command failed (message is user-facing)."""


def _git(
    cwd: Path, *args: str, env: dict[str, str] | None = None, input_text: str | None = None
) -> str:
    git = shutil.which("git")
    if git is None:
        raise GitError("git is not installed")
    proc = subprocess.run(
        [git, "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        input=input_text,
        check=False,
        timeout=120,
    )
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args[:2])} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout


def dirty_files(ref: RepoRef) -> list[str]:
    """Tracked files with uncommitted changes (staged or not) under the scanned folder."""
    out = _git(
        ref.toplevel, "status", "--porcelain", "--untracked-files=no", "--", ref.prefix or "."
    )
    return [ln[3:] for ln in out.splitlines() if ln.strip()]


def branch_name(scan_id: str) -> str:
    return f"{BRANCH_PREFIX}{scan_id}"


def branch_exists(ref: RepoRef, branch: str) -> bool:
    try:
        _git(ref.toplevel, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        return True
    except GitError:
        return False


def _ensure_identity(ref: RepoRef) -> dict[str, str]:
    """Use the repo's identity when configured, else a Telltale bot identity for this commit."""
    env: dict[str, str] = {}
    for key, var, default in (
        ("user.name", "GIT_AUTHOR_NAME", "Telltale"),
        ("user.email", "GIT_AUTHOR_EMAIL", "telltale@localhost"),
    ):
        try:
            value = _git(ref.toplevel, "config", key).strip()
        except GitError:
            value = ""
        if not value and not os.environ.get(var):
            env[var] = default
            env[var.replace("AUTHOR", "COMMITTER")] = default
    return env


def commit_files(
    ref: RepoRef,
    base_sha: str,
    patched_dir: Path,
    files: list[str],
    message: str,
    branch: str,
    *,
    publish: bool = True,
) -> str:
    """Commit ``files`` (repo-relative to the scanned folder) from ``patched_dir`` on top of
    ``base_sha`` as a new branch. Returns the commit SHA. Raises ``GitError``."""
    if branch_exists(ref, branch):
        raise GitError(f"branch {branch} already exists")
    with tempfile.TemporaryDirectory(prefix="telltale-index-") as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index"), **_ensure_identity(ref)}
        _git(ref.toplevel, "read-tree", base_sha, env=env)
        for f in sorted(set(files)):
            src = patched_dir / f
            path_in_repo = f"{ref.prefix}/{f}" if ref.prefix else f
            if not src.is_file():
                _git(ref.toplevel, "update-index", "--force-remove", "--", path_in_repo, env=env)
                continue
            blob = _git(ref.toplevel, "hash-object", "-w", "--", str(src)).strip()
            mode = "100755" if os.access(src, os.X_OK) else "100644"
            _git(
                ref.toplevel,
                "update-index",
                "--add",
                "--cacheinfo",
                f"{mode},{blob},{path_in_repo}",
                env=env,
            )
        tree = _git(ref.toplevel, "write-tree", env=env).strip()
        commit = _git(
            ref.toplevel, "commit-tree", tree, "-p", base_sha, input_text=message, env=env
        ).strip()
    if publish:
        publish_branch(ref, branch, commit)
    return commit


def publish_branch(ref: RepoRef, branch: str, commit: str) -> None:
    """Create ``branch`` at ``commit`` in one step (fails if it already exists)."""
    zero = "0" * 40
    _git(ref.toplevel, "update-ref", f"refs/heads/{branch}", commit, zero)


def changed_paths(repo: Path, old: str, new: str = "HEAD") -> list[tuple[str, str, str | None]]:
    """``git diff --name-status -M old..new`` → ``(status, path, old_path)``."""
    out = _git(repo, "diff", "--name-status", "-M", f"{old}..{new}", "--relative")
    rows: list[tuple[str, str, str | None]] = []
    for line in out.splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        status = parts[0][0]
        if status in ("R", "C") and len(parts) >= 3:
            rows.append((status, parts[2], parts[1]))
        elif len(parts) >= 2:
            rows.append((status, parts[1], None))
    return rows


def show_file(repo: Path, commit: str, path: str) -> str | None:
    try:
        return _git(repo, "show", f"{commit}:./{path}")
    except GitError:
        return None


def is_ancestor(repo: Path, old: str, new: str = "HEAD") -> bool:
    try:
        _git(repo, "merge-base", "--is-ancestor", old, new)
        return True
    except GitError:
        return False


def require_clean(ref: RepoRef) -> None:
    """Refuse to patch a repo with uncommitted changes to tracked files (M08-T02-B2)."""
    dirty = dirty_files(ref)
    if dirty:
        listed = ", ".join(dirty[:8]) + (f" (+{len(dirty) - 8} more)" if len(dirty) > 8 else "")
        raise GitError(
            f"the working tree has uncommitted changes ({listed}); commit or stash them first. "
            "Telltale patches a snapshot of HEAD onto a new branch and never touches your "
            "working tree, but it will not instrument code you have not committed."
        )
