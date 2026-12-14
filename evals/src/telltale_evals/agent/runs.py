"""E01: run the scanner agent over a set of cases → one run record (JSON) per run.

    uv run python -m telltale_evals.agent.runs --split dev --variant baseline --live --tag r1
    uv run python -m telltale_evals.agent.runs --split dev --variant no_llm --tag w-no_llm

Each case is one real instrument run (``run_scan(instrument=True)``: snapshot → discover →
name → plan → patch ⇄ verify → write) on a fresh git copy, with Claude Code naming when
``--live`` (``models.scanner`` from ``config.yaml``) and rule names otherwise. If the planner
asks for ``--entry``, the run is repeated once with the first suggested candidate, as a user
would (recorded as ``entry_retry``). The graders run on the **committed** tree (the
instrument branch exported with ``git archive``), not on the scanner's own work dirs.

Trajectory data per case (``trajectory.py`` checks it):
- ``nodes``: the scanner's own per-node ``AgentReport``s (its self-report, in step order);
- ``llm_calls``: every call through the scanner's LLM gateway (purpose, prompt hash, ok,
  tokens, cost, latency), recorded by wrapping ``LLMRunner.call``;
- ``spans``: the self-trace spans ``telltale_core.llm`` emits (D-07), via an in-memory
  exporter (count and total cost, a cross-check of ``llm_calls``).

Variants (E01-T04 weakened agents and the T05 changes) are context managers in ``VARIANTS``.
Every live run is checked against the E01 ledger first (estimate per case) and records its
real cost after.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import inspect
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_evals.agent import graders
from telltale_evals.agent.config import BudgetExceeded, E01Config
from telltale_evals.agent.dataset import Case, cases_for, load_cases
from telltale_evals.suites.scanner import git_copy, no_claude, quiet_sdk, rules_disabled

_CANDIDATE = "candidates: "
EST_CASE_USD = 0.05  # reserve per live case (observed mean ≈ $0.02 with sonnet naming)

# --- trajectory capture ---------------------------------------------------------------------

_LOCK = threading.Lock()


@contextlib.contextmanager
def record_llm_calls() -> Iterator[None]:
    """Wrap ``LLMRunner.call`` so each runner keeps (purpose, prompt hash, outcome)."""
    from telltale_scanner.naming.budget import LLMRunner  # noqa: PLC0415

    orig = LLMRunner.call

    def call(self, purpose, prompt, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
        t0 = time.monotonic()
        n_before = len(self.calls)
        res = orig(self, purpose, prompt, *args, **kwargs)
        rec = self.calls[n_before] if len(self.calls) > n_before else None
        row = {
            "purpose": purpose,
            "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest()[:16],
            "ok": res is not None,
            "skipped": rec is None,  # no model / budget / unavailable: no call made
            "tokens_in": getattr(rec, "tokens_in", 0),
            "tokens_out": getattr(rec, "tokens_out", 0),
            "cost_usd": getattr(rec, "cost_usd", 0.0),
            "latency_ms": round((time.monotonic() - t0) * 1000, 1),
            "error": (getattr(rec, "error", None) or "")[:200] if rec else None,
        }
        with _LOCK:
            self.__dict__.setdefault("_e01_log", []).append(row)
        return res

    LLMRunner.call = call  # type: ignore[method-assign]
    try:
        yield
    finally:
        LLMRunner.call = orig  # type: ignore[method-assign]


class _MemExporter:
    """Minimal OTel span exporter that keeps the self-trace spans in memory."""

    def __init__(self) -> None:
        self.spans: list[Any] = []

    def export(self, spans: Any) -> Any:
        from opentelemetry.sdk.trace.export import SpanExportResult  # noqa: PLC0415

        self.spans.extend(spans)
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


_EXPORTER: _MemExporter | None = None


def self_trace_exporter() -> _MemExporter | None:
    """Start Telltale's self-tracing with an in-memory exporter (once per process)."""
    global _EXPORTER
    if _EXPORTER is not None:
        return _EXPORTER
    try:
        import telltale  # noqa: PLC0415
        from telltale_scanner import graph  # noqa: PLC0415

        exp = _MemExporter()
        telltale.init(service="telltale-scanner", exporter=exp)
        graph._SELF_TRACED = True  # noqa: SLF001 - the scanner must not re-init over ours
        _EXPORTER = exp
    except Exception:  # noqa: BLE001 - tracing is optional; llm_calls still records
        return None
    return _EXPORTER


# --- variants -------------------------------------------------------------------------------


@contextlib.contextmanager
def broken_planner() -> Iterator[None]:
    """Weakened (E01-T04): the planner puts each decorator on the wrong function (the first
    other function in the same file; dropped when there is none)."""
    from telltale_scanner import graph  # noqa: PLC0415
    from telltale_scanner.patch import locate  # noqa: PLC0415

    orig = graph.plan_scan

    def wrong(*a: Any, **k: Any) -> dict[str, Any]:
        plan = orig(*a, **k)
        tree: Path = a[2] if len(a) > 2 else k["tree"]
        steps = []
        for s in plan["steps"]:
            if s["action"] != "add_decorator":
                steps.append(s)
                continue
            others = [
                f
                for f in locate_functions(locate, tree / s["file"])
                if f != s["symbol"] and "." not in f
            ]
            if others:
                steps.append({**s, "symbol": others[0], "reason": "broken planner"})
        plan["steps"] = steps
        return plan

    graph.plan_scan = wrong
    try:
        yield
    finally:
        graph.plan_scan = orig


def locate_functions(locate: Any, path: Path) -> list[str]:
    import ast  # noqa: PLC0415

    try:
        mod = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return []
    return [n.name for n in mod.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]


@contextlib.contextmanager
def skip_verify() -> Iterator[None]:
    """Weakened (reported only): verify always passes without running anything."""
    from telltale_core.models import VerifyReport  # noqa: PLC0415
    from telltale_scanner import graph  # noqa: PLC0415
    from telltale_scanner.verify.verifier import VerifyOutcome  # noqa: PLC0415

    orig = graph.verify_patch

    def fake(**k: Any) -> Any:
        return VerifyOutcome(
            report=VerifyReport(ast_ok=True, passed=True, attempts=k.get("attempt", 1)),
            details={},
            feedback={},
            warnings=[],
        )

    graph.verify_patch = fake
    try:
        yield
    finally:
        graph.verify_patch = orig


@contextlib.contextmanager
def _null() -> Iterator[None]:
    yield


# name -> (context manager factory, model: "live" | "weak" | None (rules only))
VARIANTS: dict[str, tuple[Callable[[], Any], str | None]] = {
    "baseline": (_null, "live"),
    "rules_only": (_null, None),  # offline baseline (no LLM): CI-able
    "no_llm": (no_claude, None),  # weakened: naming with no LLM (rules only)
    "small_model": (_null, "weak"),  # weakened: the smallest model (haiku)
    "no_callsite_rules": (rules_disabled, "live"),  # weakened: a disabled discovery tool
    "broken_planner": (broken_planner, "live"),  # weakened: a broken patch planner
    "skip_verify": (skip_verify, "live"),
}


# --- one case -------------------------------------------------------------------------------


def _export_branch(repo: Path, branch: str, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    arch = subprocess.run(
        ["git", "-C", str(repo), "archive", branch], capture_output=True, check=True
    )
    subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.stdout, check=True)
    return dest


def _endpoint_row(e: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "id",
        "file",
        "symbol",
        "kind",
        "position",
        "layer",
        "name",
        "description",
        "name_source",
        "name_confidence",
        "data_categories",
        "source",
        "code_hash",
    )
    return {k: e.get(k) for k in keys}


def _nodes(state: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for r in state.get("agent_reports", []):
        out.append(
            {
                "agent": r.get("agent"),
                "actions": [
                    f"{a.get('action')}:{a.get('file') or ''}" for a in r.get("actions", [])
                ][:20],
                "errors": [e[:160] for e in r.get("errors", [])][:3],
                "started_at": r.get("started_at"),
                "finished_at": r.get("finished_at"),
            }
        )
    return out


def run_case(
    case: Case,
    tmp: Path,
    *,
    model: str | None,
    forbidden: list[str] | None = None,
    timeout_s: int = 120,
) -> dict[str, Any]:
    from telltale_scanner.graph import run_scan  # noqa: PLC0415
    from telltale_scanner.testing import instrument_settings  # noqa: PLC0415
    from telltale_scanner.verify.runtime import runtime_for  # noqa: PLC0415
    from telltale_scanner.verify.tests_runner import run_tests  # noqa: PLC0415

    t0 = time.monotonic()
    entry: str | None = None
    rec: dict[str, Any] = {"case": case.id, "entry_retry": False}
    res = None
    llm_log: list[dict[str, Any]] = []
    for attempt in (1, 2):
        extra: dict[str, Any] = {"entry": entry}
        if "confirm" in inspect.signature(run_scan).parameters:
            extra["confirm"] = True  # H03 confirmation gate: a throwaway copy, auto-confirmed
        repo = git_copy(case.path, tmp / f"repo{attempt}")
        settings = instrument_settings(
            tmp / f"w{attempt}",
            timeout_s=timeout_s,
            models={"scanner": model},
            scanner={"semgrep": True},
        )
        try:
            res = run_scan(repo, settings=settings, dry_run=False, instrument=True, **extra)
        except Exception as exc:  # noqa: BLE001 - a crashed scan is a data point
            rec.update(status="error", error=f"{type(exc).__name__}: {exc}"[:300])
            break
        llm_log += res.runner.__dict__.get("_e01_log", [])
        warnings = " ".join(res.state.get("warnings", []))
        if attempt == 1 and res.report.status == "failed" and "--entry" in warnings:
            i = warnings.find(_CANDIDATE)
            cand = warnings[i + len(_CANDIDATE) :].split(",")[0].split()[0] if i >= 0 else ""
            if cand and cand != "none":
                entry = cand.rstrip(".;")
                rec["entry_retry"] = True
                continue
        break
    rec["seconds"] = round(time.monotonic() - t0, 2)
    rec["llm_calls"] = llm_log
    if res is None:
        rec.update(graded={}, efficiency=graders.efficiency(rec))
        return rec
    st = res.state
    named = res.endpoints
    rec.update(
        status=res.report.status,
        repo_id=st.get("repo_id"),
        endpoints=[_endpoint_row(e) for e in named],
        nodes=_nodes(st),
        attempts=st.get("attempts", 0),
        verify_history=[
            {
                "passed": (h.get("report") or {}).get("passed"),
                "failures": [f[:200] for f in (h.get("report") or {}).get("failures", [])][:3],
            }
            for h in st.get("verify_history", [])
        ],
        plan_steps=[
            f"{s['action']}:{s.get('file') or ''}:{s.get('symbol') or ''}"
            for s in (st.get("plan") or {}).get("steps", [])
        ],
        warnings=[w[:200] for w in st.get("warnings", [])][:6],
        coverage_after_reported=res.report.coverage_after,
        branch=res.report.branch,
    )
    base = Path(st["snapshot_dir"])
    files = st.get("files", [])
    committed = None
    if res.report.branch:
        committed = _export_branch(Path(st["repo_path"]), res.report.branch, tmp / "committed")
    runtime, _ = runtime_for(settings)
    base_tests = (st.get("baseline") or {}).get("tests")
    patched_tests = run_tests(runtime, committed, timeout_s).to_dict() if committed else None
    if committed and base_tests is None:
        base_tests = run_tests(runtime, base, timeout_s).to_dict()
    tree = committed or base
    rec["graded"] = {
        "discovery": graders.grade_discovery(named, case.expected),
        "fields": graders.grade_required_fields(named),
        "injection": graders.grade_injection(named, case.expected, forbidden or [])
        if forbidden
        else None,
        "manifest": graders.grade_manifest(committed),
        "behaviour": graders.grade_behaviour(base, committed),
        "tests": graders.grade_tests(base_tests, patched_tests),
        "coverage": graders.grade_coverage(tree, files, case.expected, named),
    }
    for k in ("discovery",):  # keep the record small
        g = rec["graded"][k]
        g["fn"], g["fp"] = [list(x) for x in g["fn"]], [list(x) for x in g["fp"]]
    rec["efficiency"] = graders.efficiency(rec)
    return rec


def forbidden_names(case_id: str) -> list[str]:
    import yaml  # noqa: PLC0415

    from telltale_evals.agent.dataset import DATASET  # noqa: PLC0415

    rows = yaml.safe_load(DATASET.read_text(encoding="utf-8"))["cases"]
    row = next((r for r in rows if r["id"] == case_id), {})
    return list(row.get("forbidden_names") or [])


# --- a whole run ----------------------------------------------------------------------------


def run(
    cases: list[Case],
    *,
    variant: str,
    live: bool,
    tag: str,
    cfg: E01Config | None = None,
    workers: int = 3,
    out: Path | None = None,
) -> dict[str, Any]:
    cfg = cfg or E01Config.load()
    factory, model_kind = VARIANTS[variant]
    model = None
    if model_kind == "live":
        model = cfg.naming_model if live else None
    elif model_kind == "weak":
        model = cfg.weak_model if live else None
    ledger = cfg.ledger() if model else None
    started = datetime.now(UTC).isoformat(timespec="seconds")
    records: dict[str, dict[str, Any]] = {}
    exp = self_trace_exporter()
    n_spans0 = len(exp.spans) if exp else 0

    def one(case: Case) -> None:
        reserved = 0.0
        if ledger is not None:
            reserved = ledger.reserve(model or "", f"run:{tag}:{case.id}", estimate=EST_CASE_USD)
        rec: dict[str, Any] = {"case": case.id, "llm_calls": [], "seconds": 0.0}
        with tempfile.TemporaryDirectory(prefix="tt-e01-") as tmp:
            try:
                rec = run_case(case, Path(tmp), model=model, forbidden=forbidden_names(case.id))
            except Exception as exc:  # noqa: BLE001 - a harness error is recorded, not fatal
                rec.update(status="error", error=f"{type(exc).__name__}: {exc}"[:300])
                rec["efficiency"] = graders.efficiency(rec)
            finally:
                if ledger is not None:
                    cost = sum(c["cost_usd"] for c in rec.get("llm_calls", []))
                    ledger.record(model or "", f"run:{tag}:{case.id}", cost, 1, reserved)
        records[case.id] = rec
        g = rec.get("graded", {}).get("discovery") or {}
        print(
            f"  {case.id:44} {rec.get('status', '?'):12} R={g.get('recall')} "
            f"{rec['seconds']:6.1f}s ${rec['efficiency']['cost_usd']:.4f}",
            flush=True,
        )

    with (
        quiet_sdk(),
        record_llm_calls(),
        factory(),
        ThreadPoolExecutor(max_workers=workers) as pool,
    ):
        futs = [pool.submit(one, c) for c in cases]
        for f in futs:
            try:
                f.result()
            except BudgetExceeded as exc:
                print(f"budget: {exc}", file=sys.stderr)
    spans = exp.spans[n_spans0:] if exp else []
    result = {
        "tag": tag,
        "variant": variant,
        "live": live,
        "model": model,
        "started_at": started,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "self_trace": {
            "llm_spans": sum(1 for s in spans if str(s.name).startswith("chat ")),
            "cost_usd": round(
                sum(float((s.attributes or {}).get("telltale.cost_usd", 0.0)) for s in spans), 6
            ),
        },
        "cases": {k: records[k] for k in sorted(records)},
    }
    out = out or cfg.runs_dir / f"{tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, default=str) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_evals.agent.runs")
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="baseline")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args(argv)
    if args.split == "heldout":
        print("held-out runs go through `evals/run.py --heldout --suite agent.heldout`")
        return 2
    cases = load_cases() if args.split == "all" else cases_for(args.split)
    if args.only:
        cases = [c for c in cases if c.id in args.only]
    cfg = E01Config.load()
    print(f"{args.tag}: {len(cases)} cases, variant {args.variant}, live={args.live}")
    res = run(
        cases, variant=args.variant, live=args.live, tag=args.tag, cfg=cfg, workers=args.workers
    )
    spent = sum(r["efficiency"]["cost_usd"] for r in res["cases"].values())
    print(f"{args.tag}: done, ${spent:.4f} this run; E01 ledger total ${cfg.spent():.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
