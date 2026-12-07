"""Record exact tool and library versions with every result (reproducibility).

Each result file gets the Python and package versions, the machine type, the git commit and whether the
working tree had uncommitted changes to tracked files (``git_dirty``), so a number can always be traced
back to the code that produced it.
"""
from __future__ import annotations

import contextlib
import importlib.metadata as md
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path

PACKAGES = ("mlx", "mlx-lm", "datasets", "transformers", "torch", "peft", "scikit-learn", "boto3", "gguf",
            "huggingface-hub", "matplotlib")
HERE = Path(__file__).resolve().parent


def _git(*args: str, cwd: Path = HERE) -> str | None:
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def git_state(cwd: Path = HERE) -> dict:
    """Short commit and dirty flag (tracked files only; untracked scratch files do not count)."""
    out = {}
    commit = _git("rev-parse", "--short", "HEAD", cwd=cwd)
    if commit:
        out["git_commit"] = commit
        status = _git("status", "--porcelain", "--untracked-files=no", cwd=cwd)
        out["git_dirty"] = bool(status)
    return out


def versions() -> dict:
    out = {"python": platform.python_version(), "machine": f"{platform.system()} {platform.machine()}",
           "recorded_at": datetime.now(UTC).isoformat(timespec="seconds")}
    for p in PACKAGES:
        with contextlib.suppress(md.PackageNotFoundError):
            out[p] = md.version(p)
    out.update(git_state())
    return out
