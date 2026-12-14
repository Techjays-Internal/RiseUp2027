"""Confirmation gate before Telltale writes to a repo (H03-T04, DECISIONS.md H03 Q3).

The scanner patches copies of the repo; the only write to the user's repo is the commit on
``telltale/instrument-<scan_id>``. Before that commit the ``write`` node builds a
``PatchPreview`` (branch, files, line counts, diff excerpt) and asks the run's ``confirm``:

- ``True`` / ``AutoConfirm(reason)``: commit (``--yes``, CI, the replay demo; the reason is
  recorded in the report);
- ``False`` / ``Decline(reason)``: no branch, no commit, the working tree untouched;
- a callable ``(PatchPreview) -> bool``: ask (the CLI's interactive prompt);
- ``Refuse(message)``: refuse before any work (non-interactive CLI run without ``--yes``).

``run_scan(instrument=True)`` requires an explicit ``confirm`` (``None`` is an error), so
every caller decides.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PatchPreview:
    scan_id: str
    branch: str
    files: list[dict[str, Any]] = field(default_factory=list)  # file, added, removed
    status: str = ""
    endpoints: int = 0
    diff_excerpt: str = ""

    @property
    def added(self) -> int:
        return sum(int(f.get("added", 0)) for f in self.files)

    @property
    def removed(self) -> int:
        return sum(int(f.get("removed", 0)) for f in self.files)

    def render(self, max_diff_lines: int = 40) -> str:
        lines = [
            f"Telltale wants to commit the verified patch on branch {self.branch}:",
            f"  {len(self.files)} file(s), +{self.added} -{self.removed} lines, "
            f"{self.endpoints} endpoint(s); verify: {self.status}",
        ]
        lines += [f"  {f['file']}  +{f.get('added', 0)} -{f.get('removed', 0)}" for f in self.files]
        if self.diff_excerpt:
            diff = self.diff_excerpt.splitlines()
            lines.append("  diff (excerpt):")
            lines += [f"    {ln}" for ln in diff[:max_diff_lines]]
            if len(diff) > max_diff_lines:
                lines.append(f"    … {len(diff) - max_diff_lines} more lines")
        lines.append("Your branch and working tree are not touched; only the new branch is.")
        return "\n".join(lines)


@dataclass(frozen=True)
class AutoConfirm:
    reason: str = "confirm=True"

    def __call__(self, preview: PatchPreview) -> bool:
        return True


@dataclass(frozen=True)
class Decline:
    reason: str = "confirm=False"

    def __call__(self, preview: PatchPreview) -> bool:
        return False


@dataclass(frozen=True)
class Refuse:
    message: str


Confirm = bool | AutoConfirm | Decline | Refuse | Callable[[PatchPreview], bool]


def as_callable(confirm: Any) -> Callable[[PatchPreview], bool]:
    if confirm is None:
        return Decline("no confirmation given")
    if confirm is True:
        return AutoConfirm()
    if confirm is False:
        return Decline()
    if isinstance(confirm, Refuse):
        return Decline(confirm.message)
    if callable(confirm):
        return confirm
    raise TypeError(f"confirm must be a bool or a callable, not {type(confirm).__name__}")


def label(confirm: Any) -> str:
    if confirm is None:
        return "no confirmation given"
    if confirm is True or confirm is False:
        return f"confirm={confirm}"
    reason = getattr(confirm, "reason", None)
    if reason:
        return str(reason)
    return "asked"


def ask(confirm: Any, preview: PatchPreview) -> tuple[bool, str]:
    """``(approved, how)``. A confirm callable that raises counts as declined (fail-safe:
    never write without a yes)."""
    fn = as_callable(confirm)
    try:
        ok = bool(fn(preview))
    except Exception as exc:
        return False, f"declined (confirmation failed: {type(exc).__name__})"
    how = label(confirm)
    return ok, (how if ok else f"declined ({how})")
