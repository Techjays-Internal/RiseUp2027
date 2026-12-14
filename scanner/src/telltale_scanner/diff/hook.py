"""``telltale install-hook``: a git post-commit hook that runs ``telltale scan --diff`` in the
background and returns at once (a commit never waits on a scan; DECISIONS.md M08-Q3).

The hook block is marked so re-installing replaces it and an existing hook keeps its own
lines. Output goes to ``.telltale/hook.log``. Telltale's own branch commits use plumbing
(``commit-tree`` + ``update-ref``), which runs no hooks, so the hook never triggers itself.
"""

from __future__ import annotations

import shlex
import stat
import sys
from pathlib import Path

from telltale_scanner.discovery.snapshot import resolve
from telltale_scanner.patch import git_ops

BEGIN = "# >>> telltale post-commit (installed by `telltale install-hook`) >>>"
END = "# <<< telltale post-commit <<<"


def hook_block(repo_path: Path, python: str | None = None) -> str:
    py = shlex.quote(python or sys.executable)
    repo = shlex.quote(str(repo_path))
    log = shlex.quote(str(repo_path / git_ops.TELLTALE_DIR / "hook.log"))
    return "\n".join(
        [
            BEGIN,
            f"mkdir -p {shlex.quote(str(repo_path / git_ops.TELLTALE_DIR))}",
            f"( nohup {py} -m telltale_cli.main scan --diff --yes {repo} >> {log} 2>&1 & ) "
            ">/dev/null 2>&1",
            END,
        ]
    )


def install_hook(path: str | Path, python: str | None = None) -> Path:
    """Write (or refresh) the post-commit hook of the repo containing ``path``."""
    ref = resolve(path, "HEAD")
    hooks = Path(git_ops._git(ref.toplevel, "rev-parse", "--git-path", "hooks").strip())  # noqa: SLF001
    if not hooks.is_absolute():
        hooks = ref.toplevel / hooks
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "post-commit"
    block = hook_block(ref.path, python)
    text = hook.read_text(encoding="utf-8") if hook.is_file() else "#!/bin/sh\n"
    if BEGIN in text and END in text:
        head, _, rest = text.partition(BEGIN)
        _, _, tail = rest.partition(END)
        text = head + block + tail
    else:
        sep = "" if text.endswith("\n") else "\n"
        text = f"{text}{sep}{block}\n"
    hook.write_text(text, encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return hook
