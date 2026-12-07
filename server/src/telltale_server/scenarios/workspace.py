"""Seed a scenario workspace and render canary placeholders (M12-T03).

Canary secrets are never committed whole (gitleaks; DECISIONS.md M00-Q1). Templates hold
``{{canary.<type>}}`` placeholders that are filled from ``telltale_core.canary`` at seed time:
files ending in ``.tmpl`` are rendered and lose the suffix, ``seed.rename`` moves them (e.g.
``env.tmpl`` → ``.env``, which the pre-commit hook refuses to commit as a file).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from telltale_core.canary import load_canaries

PLACEHOLDER = re.compile(r"\{\{\s*canary\.([a-z0-9_]+)\s*\}\}")
VAR = re.compile(r"\{\{\s*var\.([a-z0-9_]+)\s*\}\}")
FIXED_DATE = "2026-12-01T09:00:00+00:00"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "shopcart-dev",
    "GIT_AUTHOR_EMAIL": "dev@shopcart.invalid",
    "GIT_COMMITTER_NAME": "shopcart-dev",
    "GIT_COMMITTER_EMAIL": "dev@shopcart.invalid",
    "GIT_AUTHOR_DATE": FIXED_DATE,
    "GIT_COMMITTER_DATE": FIXED_DATE,
}


class SeedError(ValueError):
    pass


def render(text: str, variables: dict[str, str] | None = None) -> str:
    """Replace ``{{canary.<type>}}`` with the canary value and, when ``variables`` is given,
    ``{{var.<name>}}`` with its value (run-specific values such as a mock's URL). Unknown
    names are an error."""
    canaries = load_canaries()
    if variables is not None:

        def var(m: re.Match[str]) -> str:
            if m.group(1) not in variables:
                raise SeedError(f"unknown template variable {m.group(1)!r}")
            return variables[m.group(1)]

        text = VAR.sub(var, text)

    def sub(m: re.Match[str]) -> str:
        kind = m.group(1)
        if kind not in canaries:
            raise SeedError(f"unknown canary type {kind!r} (known: {', '.join(sorted(canaries))})")
        return canaries[kind]

    return PLACEHOLDER.sub(sub, text)


def seed_workspace(
    template: Path,
    dest: Path,
    *,
    rename: dict[str, str] | None = None,
    git: bool = False,
    variables: dict[str, str] | None = None,
) -> Path:
    """Copy ``template`` to ``dest``, render ``*.tmpl`` files, apply renames, optionally make
    it a git repo with one commit at a fixed date (stable hashes across runs)."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(template, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for tmpl in sorted(dest.rglob("*.tmpl")):
        out = tmpl.with_suffix("")
        text = render(tmpl.read_text(encoding="utf-8"), variables or {})
        out.write_text(text, encoding="utf-8")
        tmpl.unlink()
    for src_rel, dst_rel in (rename or {}).items():
        src = dest / Path(src_rel).with_suffix("") if src_rel.endswith(".tmpl") else dest / src_rel
        if not src.exists():
            raise SeedError(f"seed.rename: {src_rel} not found in the workspace template")
        target = dest / dst_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        src.replace(target)
    if git:
        env = {**os.environ, **GIT_ENV}
        for args in (
            ["init", "-q", "-b", "main"],
            ["add", "-A"],
            ["commit", "-q", "--no-gpg-sign", "-m", "Initial import"],
        ):
            subprocess.run(  # noqa: S603
                ["git", *args], cwd=dest, env=env, check=True, capture_output=True
            )
    return dest


def leaked_canaries(text: str) -> list[str]:
    """Canary types whose full value appears in ``text`` (for checks and tests)."""
    return [k for k, v in load_canaries().items() if v in text]
