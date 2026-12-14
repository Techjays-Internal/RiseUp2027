"""``telltale scan`` (plugged in through the ``telltale.cli`` entry point, M00-C10).

- ``telltale scan --dry-run <path>``: discover, aggregate, name; print the repo model and
  write nothing to the repo (M07).
- ``telltale scan <path>``: the full graph (M08): plan → patch → verify (fix loop) → commit
  on ``telltale/instrument-<scan_id>``; the report goes to the server or
  ``.telltale/scans/<id>.json``. Exit 0 = instrumented or nothing to do, 1 = error,
  3 = needs a human (verify failed 3 times; nothing committed).
- ``telltale scan --diff [<path>]``: diff scan since the last scan (post-commit hook, CI);
  exit 4 when a regression alert was raised (a Telltale decorator or init() was removed).
  With ``--dry-run``: show what changed and what would happen; write nothing.
- ``telltale install-hook [<path>]``: git post-commit hook that runs the diff scan in the
  background (with ``--yes``: installing the hook is the standing confirmation).

Confirmation gate (H03, DECISIONS.md H03 Q3): before the instrument branch and commit the
scanner shows the planned patch and asks. ``--yes`` commits without asking (automation);
a non-interactive run without ``--yes`` refuses before any work, so nothing is written.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import typer

from telltale_core.config import ConfigError, load_config, overrides_from_pairs

NOT_IMPLEMENTED_EXIT = 2
NEEDS_HUMAN_EXIT = 3
REGRESSION_EXIT = 4


def format_result(result, command: str | None = None) -> str:  # noqa: ANN001 - ScanResult
    model = result.repo_model
    lines = [command] if command else []
    fws = [
        f"{f['name']} {f['version']}" if f.get("version") else f["name"]
        for f in model.get("frameworks", [])
    ]
    lines.append(f"frameworks: {', '.join(fws) or 'none detected'}")
    lines.append(f"session source: {model.get('session_source', 'generated')}")
    eps = result.endpoints
    lines.append(f"endpoints ({len(eps)}):")
    width = max([len(e["name"]) for e in eps] + [10])
    for e in eps:
        flag = "  (needs review)" if e.get("needs_review") else ""
        cats = ", ".join(e.get("data_categories") or [])
        lines.append(
            f"  {e['id']:<10} {e['position']:<8} {e['kind']:<8} {e['name']:<{width}}  "
            f"{cats}{flag}".rstrip()
        )
    gaps = model.get("gaps", [])
    lines.append(f"gaps: {len(gaps)}" + (f" ({'; '.join(gaps)})" if gaps else ""))
    secrets = model.get("secrets", [])
    if secrets:
        lines.append(
            "secrets: "
            + ", ".join(f"{s['type']} in {s['file']}:{s['line']} [{s['hash8']}]" for s in secrets)
        )
    runner = result.runner
    naming = runner.summary("naming")
    fallbacks = sum(1 for e in eps if e.get("needs_review") and e.get("name_source") == "rule")
    if runner.model:
        disc = runner.summary("discovery")["calls"]
        lines.append(
            f"naming: {naming['calls']} LLM calls, {fallbacks} fallbacks | discovery fallback: "
            f"{disc} LLM calls | scan cost ${result.report.cost_usd:.3f} ({runner.model})"
        )
    else:
        lines.append("naming: rule-based names (models.scanner not set) | scan cost $0.000")
    for w in dict.fromkeys(result.state.get("warnings", [])):
        lines.append(f"warning: {w}")
    return "\n".join(lines)


def _arrow(a: float | None, b: float | None) -> str:
    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.2f}"

    return f"{f(a)} → {f(b)}"


def format_instrument(result, command: str | None = None) -> str:  # noqa: ANN001 - ScanResult
    """Summary of a full (or diff) scan, as in the M08 module demo."""
    st, rep = result.state, result.report
    lines = [command] if command else []
    plan = st.get("plan") or {}
    if plan.get("error"):
        lines.append(f"plan: FAILED: {plan['error']}")
    else:
        lines.append(f"plan: {plan.get('summary', 'no changes')}")
    patches = rep.patches
    py = [p for p in patches if p.file.endswith(".py")]
    cfg = [p.file for p in patches if not p.file.endswith(".py")]
    size = (
        f"+{sum(p.added_lines for p in py)} lines, {len(py)} file{'s' if len(py) != 1 else ''}"
        + (f"; config: {', '.join(cfg)}" if cfg else "")
    )
    if rep.branch:
        lines.append(f"patch: branch {rep.branch} ({size})")
    elif rep.status == "no_change":
        lines.append("patch: nothing to change")
    elif patches:
        lines.append(f"patch: not committed ({size})")
    v = rep.verify
    if v is not None:
        smoke = (st.get("verify_details") or {}).get("smoke") or {}
        tests = f"tests {v.tests_passed}/{v.tests_total}" if v.tests_total else "tests none"
        session = "ok" if v.session_ok else ("n/a" if not v.smoke_spans else "MISSING")
        if v.baseline_failures:
            tests += f" ({len(v.baseline_failures)} failing before the patch)"
        lines.append(
            f"verify: AST {'ok' if v.ast_ok else 'FAILED'} | {tests} | smoke spans "
            f"{v.smoke_spans} (session {session}, endpoints "
            f"{v.endpoints_matched}/{v.endpoints_expected}) | attempts {v.attempts}"
            + ("" if smoke.get("entry_ok", True) else " | entry raised")
        )
        for f in v.failures[:6]:
            lines.append(f"  failure: {f}")
    if rep.coverage_before is not None or rep.coverage_after is not None:
        lines.append(f"coverage: {_arrow(rep.coverage_before, rep.coverage_after)}")
    for g in rep.gaps:
        if "left out" in g or "manual span" in g:
            lines.append(f"gap: {g}")
    for a in rep.regression_alerts:
        lines.append(f"REGRESSION: {a}")
    lines.append(f"status: {rep.status} | scan cost ${rep.cost_usd:.3f}")
    h = getattr(result, "harness", None) or {}
    line = harness_line(h)
    if line:
        lines.append(line)
    nxt = h.get("next_action") or {}
    if nxt.get("action") == "retry_with_entry":
        repo = st.get("repo_path") or "<path>"
        lines.append(f"next: telltale scan {repo} --yes --entry {nxt['entry']}")
    if result.local_report is not None:
        if result.import_message is None:
            lines.append(f"report: {result.local_report} (imported into the server)")
        else:
            lines.append(f"report: {result.local_report} ({result.import_message})")
            from telltale_scanner.patch.publish import import_hint  # noqa: PLC0415

            lines.append(f"  {import_hint(_settings_of(result), result.local_report)}")
    for w in dict.fromkeys(st.get("warnings", [])):
        lines.append(f"warning: {w}")
    return "\n".join(lines)


def harness_line(h: dict) -> str | None:
    """H03: the run's guards against their config caps, one line (``docs/harness/``)."""
    g = h.get("guard") or {}
    caps = g.get("caps") or {}
    if not caps:
        return None
    c = h.get("costs") or {}
    parts = [
        f"harness: steps {g.get('steps', 0)}/{caps.get('max_steps')}",
        f"cost ${c.get('cost_usd', 0.0):.3f}/${caps.get('max_cost_usd', 0.0):.2f}",
        f"llm calls {c.get('llm_calls', 0)} (retries {c.get('retries', 0)}, "
        f"repairs {c.get('repairs', 0)})",
    ]
    if c.get("wall_s") is not None:
        parts.append(f"{c['wall_s']:.1f}s")
    if h.get("confirmation"):
        parts.append(f"write: {h['confirmation']}")
    if h.get("stop_reason"):
        parts.append(f"STOPPED: {h['stop_reason']}")
    return " | ".join(parts)


def _settings_of(result):  # noqa: ANN001, ANN202
    from telltale_core.config import load_config  # noqa: PLC0415

    return getattr(result, "settings", None) or load_config()


def scan(
    path: Path | None = typer.Argument(  # noqa: B008
        None, help="Repo (or folder inside a repo) to scan"
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Discover and name; write nothing"),
    diff: bool = typer.Option(False, "--diff", help="Diff scan since the last scan"),
    commit: str = typer.Option("HEAD", "--commit", help="Commit to scan"),
    mode: str = typer.Option("full", "--mode", help="full | diff | targeted"),
    files: list[str] = typer.Option([], "--file", help="Files for diff/targeted scans"),  # noqa: B008
    entry: str | None = typer.Option(
        None, "--entry", help="Entry point for init(): file.py or file.py:function"
    ),
    config: str | None = typer.Option(None, "--config", help="Path to telltale.config.yaml"),
    set_: list[str] = typer.Option([], "--set", help="Override a setting: section.key=value"),  # noqa: B008
    as_json: bool = typer.Option(False, "--json", help="Print the scan report as JSON"),
    report: Path | None = typer.Option(  # noqa: B008
        None, "--report", help="Also write the scan report JSON here"
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Commit the instrument branch without asking (automation)"
    ),
) -> None:
    """Scan a repo: discover, name, patch on a branch and verify (--dry-run: discover only)."""
    if path is None and diff:
        path = Path.cwd()
    if path is None:
        typer.echo("error: missing repo path (telltale scan <path>)", err=True)
        raise typer.Exit(1)
    from telltale_scanner.graph import ScanError, run_scan  # noqa: PLC0415 - heavy imports

    try:
        settings = load_config(config, overrides_from_pairs(set_))
    except ConfigError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    confirm = None if dry_run else confirmation(yes)
    if diff:
        _diff_scan(path, settings, dry_run, as_json, report, confirm)
        return
    try:
        result = run_scan(
            path,
            commit=commit,
            mode=mode,
            files=files or None,
            settings=settings,
            dry_run=dry_run,
            instrument=not dry_run,
            entry=entry,
            confirm=confirm,
        )
    except ScanError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    result.settings = settings  # type: ignore[attr-defined]
    if report is not None:
        report.write_text(result.report.model_dump_json(indent=1), encoding="utf-8")
    if as_json:
        typer.echo(json.dumps(json.loads(result.report.model_dump_json()), indent=1))
    elif dry_run:
        typer.echo(format_result(result))
    else:
        typer.echo(format_instrument(result, f"telltale scan {path}"))
    if not dry_run:
        status = result.report.status
        if status == "needs_human":
            raise typer.Exit(NEEDS_HUMAN_EXIT)
        if status == "failed":
            raise typer.Exit(1)


def _change_line(c: dict, state: dict, verified: bool) -> str:  # noqa: C901
    ep, name = c.get("endpoint_id"), c.get("name") or ""
    change = c["change"]
    if change == "added":
        steps = (state.get("plan") or {}).get("steps", [])
        decorated = any(
            s["action"] == "add_decorator" and s.get("endpoint_id") == ep for s in steps
        ) and f"{c['location']['file']}:{c['location']['symbol']}" not in (
            (state.get("patch") or {}).get("excluded", [])
        )
        layer = next((e.get("layer") for e in state.get("named", []) if e["id"] == ep), "L3")
        if decorated:
            how = "decorated, verified" if verified else "decorated, NOT verified"
        elif layer in ("L1", "L2"):
            how = "captured by init() instrumentation"
        elif layer == "L4":
            how = "captured by hooks"
        else:
            how = "needs review (no function to decorate)"
        return f"new endpoint {ep} {name} → {how}"
    if change == "code_changed":
        what = "renamed" if c.get("renamed") else "name locked"
        return f"changed endpoint {ep} {name} (code {c['old_hash']} → {c['new_hash']}) → {what}"
    if change in ("renamed", "moved"):
        old, new = c["old_location"], c["location"]
        return (
            f"{change} endpoint {ep}: {old['file']}:{old['symbol']} → "
            f"{new['file']}:{new['symbol']} (ID kept, {c.get('matched_by')})"
        )
    if change == "removed":
        return f"removed endpoint {ep} {name}"
    return f"REGRESSION: {c.get('detail')}"


def format_diff(res, path: Path, dry_run: bool) -> str:  # noqa: ANN001 - DiffResult
    from telltale_scanner.patch.publish import scans_recorded  # noqa: PLC0415

    cmd = f"telltale scan --diff{' --dry-run' if dry_run else ''} {path}"
    lines = [cmd]
    plan = res.plan
    if plan.action == "no_change":
        lines.append(f"diff: no change ({plan.reason}) in {res.elapsed_s:.1f}s")
    elif plan.action == "full":
        lines.append(f"diff: {plan.reason}")
    else:
        ctx = plan.context
        n = len(ctx.changed) + len(ctx.deleted)
        lines.append(
            f"diff: {n} file{'s' if n != 1 else ''} changed (+importers: {len(ctx.importers)})"
        )
    st = res.state
    verified = res.report.status == "succeeded" and bool(
        res.report.verify and res.report.verify.passed
    )
    for c in st.get("diff_changes") or []:
        if c["change"] != "regression":
            lines.append(_change_line(c, st, verified))
    if res.scan is not None and not dry_run:
        body = format_instrument(res.scan).splitlines()
        lines += [ln for ln in body if not ln.startswith("REGRESSION")]
    elif res.scan is not None:
        lines.append("dry run: nothing patched, nothing written")
    for a in res.report.regression_alerts or st.get("regression_alerts") or []:
        lines.append(f"REGRESSION: {a}")
    if not dry_run:
        if res.scan is None and res.local_report is not None:
            lines.append(f"status: {res.report.status} | report: {res.local_report}")
        repo = Path(st.get("repo_path") or path)
        lines.append(f"timeline: {scans_recorded(repo)} scans recorded")
    return "\n".join(lines)


def confirmation(yes: bool, interactive: bool | None = None) -> Any:
    """The run's confirmation gate (H03-T04): ``--yes`` → auto-confirm; a terminal → show
    the planned patch and ask; otherwise refuse before any work."""
    from telltale_scanner.harness import confirm as gate  # noqa: PLC0415

    if yes:
        return gate.AutoConfirm("--yes")
    if interactive is None:
        interactive = sys.stdin.isatty()
    if not interactive:
        return gate.Refuse(
            "telltale scan writes a branch and a commit (telltale/instrument-<scan_id>); "
            "this run is not interactive, so pass --yes to allow it (or --dry-run to preview)"
        )

    def ask(preview: Any) -> bool:
        typer.echo(preview.render())
        return typer.confirm("Create the branch and commit?", default=False)

    return ask


def _diff_scan(  # noqa: PLR0913
    path: Path,
    settings,  # noqa: ANN001
    dry_run: bool,
    as_json: bool,
    report: Path | None,
    confirm: Any = None,
) -> None:
    from telltale_scanner.diff.diffscan import run_diff_scan  # noqa: PLC0415
    from telltale_scanner.graph import ScanError  # noqa: PLC0415

    try:
        res = run_diff_scan(path, settings=settings, dry_run=dry_run, confirm=confirm)
    except ScanError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    if res.scan is not None:
        res.scan.settings = settings
    if report is not None:
        report.write_text(res.report.model_dump_json(indent=1), encoding="utf-8")
    if as_json:
        typer.echo(json.dumps(json.loads(res.report.model_dump_json()), indent=1))
    else:
        typer.echo(format_diff(res, path, dry_run))
    status = res.report.status
    if status == "failed":
        raise typer.Exit(1)
    if status == "needs_human":
        raise typer.Exit(NEEDS_HUMAN_EXIT)
    if res.report.regression_alerts or res.state.get("regression_alerts"):
        raise typer.Exit(REGRESSION_EXIT)


def install_hook(
    path: Path = typer.Argument(Path("."), help="Repo to watch"),  # noqa: B008
) -> None:
    """Install a git post-commit hook that runs `telltale scan --diff` in the background."""
    from telltale_scanner.diff.hook import install_hook as _install  # noqa: PLC0415
    from telltale_scanner.discovery.snapshot import SnapshotError  # noqa: PLC0415

    try:
        hook = _install(path)
    except SnapshotError as exc:
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"installed {hook}: each commit starts `telltale scan --diff` in the background")
    typer.echo(f"log: {path.resolve() / '.telltale' / 'hook.log'}")
