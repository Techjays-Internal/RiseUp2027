"""Diff scans: keep up with repo updates (``telltale scan --diff``, post-commit hook, CI).

1. Base commit: the instrument commit when it has been merged into HEAD (its changes are
   Telltale's own), else ``last_scanned_sha`` from ``.telltale/state.json``. No state, or a
   base that isn't an ancestor of HEAD → full scan.
2. ``git diff --name-status -M base..HEAD``. Dependency, lock or ``.env.example`` changes
   (other than Telltale's own additions) → full scan. No Python change → "no change" without
   running the graph (fast path, M08-T05-B3).
3. Rescan the changed Python files plus the files that import them (import graph), reconcile
   with the manifest (``reconcile``), then plan → patch → verify → write as a full scan does.
"""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.config import Settings, load_config
from telltale_core.models import AgentAction, AgentReport, ScanReport
from telltale_scanner.diff.imports import importers
from telltale_scanner.diff.reconcile import DiffContext
from telltale_scanner.discovery import snapshot
from telltale_scanner.patch import git_ops, publish
from telltale_scanner.verify import ast_check

DEPENDENCY_FILES = re.compile(
    r"(^|/)(pyproject\.toml|setup\.py|setup\.cfg|Pipfile(\.lock)?|requirements[\w.-]*\.(txt|in)"
    r"|poetry\.lock|uv\.lock|pdm\.lock|[\w.-]+\.lock|\.env\.example)$"
)
TEXT_CONFIG_CHECKED = re.compile(r"(^|/)(pyproject\.toml|requirements[\w.-]*\.txt|\.env\.example)$")


@dataclass
class DiffPlan:
    """What a diff scan will do (decided before any graph node runs)."""

    action: str  # full | diff | no_change
    reason: str
    base_sha: str | None = None
    head_sha: str | None = None
    rows: list[tuple[str, str, str | None]] = field(default_factory=list)
    context: DiffContext | None = None


def _base(repo: Path, state: dict[str, Any] | None, head: str) -> tuple[str | None, str]:
    if not state or not state.get("last_scanned_sha"):
        return None, "no previous scan recorded (.telltale/state.json); running a full scan"
    inst = state.get("instrumented_commit")
    if inst and git_ops.is_ancestor(repo, inst, head):
        return inst, "base: merged Telltale instrument commit"
    last = state["last_scanned_sha"]
    if not git_ops.is_ancestor(repo, last, head):
        return None, f"last scanned commit {last[:12]} is not an ancestor of HEAD; full scan"
    return last, "base: last scanned commit"


def _meaningful_dependency_change(repo: Path, base: str, head: str, path: str) -> bool:
    """False when the only change is Telltale's own (telltale-sdk dep, TELLTALE_ env lines)."""
    if not TEXT_CONFIG_CHECKED.search(path):
        return True
    old = git_ops.show_file(repo, base, path)
    new = git_ops.show_file(repo, head, path)
    if new is None:
        return True
    name = Path(path).name
    key = name if name in (".env.example", "pyproject.toml") else "requirements.txt"
    return bool(ast_check.check_config(key, old, new))


def decide(repo_path: Path, settings: Settings | None = None) -> DiffPlan:
    ref = snapshot.resolve(repo_path, "HEAD")
    head = ref.commit_sha
    state = publish.read_state(ref.path)
    base, why = _base(ref.path, state, head)
    if base is None:
        return DiffPlan("full", why, head_sha=head)
    if base == head:
        return DiffPlan("no_change", "HEAD already scanned", base, head)
    rows = git_ops.changed_paths(ref.path, base, head)
    deps = [
        p
        for st, p, _old in rows
        if DEPENDENCY_FILES.search(p) and _meaningful_dependency_change(ref.path, base, head, p)
    ]
    if deps:
        return DiffPlan(
            "full", f"dependency/config change in {', '.join(deps)}; full scan", base, head, rows
        )
    py = [(st, p, old) for st, p, old in rows if p.endswith(".py") or (old or "").endswith(".py")]
    if not py:
        return DiffPlan(
            "no_change", f"{len(rows)} file(s) changed, no Python code", base, head, rows
        )
    changed = sorted({p for st, p, _ in py if st != "D" and p.endswith(".py")})
    deleted = sorted({p for st, p, _ in py if st == "D"})
    renamed = {old: p for st, p, old in py if st == "R" and old}
    ctx = DiffContext(
        base_sha=base,
        head_sha=head,
        changed=changed,
        importers=[],
        deleted=deleted,
        renamed=renamed,
    )
    return DiffPlan("diff", why, base, head, rows, ctx)


def _no_change_report(
    repo_path: Path, plan: DiffPlan, scan_id: str, started: datetime
) -> ScanReport:
    state = publish.read_state(repo_path) or {}
    report = AgentReport(
        agent="diff",
        started_at=started,
        finished_at=datetime.now(UTC),
        inputs={"base": plan.base_sha, "head": plan.head_sha},
        actions=[AgentAction(action="no_change", reason=plan.reason, file=None)],
    )
    return ScanReport(
        scan_id=scan_id,
        repo_id=state.get("repo_id") or repo_path.name,
        commit_sha=plan.head_sha or "",
        type="diff",
        status="no_change",
        started_at=started,
        finished_at=datetime.now(UTC),
        agent_reports=[report],
    )


AGENT_KINDS = ("llm", "tool", "handoff")


def _anchors(repo: Path, snap: Path, files: set[str], scope: set[str]) -> list[str]:
    """One unchanged file holding a known model/tool endpoint (see ``DiffContext.anchors``)."""
    if not scope:
        return []
    from telltale_core.manifest import ManifestError, load_manifest  # noqa: PLC0415
    from telltale_scanner.writer import MANIFEST_FILE  # noqa: PLC0415

    for path in (snap / MANIFEST_FILE, publish.telltale_dir(repo) / "manifest.yaml"):
        if not path.is_file():
            continue
        try:
            m = load_manifest(path)
        except ManifestError:
            continue
        for e in m.endpoints:
            if (
                e.location is not None
                and e.status == "active"
                and str(e.kind) in AGENT_KINDS
                and e.location.file in files
            ):
                return [] if e.location.file in scope else [e.location.file]
        return []
    return []


@dataclass
class DiffResult:
    plan: DiffPlan
    report: ScanReport
    scan: Any | None = None  # graph ScanResult when the graph ran
    local_report: Path | None = None
    import_message: str | None = None
    elapsed_s: float = 0.0

    @property
    def state(self) -> dict[str, Any]:
        return self.scan.state if self.scan is not None else {}


def run_diff_scan(
    repo_path: str | Path,
    *,
    settings: Settings | None = None,
    scan_id: str | None = None,
    dry_run: bool = False,
    patch_hook: Any = None,
    confirm: Any = None,
) -> DiffResult:
    """Diff scan of ``repo_path`` (raises ``graph.ScanError`` on a bad repo). ``confirm``
    (H03): the confirmation gate passed to ``run_scan`` for the commit (not for dry runs)."""
    from telltale_scanner.graph import ScanError, run_scan  # noqa: PLC0415 - cycle

    t0 = time.monotonic()
    started = datetime.now(UTC)
    settings = settings or load_config()
    scan_id = scan_id or f"sc_{uuid.uuid4().hex[:8]}"
    try:
        plan = decide(Path(repo_path), settings)
    except (snapshot.SnapshotError, git_ops.GitError) as exc:
        raise ScanError(str(exc)) from None
    repo = snapshot.resolve(repo_path, "HEAD").path

    if plan.action == "no_change":
        report = _no_change_report(repo, plan, scan_id, started)
        res = DiffResult(plan=plan, report=report)
        if not dry_run:
            res.local_report = publish.write_report_file(repo, report)
            res.import_message = publish.post_report(settings, report, timeout_s=1.0)
            publish.write_state(repo, last_scanned_sha=plan.head_sha, last_scan_id=scan_id)
        res.elapsed_s = time.monotonic() - t0
        return res

    if plan.action == "full":
        scan = run_scan(
            repo,
            settings=settings,
            scan_id=scan_id,
            dry_run=dry_run,
            instrument=not dry_run,
            patch_hook=patch_hook,
            confirm=None if dry_run else confirm,
        )
        return DiffResult(
            plan=plan,
            report=scan.report,
            scan=scan,
            local_report=getattr(scan, "local_report", None),
            import_message=getattr(scan, "import_message", None),
            elapsed_s=time.monotonic() - t0,
        )

    # diff: rescan changed files + importers (import graph over the HEAD snapshot)
    ctx = plan.context
    assert ctx is not None
    ref = snapshot.resolve(repo, "HEAD")
    from telltale_scanner.graph import _work_dir  # noqa: PLC0415

    work = _work_dir(settings, ref.path, dry_run)
    snap = work / "snapshots" / scan_id
    all_files = snapshot.list_python_files(snap) if snap.is_dir() else snapshot.export(ref, snap)
    ctx.importers = importers(snap, all_files, ctx.changed)
    ctx.anchors = _anchors(repo, snap, set(all_files), set(ctx.scope))
    scope = ctx.scan_files
    scan = run_scan(
        repo,
        mode="diff",
        files=scope or ["__telltale_none__.py"],  # only deletions: reconcile removes them
        settings=settings,
        scan_id=scan_id,
        dry_run=dry_run,
        instrument=not dry_run,
        diff=ctx.to_dict(),
        patch_hook=patch_hook,
        confirm=None if dry_run else confirm,
    )
    if dry_run:  # no plan node ran: reconcile here to show what would change
        from telltale_scanner.graph import ScanContext, diff_reconcile  # noqa: PLC0415

        sctx = ScanContext(settings=settings, work_dir=work, runner=scan.runner, cache=None)  # type: ignore[arg-type]
        rec = diff_reconcile(scan.state, sctx)  # type: ignore[arg-type]
        scan.state["diff_changes"] = rec.changes
        scan.state["regression_alerts"] = rec.regressions
        scan.state["named"] = rec.endpoints
    return DiffResult(
        plan=plan,
        report=scan.report,
        scan=scan,
        local_report=getattr(scan, "local_report", None),
        import_message=getattr(scan, "import_message", None),
        elapsed_s=time.monotonic() - t0,
    )
