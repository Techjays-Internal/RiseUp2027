"""The scanner as a LangGraph state graph with SQLite checkpoints (LLD "Scanner").

M07 nodes::

    snapshot ─┬─ discover_frameworks ──┐
              ├─ discover_call_sites ──┤
              ├─ ... (8 in parallel) ──┼─ discover_fallback → aggregate → name → END
              └─ discover_secrets ─────┘

M08 adds plan → patch → verify → write after ``name``. The graph decides the order, not an
LLM. State is plain JSON-able data so a crashed scan resumes from its last checkpoint
(``resume_scan``). Every node appends an ``AgentReport``.

H03 (Telltale's own harness, ``docs/harness/README.md``): every node runs inside a guard
(``harness.guard.RunGuard``): a step cap and a node-visit cap, a cost cap on LLM calls, and
a loop guard on the fix loop; a tripped guard stops the run cleanly (nothing committed, a
partial report with the reason). Patch and verify failures (killed subprocess, malformed
data) become a clean ``failed`` status with a reason instead of a crash. ``write`` asks the
run's ``confirm`` before creating the instrument branch and commit. Telltale traces itself
(``harness.selfwatch``) and runs its own loop_detector, token_counter and prompt_injection
sensors on that self-trace.
"""

from __future__ import annotations

import json
import operator
import sqlite3
import tempfile
import threading
import time
import tomllib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from telltale_core.config import Settings, load_config
from telltale_core.ids import endpoint_id
from telltale_core.manifest import (
    Manifest,
    ManifestError,
    ParserMapping,
    load_manifest,
    save_manifest,
)
from telltale_core.models import AgentReport, ScanReport
from telltale_core.retry import RetryPolicy
from telltale_scanner.discovery import aggregate, fallback, snapshot
from telltale_scanner.discovery.common import UNKNOWN, DiscoveryContext, agent_report, log
from telltale_scanner.discovery.registry import AGENTS
from telltale_scanner.discovery.source import SourceIndex
from telltale_scanner.harness import confirm as confirm_gate
from telltale_scanner.harness.context import fit_history
from telltale_scanner.harness.costs import cost_breakdown
from telltale_scanner.harness.failures import next_action
from telltale_scanner.harness.guard import RunGuard
from telltale_scanner.harness.selfwatch import SelfWatch, otel_node, self_session
from telltale_scanner.naming.budget import LLMRunner
from telltale_scanner.naming.namer import NameCache, name_endpoints
from telltale_scanner.patch import git_ops, locate, publish
from telltale_scanner.patch.apply import apply_plan, copy_tree
from telltale_scanner.plan import PlanError, plan_scan
from telltale_scanner.verify.coverage import covered_count
from telltale_scanner.verify.runtime import runtime_for
from telltale_scanner.verify.tests_runner import TestRun, run_tests
from telltale_scanner.verify.verifier import MAX_ATTEMPTS, baseline_entry_error, verify_patch
from telltale_scanner.writer import MANIFEST_FILE, build_manifest, build_scan_report, write_manifest


def _merge_dicts(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


def _first(a: str | None, b: str | None) -> str | None:
    return a or b


class ScanState(TypedDict, total=False):
    scan_id: str
    repo_path: str
    commit_sha: str
    mode: Literal["full", "diff", "targeted"]
    requested_files: list[str] | None
    files: list[str]  # all, changed, or one code path
    snapshot_dir: str
    repo_id: str
    started_at: str
    findings: Annotated[dict[str, list[dict[str, Any]]], _merge_dicts]  # per discovery agent
    repo_model: dict[str, Any]  # frameworks, endpoints, session source, gaps
    named: list[dict[str, Any]]  # endpoints with names
    instrument: bool  # M08: plan → patch → verify (→ write) after naming
    entry: str | None  # M08: --entry file[:function] override
    plan: dict[str, Any]  # M08: entries, steps, gaps, summary
    manifest: dict[str, Any]  # M08: manifest to write (JSON)
    patch: dict[str, Any]  # M08: last patch attempt (dir, patches, parsers, applied)
    patches: list[dict[str, Any]]  # M08: FilePatch dicts of the last attempt
    verify: dict[str, Any] | None  # M08: VerifyReport of the last attempt
    verify_details: dict[str, Any]  # M08: tests, smoke, coverage of the last attempt
    verify_history: Annotated[list[dict[str, Any]], operator.add]  # M08: every attempt
    feedback: dict[str, Any]  # M08: fix-loop feedback for the next patch attempt
    baseline: dict[str, Any] | None  # M08: unpatched test run + entry error
    attempts: int  # M08 fix-loop counter
    status: str  # M08: succeeded | needs_human | failed | no_change
    branch: str | None  # M08: telltale/instrument-<scan_id> once committed
    instrumented_commit: str | None  # M08
    regression_alerts: list[str]  # M08 diff scans
    diff: dict[str, Any] | None  # M08: DiffContext (base, changed, importers, deleted, renamed)
    diff_changes: list[dict[str, Any]]  # M08: added / code_changed / renamed / removed rows
    targeted: dict[str, Any] | None  # M08: unfitted frame {file, symbol, model, event_id}
    agent_reports: Annotated[list[dict[str, Any]], operator.add]
    warnings: Annotated[list[str], operator.add]
    stop_reason: Annotated[str | None, _first]  # H03: a guard stopped the run (first wins)
    confirmation: str | None  # H03: how the write was confirmed or declined


class ScanError(RuntimeError):
    """User-facing scan error."""


@dataclass
class ScanContext:
    """Process-local helpers shared by nodes (not checkpointed; rebuilt on resume)."""

    settings: Settings
    work_dir: Path
    runner: LLMRunner
    cache: NameCache
    # M08 test hook: called with (patched_dir, attempt) after each patch (fault injection)
    patch_hook: Callable[[Path, int], None] | None = None
    guard: RunGuard = field(default_factory=RunGuard)  # H03: caps + loop guard
    watch: SelfWatch | None = None  # H03: self-trace + self sensors
    confirm: Any = None  # H03: confirmation gate before the commit (see harness.confirm)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _ctx: dict[str, DiscoveryContext] = field(default_factory=dict)

    def discovery(self, state: ScanState) -> DiscoveryContext:
        key = f"{state['snapshot_dir']}|{len(state['files'])}"
        with self._lock:
            if key not in self._ctx:
                idx = SourceIndex.build(Path(state["snapshot_dir"]), state["files"])
                self._ctx[key] = DiscoveryContext(
                    index=idx,
                    repo_id=state["repo_id"],
                    semgrep_enabled=self.settings.scanner.semgrep,
                    semgrep_timeout_s=self.settings.scanner.semgrep_timeout_s,
                )
            return self._ctx[key]

    def existing_manifest(self, state: ScanState) -> Manifest | None:
        path = Path(state["snapshot_dir"]) / MANIFEST_FILE
        if not path.is_file():
            return None
        try:
            return load_manifest(path)
        except ManifestError as exc:
            log.warning("existing manifest ignored", error=str(exc))
            return None


def _dump(report: AgentReport) -> dict[str, Any]:
    return report.model_dump(mode="json")


def repo_id_for(root: Path, fallback_name: str) -> str:
    text = (
        (root / "pyproject.toml").read_text(encoding="utf-8")
        if (root / "pyproject.toml").is_file()
        else ""
    )
    try:
        name = tomllib.loads(text).get("project", {}).get("name") if text else None
    except tomllib.TOMLDecodeError:
        name = None
    return str(name or fallback_name).strip() or "repo"


# --- nodes ---------------------------------------------------------------------------------


def make_nodes(ctx: ScanContext) -> dict[str, Callable[[ScanState], dict[str, Any]]]:
    def snapshot_node(state: ScanState) -> dict[str, Any]:
        with agent_report(
            "snapshot",
            {"repo": state["repo_path"], "mode": state["mode"], "commit": state["commit_sha"]},
        ) as rb:
            ref = snapshot.resolve(state["repo_path"], state["commit_sha"])
            dest = ctx.work_dir / "snapshots" / state["scan_id"]
            if dest.is_dir():  # resumed scan: reuse the exported tree
                all_files = snapshot.list_python_files(dest)
            else:
                all_files = snapshot.export(ref, dest)
            files = snapshot.select_files(all_files, state["mode"], state.get("requested_files"))
            repo_id = repo_id_for(dest, ref.path.name)
            rb.act(
                "snapshot",
                f"git archive {ref.commit_sha[:12]} → {len(all_files)} Python "
                f"files, {len(files)} in scope",
                None,
            )
        if rb.report.errors:
            raise ScanError(f"snapshot failed: {rb.report.errors[0]}")
        return {
            "snapshot_dir": str(dest),
            "files": files,
            "repo_id": repo_id,
            "commit_sha": ref.commit_sha,
            "agent_reports": [_dump(rb.report)],
        }

    def discover(name: str) -> Callable[[ScanState], dict[str, Any]]:
        def node(state: ScanState) -> dict[str, Any]:
            dctx = ctx.discovery(state)
            report = AGENTS[name](dctx)
            warnings = [f"{report.agent}: {e}" for e in report.errors]
            if name == "frameworks":  # report parse warnings once (B3)
                warnings += dctx.index.warnings
            return {
                "findings": {name: [f.model_dump(mode="json") for f in report.findings]},
                "agent_reports": [_dump(report)],
                "warnings": warnings,
            }

        node.__name__ = f"discover_{name}"
        return node

    def fallback_node(state: ScanState) -> dict[str, Any]:
        dctx = ctx.discovery(state)
        from telltale_core.models import AgentFinding  # noqa: PLC0415

        unknowns = [
            AgentFinding.model_validate(f)
            for lst in state.get("findings", {}).values()
            for f in lst
            if f["kind"] == UNKNOWN
        ]
        report = fallback.run(dctx.index, unknowns, ctx.runner, ctx.cache)
        return {
            "findings": {"llm_fallback": [f.model_dump(mode="json") for f in report.findings]},
            "agent_reports": [_dump(report)],
        }

    def aggregate_node(state: ScanState) -> dict[str, Any]:
        dctx = ctx.discovery(state)
        model, report = aggregate.aggregate(
            dctx.index, state.get("findings", {}), state["repo_id"], ctx.existing_manifest(state)
        )
        return {"repo_model": model, "agent_reports": [_dump(report)]}

    def name_node(state: ScanState) -> dict[str, Any]:
        dctx = ctx.discovery(state)
        s = ctx.settings.scanner
        named, report = name_endpoints(
            state["repo_model"]["endpoints"],
            agent=state["repo_id"],
            index=dctx.index,
            runner=ctx.runner,
            existing=ctx.existing_manifest(state),
            cache=ctx.cache,
            batch_size=s.naming_batch_size,
            parallel=s.naming_parallel,
            min_confidence=s.min_name_confidence,
            excerpt_lines=ctx.settings.harness.prompt_excerpt_lines,
            excerpt_chars=ctx.settings.harness.prompt_excerpt_chars,
        )
        return {
            "named": named,
            "agent_reports": [_dump(report)],
            "warnings": list(ctx.runner.warnings),
        }

    nodes: dict[str, Callable[[ScanState], dict[str, Any]]] = {"snapshot": snapshot_node}
    nodes.update(instrument_nodes(ctx))
    for name in AGENTS:
        nodes[f"discover_{name}"] = discover(name)
    nodes["discover_fallback"] = fallback_node
    nodes["aggregate"] = aggregate_node
    nodes["name"] = name_node
    return nodes


def guarded(
    name: str, fn: Callable[[ScanState], dict[str, Any]], ctx: ScanContext
) -> Callable[[ScanState], dict[str, Any]]:
    """H03: count the visit against the step/node caps, skip the node once the run is
    stopped (``write`` always runs, to record the stop), time it, trace it (self-trace and
    an OpenTelemetry span), and pass a new stop reason into the state."""
    always = name == "write"

    def node(state: ScanState) -> dict[str, Any]:
        entered = ctx.guard.enter(name)
        if not entered and not always:
            return {"stop_reason": ctx.guard.stop_reason}
        started = time.monotonic()
        if ctx.watch is not None:
            ctx.watch.node(name, f"{name} (step {ctx.guard.steps})")
        try:
            with otel_node(name):
                out = fn(state)
        finally:
            ctx.guard.timed(name, started)
        if ctx.guard.stopped and not state.get("stop_reason"):
            out = {**out, "stop_reason": ctx.guard.stop_reason}
        return out

    node.__name__ = getattr(fn, "__name__", name)
    return node


def build_graph(ctx: ScanContext, checkpointer: Any | None = None) -> Any:
    nodes = make_nodes(ctx)
    g = StateGraph(ScanState)
    for name, fn in nodes.items():
        g.add_node(name, guarded(name, fn, ctx))
    g.add_edge(START, "snapshot")
    discover_nodes = [f"discover_{n}" for n in AGENTS]
    for n in discover_nodes:
        g.add_edge("snapshot", n)
    g.add_edge(discover_nodes, "discover_fallback")
    g.add_edge("discover_fallback", "aggregate")
    g.add_edge("aggregate", "name")
    fix_attempts = ctx.guard.fix_attempts

    def after_verify(state: ScanState) -> str:
        return _after_verify(state, fix_attempts)

    # M08: dry runs stop after naming; instrument runs plan → patch → verify ⇄ patch
    g.add_conditional_edges("name", _after_name, {"plan": "plan", "write": "write", END: END})
    g.add_conditional_edges("plan", _after_plan, {"patch": "patch", "write": "write"})
    g.add_conditional_edges("patch", _after_patch, {"verify": "verify", "write": "write"})
    g.add_conditional_edges("verify", after_verify, {"patch": "patch", "write": "write"})
    g.add_edge("write", END)
    return g.compile(checkpointer=checkpointer)


def _after_name(state: ScanState) -> str:
    if not state.get("instrument"):
        return END
    return "write" if state.get("stop_reason") else "plan"


def _after_plan(state: ScanState) -> str:
    if state.get("stop_reason"):
        return "write"
    return "patch" if state.get("status") not in ("failed", "no_change") else "write"


def _after_patch(state: ScanState) -> str:
    if state.get("stop_reason") or state.get("status") == "failed":
        return "write"
    return "verify"


def _after_verify(state: ScanState, fix_attempts: int = MAX_ATTEMPTS) -> str:
    verify = state.get("verify") or {}
    if verify.get("passed"):
        return "write"
    if state.get("stop_reason") or state.get("status") == "failed":
        return "write"
    return "patch" if state.get("attempts", 0) < fix_attempts else "write"


# --- M08 nodes: plan → patch → verify --------------------------------------------------------


def _manifest_changed(snap: Path, manifest: Manifest) -> bool:
    path = snap / MANIFEST_FILE
    if not path.is_file():
        return True
    try:
        old = load_manifest(path)
    except ManifestError:
        return True

    def key(m: Manifest) -> list[tuple[str, str, str, str | None, str | None]]:
        return sorted(
            (
                e.id,
                e.name,
                str(e.status),
                f"{e.location.file}:{e.location.symbol}" if e.location else None,
                e.code_hash,
            )
            for e in m.endpoints
        )

    return key(old) != key(manifest)


def with_runtime_endpoint(state: ScanState, named: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Targeted scans: the unfitted frame is runtime proof of a model call. If discovery did
    not map that function to an endpoint, create an ``llm`` endpoint for it (M08-T06)."""
    from telltale_scanner.naming import rules  # noqa: PLC0415

    t = state["targeted"] or {}
    file, symbol = t.get("file"), t.get("symbol")
    if not file or not symbol or any((e["file"], e["symbol"]) == (file, symbol) for e in named):
        return named
    snap = Path(state["snapshot_dir"])
    idx = SourceIndex.build(snap, [file])
    sf = idx.sources.get(file)
    fn = locate.function_in_file(snap / file, symbol)
    ep: dict[str, Any] = {
        "id": endpoint_id(state["repo_id"], file, symbol, "llm"),
        "file": file,
        "symbol": symbol,
        "line": fn.line if fn else None,
        "kind": "llm",
        "position": "outlet",
        "layer": "L3",
        "source": "runtime",
        "confidence": 1.0,
        "code_hash": sf.code_hash(symbol) if sf else None,
        "sdk": None,
        "target": t.get("model"),
        "signature": None,
        "docstring": None,
        "params": list(fn.params) if fn else [],
        "capabilities": [],
        "decorated": bool(fn and "telltale.capture" in fn.decorators),
        "unresolved": False,
        "status": "new",
        "agents": ["unfitted"],
    }
    ep.update(
        name=rules.rule_name(state["repo_id"], ep),
        description=f"Model call seen at runtime (unfitted frame {file}:{symbol})",
        name_source="rule",
        needs_review=True,
        data_categories=["free_text"],
    )
    return [*named, ep]


def diff_reconcile(state: ScanState, ctx: ScanContext) -> Any:
    """Diff scans: carry IDs, mark removals and regressions against the manifest."""
    from telltale_scanner.diff.reconcile import DiffContext, reconcile  # noqa: PLC0415

    repo = Path(state["repo_path"])
    existing = ctx.existing_manifest(state)
    if existing is None:
        saved = publish.telltale_dir(repo) / "manifest.yaml"
        if saved.is_file():
            try:
                existing = load_manifest(saved)
            except ManifestError as exc:
                log.warning("saved manifest ignored", error=str(exc))
    return reconcile(
        repo=repo,
        tree=Path(state["snapshot_dir"]),
        ctx=DiffContext.from_dict(state["diff"]),
        named=state.get("named", []),
        existing=existing,
        repo_id=state["repo_id"],
        scan_id=state["scan_id"],
    )


def _patched_manifest(patched: Path, fallback: dict[str, Any]) -> Manifest:
    """The manifest as the patch wrote it (with ``parsers``), else the planned one."""
    path = patched / MANIFEST_FILE
    if path.is_file():
        try:
            return load_manifest(path)
        except ManifestError as exc:
            log.warning("patched manifest unreadable", error=str(exc))
    return Manifest.model_validate(fallback)


def _verify_body(
    state: ScanState,
    ctx: ScanContext,
    rb: Any,
    snap: Path,
    patched: Path,
    attempt: int,
    runtime: Any,
    timeout: int,
) -> dict[str, Any]:
    """Baseline (first attempt) + ``verify_patch``. Raises on a broken tool; the caller turns
    that into a clean failure."""
    out: dict[str, Any] = {}
    baseline = state.get("baseline")
    if baseline is None:
        # H03 (found by the golden run): the baseline runs on a throwaway copy. Tests that write
        # files would otherwise change the pristine snapshot that verify diffs against.
        base_dir = copy_tree(snap, ctx.work_dir / "baseline" / state["scan_id"])
        tests = run_tests(runtime, base_dir, timeout, name="tests-baseline")
        entry_err = baseline_entry_error(
            runtime, base_dir, state["plan"], state["repo_model"], state["files"], timeout
        )
        baseline = {"tests": tests.to_dict(), "entry_error": entry_err}
        out["baseline"] = baseline
        rb.act(
            "baseline",
            f"unpatched tests {tests.passed}/{tests.total}"
            + (f"; entry fails: {entry_err}" if entry_err else ""),
            None,
        )
    outcome = verify_patch(
        runtime=runtime,
        snapshot=snap,
        patched=patched,
        plan=state["plan"],
        manifest=_patched_manifest(patched, state["manifest"]),
        endpoints=state.get("named", []),
        repo_model=state["repo_model"],
        files=state["files"],
        attempt=attempt,
        session_id=f"telltale-verify-{state['scan_id']}-{attempt}",
        timeout_s=timeout,
        baseline=TestRun.from_dict(baseline["tests"]),
        baseline_smoke_error=baseline.get("entry_error"),
        prior_feedback=state.get("feedback"),
        max_attempts=ctx.guard.fix_attempts,
    )
    r = outcome.report
    rb.act(
        "verify",
        f"AST {'ok' if r.ast_ok else 'FAILED'} | tests {r.tests_passed}/{r.tests_total}"
        f" | smoke spans {r.smoke_spans} | endpoints {r.endpoints_matched}/"
        f"{r.endpoints_expected} | attempt {attempt}",
        None,
    )
    for f in r.failures:
        rb.error(f)
    out["_report"] = r
    out["_outcome"] = outcome
    return out


def patch_signature(patched: Path, patches: list[dict[str, Any]]) -> str:
    """Hash of what an attempt changed (files + diffs): equal for an identical attempt."""
    import hashlib  # noqa: PLC0415

    h = hashlib.sha256()
    for p in sorted(patches, key=lambda x: x.get("file", "")):
        h.update(f"{p.get('file')}\n{p.get('diff', '')}\n".encode("utf-8", "replace"))
    for f in sorted(patched.rglob("*.py")) if patched.is_dir() else []:
        try:
            h.update(f.relative_to(patched).as_posix().encode())
            h.update(f.read_bytes())
        except OSError:
            continue
    return h.hexdigest()[:16]


def instrument_nodes(ctx: ScanContext) -> dict[str, Callable[[ScanState], dict[str, Any]]]:
    def plan_node(state: ScanState) -> dict[str, Any]:
        snap = Path(state["snapshot_dir"])
        extra: dict[str, Any] = {}
        named = state.get("named", [])
        planned = named
        rec = None
        if state.get("targeted"):
            named = with_runtime_endpoint(state, named)
            state = {**state, "named": named}  # type: ignore[assignment]
            planned = named
        if state.get("diff"):
            rec = diff_reconcile(state, ctx)
            named = rec.endpoints
            planned = [e for e in named if e["id"] not in rec.regression_ids]
            extra = {
                "named": named,
                "regression_alerts": rec.regressions,
                "diff_changes": rec.changes,
            }
        if not named and rec is None:  # H03-T02-B3: empty result → a clean "nothing to do"
            with agent_report("plan", {"endpoints": 0}) as rb:
                rb.act("nothing_to_do", "no endpoints found: nothing to instrument", None)
            return {
                "status": "no_change",
                "plan": {"steps": [], "entries": [], "gaps": [], "summary": "nothing to do"},
                "manifest": {},
                "attempts": 0,
                "feedback": {},
                "agent_reports": [_dump(rb.report)],
                "warnings": ["nothing to do: no endpoints found"],
            }
        with agent_report("plan", {"endpoints": len(named)}) as rb:
            try:
                plan = plan_scan(
                    state["repo_model"],
                    planned,
                    snap,
                    state["files"],
                    entry=state.get("entry"),
                    runner=ctx.runner,
                    require_entry=state["mode"] == "full",
                )
            except PlanError as exc:
                rb.error(str(exc))
                return {
                    "status": "failed",
                    "plan": {"error": str(exc), "steps": [], "entries": [], "gaps": []},
                    "agent_reports": [_dump(rb.report)],
                    "warnings": [f"plan: {exc}"],
                }
            if rec is not None:
                plan["steps"] = [
                    st
                    for st in plan["steps"]
                    if not (st["action"] == "add_init" and st["file"] in rec.regression_init_files)
                ]
                manifest = rec.manifest
            else:
                manifest = build_manifest(
                    state["repo_id"],
                    state["repo_model"]["session_source"],
                    named,
                    ctx.existing_manifest(state),
                )
            for st in plan["steps"]:
                rb.act(st["action"], st["reason"], st.get("file"))
        code_steps = [s for s in plan["steps"] if s["action"] in ("add_init", "add_decorator")]
        status = "running" if plan["steps"] else "no_change"
        if not code_steps and (snap / MANIFEST_FILE).is_file():
            status = "no_change"  # already instrumented; nothing to patch
        if rec is not None and status == "no_change" and _manifest_changed(snap, manifest):
            # endpoints added/renamed/removed without code edits: commit the manifest only
            plan["steps"] = [
                {
                    "action": "write_manifest",
                    "file": None,
                    "symbol": None,
                    "where": None,
                    "endpoint_id": None,
                    "kind": None,
                    "parse": False,
                    "reason": "telltale.yaml: endpoint changes from the diff scan",
                    "source": "rule",
                }
            ]
            status = "running"
        return {
            **extra,
            "plan": plan,
            "manifest": manifest.model_dump(mode="json"),
            "status": status,
            "attempts": 0,
            "feedback": {},
            "agent_reports": [_dump(rb.report)],
        }

    def patch_node(state: ScanState) -> dict[str, Any]:
        attempt = state.get("attempts", 0) + 1
        snap = Path(state["snapshot_dir"])
        dest = ctx.work_dir / "patches" / state["scan_id"] / f"attempt-{attempt}"
        manifest = Manifest.model_validate(state["manifest"])
        h = ctx.settings.harness
        history = (
            fit_history(
                state.get("verify_history") or [],
                keep_last=h.history_keep_last,
                token_budget=h.history_token_budget,
            )
            if state.get("verify_history")
            else None
        )
        with agent_report("patch", {"attempt": attempt, "feedback": state.get("feedback")}) as rb:
            try:
                result = apply_plan(
                    snap,
                    dest,
                    state["plan"]["steps"],
                    manifest,
                    otlp_endpoint=ctx.settings.collector.otlp_http,
                    runner=ctx.runner,
                    feedback=state.get("feedback"),
                    history=history,
                )
                if ctx.patch_hook is not None:
                    ctx.patch_hook(dest, attempt)
            except Exception as exc:  # H03-T02: killed tool, malformed data → clean failure
                reason = f"patch failed: {type(exc).__name__}: {str(exc)[:300]}"
                rb.error(reason)
                return {
                    "attempts": attempt,
                    "status": "failed",
                    "agent_reports": [_dump(rb.report)],
                    "warnings": [reason],
                }
            if history is not None:
                rb.act(
                    "history",
                    f"fix-loop history in prompt: {len(history['recent'])} recent, "
                    f"{len(history['older_summary'])} summarised, ≈{history['tokens']} tokens "
                    f"(budget {h.history_token_budget})",
                    None,
                )
            for a in result["applied"]:
                rb.act("edit", a, a.split(":", 1)[0])
            for r in result["parse_records"]:
                kept = ", ".join(f"{k}={v}" for k, v in r["kept"].items()) or "nothing"
                why = f"parse={r['parser']} ({r['source']}): kept {kept}"
                if r["dropped"]:
                    why += f"; dropped {'; '.join(r['dropped'])}"
                rb.act("parse_mapping", why, None)
        result["signature"] = patch_signature(dest, result["patches"])
        if ctx.watch is not None:
            ctx.watch.patch_attempt(attempt, state.get("feedback"), result["signature"])
        return {
            "attempts": attempt,
            "patch": result,
            "patches": result["patches"],
            "agent_reports": [_dump(rb.report)],
            "warnings": result["warnings"],
        }

    def verify_node(state: ScanState) -> dict[str, Any]:
        snap = Path(state["snapshot_dir"])
        patched = Path(state["patch"]["dir"])
        attempt = state.get("attempts", 1)
        runtime, rt_warning = runtime_for(ctx.settings)
        timeout = ctx.settings.compute.timeout_s
        warnings = [rt_warning] if rt_warning and attempt == 1 else []
        out: dict[str, Any] = {}
        with agent_report("verify", {"attempt": attempt, "dir": str(patched)}) as rb:
            try:
                out = _verify_body(state, ctx, rb, snap, patched, attempt, runtime, timeout)
            except Exception as exc:  # H03-T02: killed tests/git, malformed data → clean stop
                reason = f"verify failed: {type(exc).__name__}: {str(exc)[:300]}"
                rb.error(reason)
                return {
                    "status": "failed",
                    "agent_reports": [_dump(rb.report)],
                    "warnings": [*warnings, reason],
                }
        r = out.pop("_report")
        outcome = out.pop("_outcome")
        status = "running"
        if r.passed:
            status = "succeeded"
            ctx.guard.clear_pending()
        elif ctx.guard.apply_pending():
            status = "needs_human"  # H03 self-sensor: Telltale's loop_detector saw a repeat
        elif attempt >= ctx.guard.fix_attempts:
            status = "needs_human"
        elif ctx.guard.observe_attempt(
            attempt, (state.get("patch") or {}).get("signature", ""), r.failures
        ):
            status = "needs_human"  # H03 loop guard: same patch, same failures → stop
        out.update(
            {
                "verify": r.model_dump(mode="json"),
                "verify_details": outcome.details,
                "verify_history": [{"report": r.model_dump(mode="json"), **outcome.details}],
                "feedback": outcome.feedback,
                "status": status,
                "agent_reports": [_dump(rb.report)],
                "warnings": warnings + outcome.warnings,
            }
        )
        return out

    def write_node(state: ScanState) -> dict[str, Any]:
        """Commit the verified patch on ``telltale/instrument-<scan_id>`` in one atomic step.
        Nothing is committed unless verify passed, no guard stopped the run, and the run's
        ``confirm`` said yes (H03). The report is persisted by ``_finish``."""
        out: dict[str, Any] = {}
        stop = state.get("stop_reason") or ctx.guard.stop_reason
        with agent_report("write", {"status": state.get("status")}) as rb:
            patch = state.get("patch") or {}
            files = [p["file"] for p in patch.get("patches", [])]
            if stop:
                rb.act("stopped", f"{stop}: nothing committed", None)
                out["stop_reason"] = stop
            elif state.get("status") == "succeeded" and files:
                branch = git_ops.branch_name(state["scan_id"])
                preview = confirm_gate.PatchPreview(
                    scan_id=state["scan_id"],
                    branch=branch,
                    files=[
                        {
                            "file": p["file"],
                            "added": p.get("added_lines", 0),
                            "removed": p.get("removed_lines", 0),
                        }
                        for p in patch.get("patches", [])
                    ],
                    status="passed",
                    endpoints=len(state.get("named", [])),
                    diff_excerpt="\n".join(p.get("diff", "") for p in patch.get("patches", [])),
                )
                ok, how = confirm_gate.ask(ctx.confirm, preview)
                out["confirmation"] = how
                if not ok:
                    rb.act("declined", f"confirmation {how}: no branch, no commit", None)
                    out["status"] = "declined"
                else:
                    rb.act("confirmed", f"write confirmed: {how}", None)
                    ref = snapshot.resolve(state["repo_path"], state["commit_sha"])
                    n = covered_count(Path(patch["dir"]), state["files"], state.get("named", []))
                    commit = git_ops.commit_files(
                        ref,
                        state["commit_sha"],
                        Path(patch["dir"]),
                        files,
                        publish.commit_message(n, state["scan_id"]),
                        branch,
                    )
                    rb.act("commit", f"{branch} @ {commit[:12]} ({len(files)} files)", None)
                    out.update({"branch": branch, "instrumented_commit": commit})
            else:
                rb.act("skip_commit", f"status {state.get('status')}: nothing committed", None)
        if rb.report.errors:
            raise ScanError(f"write failed: {rb.report.errors[0]}")
        out["agent_reports"] = [_dump(rb.report)]
        return out

    return {"plan": plan_node, "patch": patch_node, "verify": verify_node, "write": write_node}


# --- running a scan ------------------------------------------------------------------------


@dataclass
class ScanResult:
    state: dict[str, Any]
    report: ScanReport
    manifest: Manifest
    report_path: Path | None
    work_dir: Path
    runner: LLMRunner
    local_report: Path | None = None  # M08: .telltale/scans/<id>.json
    import_message: str | None = None  # M08: None = imported into the server
    harness: dict[str, Any] = field(default_factory=dict)  # H03: guards, costs, self-watch
    selftrace_path: Path | None = None  # H03: <work_dir>/selftrace/<scan_id>.jsonl

    @property
    def endpoints(self) -> list[dict[str, Any]]:
        return self.state.get("named", [])

    @property
    def repo_model(self) -> dict[str, Any]:
        return self.state.get("repo_model", {})


_SELF_TRACED = False


def init_self_tracing() -> bool:
    """Telltale traces its own scanner: ``telltale.init()`` when the SDK is installed (M01);
    a no-op otherwise. Never raises."""
    global _SELF_TRACED
    if _SELF_TRACED:
        return True
    try:
        import telltale  # noqa: PLC0415 - optional (M01 SDK)

        init = getattr(telltale, "init", None)
        if init is None:
            return False
        try:
            init(service="telltale-scanner")
        except TypeError:
            init()
        _SELF_TRACED = True
    except Exception:
        return False
    return True


def _work_dir(settings: Settings, repo_path: Path, dry_run: bool) -> Path:
    wd = Path(settings.scanner.work_dir).expanduser()
    wd = (Path.cwd() / wd).resolve() if not wd.is_absolute() else wd
    if dry_run and (wd == repo_path or repo_path in wd.parents):
        # a dry run must not write inside the scanned repo
        wd = Path(tempfile.gettempdir()) / "telltale-scanner"
    wd.mkdir(parents=True, exist_ok=True)
    return wd


def _context(
    settings: Settings, work_dir: Path, mode: str, scan_id: str | None = None
) -> ScanContext:
    s = settings.scanner
    budget = s.budget_full_usd if mode == "full" else s.budget_diff_usd
    guard = RunGuard.from_settings(settings)
    runner = LLMRunner(
        model=settings.models.scanner,
        budget_usd=budget,
        timeout_s=s.llm_timeout_s,
        retry=RetryPolicy.from_settings(settings),
        repair=settings.harness.repair_retries,
        guard=guard,
        injection_policy=settings.harness.injection_policy,
    )
    watch = None
    if scan_id is not None:

        def on_reading(item: dict[str, Any]) -> None:
            # dogfooding: Telltale's own loop_detector on its fix loop stops the run
            if item.get("label") == "loop.repeat":
                # stops after the attempt in flight is verified (an identical patch verifies
                # the same way; the attempt that passes still commits)
                guard.defer_stop(
                    "loop_detected",
                    f"loop detected by Telltale's own loop_detector on its self-trace: "
                    f"{item.get('excerpt') or 'repeated identical patch attempt'}",
                    "patch",
                )

        watch = SelfWatch(
            scan_id,
            enabled=settings.harness.self_sensors,
            loop_repeat=settings.harness.loop_repeat_threshold,
            out_dir=work_dir / "selftrace",
            on_reading=on_reading,
        )
        runner.watch = watch
    return ScanContext(
        settings=settings,
        work_dir=work_dir,
        runner=runner,
        cache=NameCache(work_dir / "name_cache.json"),
        guard=guard,
        watch=watch,
    )


def _checkpointer(work_dir: Path) -> tuple[SqliteSaver, sqlite3.Connection]:
    conn = sqlite3.connect(str(work_dir / "checkpoints.sqlite"), check_same_thread=False)
    return SqliteSaver(conn), conn


def harness_report(state: dict[str, Any], ctx: ScanContext, wall_s: float | None) -> dict[str, Any]:
    """H03: the run's guards, caps, confirmation, cost/latency breakdown and self-watch
    findings. Kept beside the scan report (``<scan_id>.harness.json``) and on
    ``ScanResult.harness``; the stop reason is also a report gap."""
    h = ctx.settings.harness
    return {
        "scan_id": state.get("scan_id"),
        "repo_id": state.get("repo_id"),
        "status": _report_status(state),
        "stop_reason": state.get("stop_reason") or ctx.guard.stop_reason,
        "guard": ctx.guard.summary(),
        "retry_policy": {
            "retries": h.retry_attempts,
            "base_s": h.retry_base_s,
            "max_s": h.retry_max_s,
            "total_s": h.retry_total_s,
            "jitter": h.retry_jitter,
            "repair_retries": h.repair_retries,
        },
        "confirmation": state.get("confirmation"),
        "next_action": next_action(state),
        "injection_policy": h.injection_policy,
        "injections": list(ctx.runner.injections),
        "costs": cost_breakdown(ctx.runner, ctx.guard, wall_s),
        "self_watch": ctx.watch.summary() if ctx.watch is not None else None,
    }


def _finish(
    state: dict[str, Any],
    ctx: ScanContext,
    repo_path: Path | None,
    write: bool,
    wall_s: float | None = None,
) -> ScanResult:
    candidates = [Path(state["snapshot_dir"]) / MANIFEST_FILE]
    if write and repo_path is not None:
        candidates.insert(0, repo_path / MANIFEST_FILE)  # the working tree's copy wins
    existing = None
    for path in candidates:
        if path.is_file():
            try:
                existing = load_manifest(path)
                break
            except ManifestError as exc:
                log.warning("existing manifest ignored", path=str(path), error=str(exc))
    if state.get("manifest"):  # M08: the manifest the patch wrote (with parse= mappings)
        manifest = Manifest.model_validate(state["manifest"])
        if state.get("patch", {}).get("parsers"):
            manifest = manifest.model_copy(
                update={
                    "parsers": {
                        **manifest.parsers,
                        **{
                            k: ParserMapping.model_validate(v)
                            for k, v in state["patch"]["parsers"].items()
                        },
                    }
                }
            )
    else:
        manifest = build_manifest(
            state["repo_id"],
            (state.get("repo_model") or {}).get("session_source", "generated"),
            state.get("named", []),
            existing,
        )
    stop = state.get("stop_reason") or ctx.guard.stop_reason
    if stop:
        state["stop_reason"] = stop
    harness = harness_report(state, ctx, wall_s)
    report = build_scan_report(state, status=_report_status(state))
    extra_gaps = []
    if stop:
        extra_gaps.append(f"stopped: {stop}")
    for hit in ctx.runner.injections:
        extra_gaps.append(
            f"prompt injection in repo data ({hit['purpose']}): flagged by Telltale's own "
            f"prompt_injection sensor; model call {hit['action']}"
            + ("; rule-based results, needs review" if hit["action"] == "skipped" else "")
        )
    if state.get("status") == "declined":
        extra_gaps.append(
            f"not committed: {state.get('confirmation') or 'confirmation declined'}; "
            "nothing was written to the repo"
        )
    if extra_gaps:
        report = report.model_copy(update={"gaps": [*report.gaps, *extra_gaps]})
    reports_dir = ctx.work_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"{state['scan_id']}.json"
    report_path.write_text(report.model_dump_json(indent=1), encoding="utf-8")
    harness_path = reports_dir / f"{state['scan_id']}.harness.json"
    harness_path.write_text(json.dumps(harness, indent=1, default=str), encoding="utf-8")
    if write and repo_path is not None:
        write_manifest(repo_path, manifest)
    result = ScanResult(
        state=state,
        report=report,
        manifest=manifest,
        report_path=report_path,
        work_dir=ctx.work_dir,
        runner=ctx.runner,
        harness=harness,
        selftrace_path=ctx.watch.write() if ctx.watch is not None else None,
    )
    if state.get("instrument") and repo_path is not None:
        _persist(result, ctx, repo_path)
    return result


def _persist(result: ScanResult, ctx: ScanContext, repo_path: Path) -> None:
    """M08: keep the report in ``.telltale/``, hand it to the server, update scan state."""
    state, report = result.state, result.report
    try:
        ref = snapshot.resolve(repo_path, "HEAD")
        publish.exclude_local_dir(ref)
    except snapshot.SnapshotError:
        pass
    result.local_report = publish.write_report_file(repo_path, report)
    result.import_message = publish.post_report(ctx.settings, report)
    if report.status in ("succeeded", "no_change"):
        publish.append_history(repo_path, state.get("diff_changes") or [])
        save_manifest(publish.telltale_dir(repo_path) / "manifest.yaml", result.manifest)
        publish.write_state(
            repo_path,
            repo_id=report.repo_id,
            last_scanned_sha=report.commit_sha,
            last_scan_id=report.scan_id,
            last_scan_type=report.type,
            branch=report.branch or (publish.read_state(repo_path) or {}).get("branch"),
            instrumented_commit=state.get("instrumented_commit"),
        )


def _report_status(state: dict[str, Any]) -> str:
    if state.get("stop_reason") or state.get("status") == "declined":
        return "needs_human"  # H03: a guard stopped the run, or the write was declined
    status = state.get("status")
    if status in ("needs_human", "failed", "no_change", "succeeded"):
        return status
    return "succeeded"


def run_scan(
    repo_path: str | Path,
    *,
    commit: str = "HEAD",
    mode: str = "full",
    files: list[str] | None = None,
    settings: Settings | None = None,
    dry_run: bool = True,
    write_manifest_file: bool = False,
    scan_id: str | None = None,
    instrument: bool = False,
    entry: str | None = None,
    patch_hook: Callable[[Path, int], None] | None = None,
    diff: dict[str, Any] | None = None,
    targeted: dict[str, Any] | None = None,
    confirm: Any = None,
) -> ScanResult:
    """Snapshot → discover → aggregate → name. Validates the repo and commit before any state
    is written (``ScanError`` on a bad path or commit). With ``write_manifest_file`` the
    merged ``telltale.yaml`` is written to ``repo_path`` (never in a dry run).

    ``instrument`` (M08) continues with plan → patch → verify (⇄ patch, max 3 attempts) on
    copies of the snapshot; the target repo must have no uncommitted tracked changes.

    ``confirm`` (H03, required with ``instrument``): the gate before the instrument branch
    and commit: ``True`` (automation), ``False`` (preview only, nothing committed), a
    callable ``(PatchPreview) -> bool`` (ask), or ``harness.confirm.Refuse`` (refuse before
    any work). See ``telltale_scanner.harness.confirm``."""
    started = time.monotonic()
    settings = settings or load_config()
    if instrument and dry_run:
        raise ScanError("instrument and dry_run are exclusive")
    try:
        ref = snapshot.resolve(repo_path, commit)
        snapshot.select_files(["x"], mode, files)  # validates mode and file list up front
    except snapshot.SnapshotError as exc:
        raise ScanError(str(exc)) from None
    if instrument:
        try:
            git_ops.require_clean(ref)
        except git_ops.GitError as exc:
            raise ScanError(str(exc)) from None
        if isinstance(confirm, confirm_gate.Refuse):
            raise ScanError(confirm.message)
        if confirm is None:
            raise ScanError(
                "an instrument run writes a branch and a commit, so it needs an explicit "
                "confirmation: run_scan(confirm=True | False | callable); CLI: --yes"
            )
    init_self_tracing()
    work_dir = _work_dir(settings, ref.path, dry_run)
    scan_id = scan_id or f"sc_{uuid.uuid4().hex[:8]}"
    ctx = _context(settings, work_dir, mode, scan_id)
    ctx.patch_hook = patch_hook
    ctx.confirm = confirm
    saver, conn = _checkpointer(work_dir)
    try:
        graph = build_graph(ctx, saver)
        initial: ScanState = {
            "scan_id": scan_id,
            "repo_path": str(ref.path),
            "commit_sha": ref.commit_sha,
            "mode": mode,  # type: ignore[typeddict-item]
            "requested_files": files,
            "started_at": datetime.now(UTC).isoformat(),
            "findings": {},
            "agent_reports": [],
            "warnings": [],
            "attempts": 0,
            "instrument": instrument,
            "entry": entry,
            "verify_history": [],
            "diff": diff,
            "targeted": targeted,
        }
        with self_session(scan_id), otel_node("scan"):
            state = graph.invoke(initial, {"configurable": {"thread_id": scan_id}})
    finally:
        conn.close()
        if ctx.watch is not None:
            ctx.watch.close()
    return _finish(
        state, ctx, ref.path, write_manifest_file and not dry_run, time.monotonic() - started
    )


def resume_scan(
    scan_id: str,
    *,
    settings: Settings | None = None,
    work_dir: Path | None = None,
    confirm: Any = None,
) -> ScanResult:
    """Continue a scan from its last checkpoint (e.g. after a crash in Aggregate). Without
    ``confirm`` a resumed instrument run commits nothing (H03)."""
    settings = settings or load_config()
    wd = work_dir or _work_dir(settings, Path("/nonexistent"), False)
    saver, conn = _checkpointer(wd)
    try:
        snap = saver.get_tuple({"configurable": {"thread_id": scan_id}})
        if snap is None:
            raise ScanError(f"no checkpoint for scan {scan_id}")
        mode = snap.checkpoint["channel_values"].get("mode", "full")
        ctx = _context(settings, wd, mode, scan_id)
        ctx.confirm = confirm
        graph = build_graph(ctx, saver)
        with self_session(scan_id), otel_node("scan"):
            state = graph.invoke(None, {"configurable": {"thread_id": scan_id}})
    finally:
        conn.close()
    return _finish(state, ctx, None, False)
