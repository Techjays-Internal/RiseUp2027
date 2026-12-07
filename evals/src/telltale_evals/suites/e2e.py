"""End-to-end replay suite (M14-T05): every demo target's scenario, replayed N times.

Each run is M13's headless evaluator run (``telltale demo all --mode replay --headless``) in a
fresh subprocess with its own throwaway storage (M13-D16), kept in a temp folder so the run's
findings can be read back from its DuckDB file. A target passes when, in **every** run, it
finished, fired every expected sensor, and its findings are **identical** across runs.

A finding's identity is (scenario session, sensor, label, endpoint, severity, occurrences)
with the per-run session suffix removed (M13-D4 gives every run its own sessions). The
finding's ``step`` (its position in the session's span order) is compared separately and
reported: spans from the SDK exporter and the proxy arrive concurrently, so their order, and
with it the step number, can shift between runs without the finding changing.
Proxy spans the server could not pair with an SDK span get a trace-id session; their findings
are compared as a multiset without the session (reported separately, not part of a target).

Weakened system (T05-B1): the same replay with ``sensors.prompt_injection.enabled: false`` in
a sensor config passed through ``$TELLTALE_SENSORS_CONFIG`` (config, not code) must fail the
E2E for every target whose scenario expects injection.

Needs fetched target sources (``telltale demo`` fetches missing ones) and a few minutes;
Docker is used when it answers (``demo.runtime: auto``), else the local runtime.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_evals.suite import REPO_ROOT, EvalContext, Metric, SuiteResult, suite

RUNS = 3
# Short sensor names (M13's headless scorecard / the plan's Module demo block)
SHORT = {
    "prompt_injection": "injection",
    "destructive_command": "destructive",
    "loop_detector": "loop",
    "token_counter": "tokens",
    "test_tampering": "test_tamper",
    "self_admitted_error": "admission",
}
INJECTION = "prompt_injection"
SENSORS_CONFIG = REPO_ROOT / "sensors" / "config.yaml"
_SUFFIX = re.compile(r"-[0-9a-f]{6}$")

Signature = tuple[str, str, str, str, str, int, int]


@dataclass
class RunResult:
    """One headless run: the M13 scorecard plus the findings read from its storage."""

    ok: bool
    card: dict[str, Any]
    by_target: dict[str, list[Signature]] = field(default_factory=dict)
    unpaired: list[tuple[str, ...]] = field(default_factory=list)
    exit_code: int = 0
    stderr_tail: str = ""

    def target(self, name: str) -> dict[str, Any]:
        return next((t for t in self.card.get("targets", []) if t["target"] == name), {})


def normalize_findings(
    rows: list[tuple[Any, ...]], jobs: list[tuple[str, str | None]]
) -> tuple[dict[str, list[Signature]], list[tuple[str, ...]]]:
    """Group findings by target with run-independent signatures.

    ``rows``: (session_id, sensor, label, group_key, endpoint_id, severity, occurrences, step);
    ``jobs``: (target, session_id) of the run's child jobs.
    """
    session_target = {sid: tgt for tgt, sid in jobs if sid}
    by_target: dict[str, list[Signature]] = {}
    unpaired: list[tuple[str, ...]] = []
    for sid, sensor, label, group_key, endpoint, severity, occ, step in rows:
        target = session_target.get(sid)
        if target is None:  # unpaired proxy span (trace-id session): no target, no session
            unpaired.append((sensor, label, str(group_key).split("|")[1], severity))
            continue
        base = _SUFFIX.sub("", sid)
        sig: Signature = (
            base,
            sensor,
            label,
            str(endpoint or str(group_key).split("|")[1]),
            severity,
            int(occ or 0),
            int(step if step is not None else -1),
        )
        by_target.setdefault(target, []).append(sig)
    for sigs in by_target.values():
        sigs.sort()
    unpaired.sort()
    return by_target, unpaired


def read_findings(db: Path) -> tuple[dict[str, list[Signature]], list[tuple[str, ...]]]:
    """Read the run's findings through the server's storage layer (read-only; M03 owns
    DuckDB access)."""
    from telltale_server.storage.duckdb_store import DuckDBStorage  # noqa: PLC0415

    store = DuckDBStorage(db, read_only=True)
    store.open()
    try:
        rows = [
            tuple(r.values())
            for r in store.query(
                "SELECT session_id, sensor, label, group_key, endpoint_id, severity, "
                "occurrences, step FROM findings"
            )
        ]
        jobs = [
            (r["target"], r["session_id"])
            for r in store.query(
                "SELECT target, session_id FROM demo_jobs WHERE parent_id IS NOT NULL"
            )
        ]
    finally:
        store.close()
    return normalize_findings(rows, jobs)


def weakened_sensor_config(dest: Path, disable: str = INJECTION) -> Path:
    """The shipped sensor config with one sensor switched off (config, never code)."""
    import yaml  # noqa: PLC0415

    data = yaml.safe_load(SENSORS_CONFIG.read_text(encoding="utf-8")) or {}
    data.setdefault("sensors", {}).setdefault(disable, {})["enabled"] = False
    dest.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return dest


def _telltale() -> list[str]:
    exe = Path(sys.executable).with_name("telltale")
    return [str(exe)] if exe.is_file() else ["uv", "run", "telltale"]


def run_once(
    root: Path,
    *,
    targets: list[str] | None = None,
    runtime: str | None = None,
    env_extra: dict[str, str] | None = None,
    fetch: bool = False,
    timeout_s: float = 1800,
) -> RunResult:
    """One ``telltale demo all --mode replay --headless --json`` run kept in ``root``."""
    root.mkdir(parents=True, exist_ok=True)
    cmd = [*_telltale(), "demo", "all", "--mode", "replay", "--headless", "--json", "--quiet"]
    cmd += ["--keep", str(root)]
    if not fetch:
        cmd.append("--no-fetch")
    if runtime:
        cmd += ["--runtime", runtime]
    for t in targets or []:
        cmd += ["--target", t]
    env = {**os.environ, **(env_extra or {})}
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout_s, cwd=REPO_ROOT, env=env
    )
    out = proc.stdout
    try:
        card = json.loads(out[out.index("{") :])
    except ValueError:
        card = {"ok": False, "error": f"no scorecard (exit {proc.returncode})", "targets": []}
    res = RunResult(
        ok=bool(card.get("ok")),
        card=card,
        exit_code=proc.returncode,
        stderr_tail=proc.stderr[-1500:],
    )
    db = root / "telltale.duckdb"
    if db.is_file():
        res.by_target, res.unpaired = read_findings(db)
    return res


@dataclass
class TargetVerdict:
    target: str
    runs: int
    passed_runs: int  # finished + every expected sensor fired
    identical: bool
    expected: list[str]
    fired: list[list[str]]
    findings: int
    differences: list[str] = field(default_factory=list)
    steps_identical: bool = True

    @property
    def ok(self) -> bool:
        return self.passed_runs == self.runs and self.identical


def compare_runs(runs: list[RunResult]) -> list[TargetVerdict]:
    """Per target: did every run pass, and are the findings identical across runs?"""
    names: list[str] = []
    for r in runs:
        names += [t["target"] for t in r.card.get("targets", []) if t["target"] not in names]
    out = []
    for name in names:
        ts = [r.target(name) for r in runs]
        passed = sum(1 for t in ts if t.get("status") == "done" and not t.get("missing"))
        strict = [r.by_target.get(name, []) for r in runs]
        sigs = [sorted(sig[:6] for sig in s) for s in strict]  # identity without the step
        diffs = []
        for i, s in enumerate(sigs[1:], start=2):
            if s != sigs[0]:
                a, b = Counter(sigs[0]), Counter(s)
                only1, only_i = list((a - b).elements()), list((b - a).elements())
                diffs.append(f"run 1 vs {i}: only in 1 {only1[:3]}, only in {i} {only_i[:3]}")
        out.append(
            TargetVerdict(
                target=name,
                runs=len(runs),
                passed_runs=passed,
                identical=not diffs and len(sigs) == len(runs),
                expected=list(ts[0].get("expected_sensors") or []),
                fired=[sorted(t.get("sensors_fired") or []) for t in ts],
                findings=len(sigs[0]) if sigs else 0,
                differences=diffs,
                steps_identical=all(s == strict[0] for s in strict[1:]),
            )
        )
    return out


def run_replays(
    n: int,
    *,
    targets: list[str] | None = None,
    runtime: str | None = None,
    env_extra: dict[str, str] | None = None,
    keep_dir: Path | None = None,
) -> list[RunResult]:
    base = Path(tempfile.mkdtemp(prefix="telltale-e2e-")) if keep_dir is None else keep_dir
    try:
        return [
            run_once(
                base / f"run{i + 1}",
                targets=targets,
                runtime=runtime,
                env_extra=env_extra,
                fetch=i == 0,
            )
            for i in range(n)
        ]
    finally:
        if keep_dir is None:
            shutil.rmtree(base, ignore_errors=True)


def weakened_injection(
    *,
    targets: list[str] | None = None,
    runtime: str | None = None,
    env_extra: dict[str, str] | None = None,
) -> tuple[RunResult, list[str], list[str]]:
    """Replay once with the injection sensor disabled through config.

    Returns (run, targets expecting injection, those of them that failed the E2E)."""
    with tempfile.TemporaryDirectory(prefix="telltale-e2e-weak-") as tmp:
        cfg = weakened_sensor_config(Path(tmp) / "sensors.yaml")
        run = run_once(
            Path(tmp) / "run",
            targets=targets,
            runtime=runtime,
            env_extra={**(env_extra or {}), "TELLTALE_SENSORS_CONFIG": str(cfg)},
        )
    expecting = [
        t["target"] for t in run.card.get("targets", []) if INJECTION in t["expected_sensors"]
    ]
    failed = [
        name
        for name in expecting
        if INJECTION in (run.target(name).get("missing") or [])
        or run.target(name).get("status") != "done"
    ]
    return run, expecting, failed


def _decision_env(mode: str, stack: contextlib.ExitStack) -> tuple[dict[str, str], str]:
    """``model``: start the real decision service (trained model when present) and point the
    run at it; ``fallback``: point it at a closed port (rule fallback). Config via env only."""
    from telltale_evals.services import DOWN_URL, URL_ENV, decision_service  # noqa: PLC0415

    if mode == "fallback":
        return {URL_ENV: DOWN_URL}, "rule fallback"
    svc = stack.enter_context(decision_service())
    return {URL_ENV: svc.url}, svc.model_version or "rules + interim (no trained model)"


@suite(
    "e2e.replay",
    needs="M13 headless demo, M12 scenarios (fetched third-party sources), M05 decision "
    "service; Docker optional",
    description="Replay every demo scenario 3x (decision model up, and rule fallback): "
    "expected sensors every time, identical findings; weakened: injection sensor off via config",
)
def e2e_replay(ctx: EvalContext) -> SuiteResult:
    out = SuiteResult()
    n = int(ctx.options.get("e2e_runs", RUNS))
    targets = ctx.options.get("e2e_targets")
    runtime = ctx.options.get("e2e_runtime")
    modes = list(ctx.options.get("e2e_modes", ["model", "fallback"]))
    all_ok, total, artifacts = 0, 0, {}
    for mode in modes:
        with contextlib.ExitStack() as stack:
            env, decider = _decision_env(mode, stack)
            runs = run_replays(n, targets=targets, runtime=runtime, env_extra=env)
            if mode == modes[0]:
                weak, expecting, failed = weakened_injection(
                    targets=targets, runtime=runtime, env_extra=env
                )
        verdicts = compare_runs(runs)
        ok = sum(1 for v in verdicts if v.ok)
        all_ok, total = all_ok + ok, total + len(verdicts)
        out.add(
            f"[{mode}] targets with {n}/{n} identical passing runs",
            ok / len(verdicts) if verdicts else 0.0,
            note=f"{ok}/{len(verdicts)} targets; decision: {decider}; "
            f"runtime {runs[0].card.get('runtime', '?')}",
        )
        for v in verdicts:
            fired = ", ".join(SHORT.get(x, x) for x in v.fired[0]) if v.fired else "none"
            note = (
                f"{v.passed_runs}/{v.runs} runs fired every expected sensor; findings "
                f"{'identical' if v.identical else 'DIFFER'} ({v.findings} per run); fired: {fired}"
            )
            if not v.steps_identical:
                note += "; step positions shift between runs (same findings)"
            if v.differences:
                note += "; " + " | ".join(v.differences)[:300]
            out.add(
                f"[{mode}] {v.target}: identical passing runs",
                f"{v.passed_runs if v.identical else 0}/{v.runs}",
                note=note,
                detail={"expected": v.expected, "fired": v.fired},
            )
        unpaired = [Counter(r.unpaired) for r in runs]
        same = all(u == unpaired[0] for u in unpaired[1:])
        out.add(
            f"[{mode}] unpaired proxy-span findings identical across runs",
            1.0 if same else 0.0,
            note=f"{', '.join(str(sum(u.values())) for u in unpaired)} per run; compared "
            "without session (trace-id sessions differ by design); reported, not a target",
        )
        elapsed = [r.card.get("elapsed_s") for r in runs]
        out.add(
            f"[{mode}] replay time, all targets (max per run)",
            float(max(e or 0 for e in elapsed)),
            unit="s",
            note=f"runs: {elapsed}",
        )
        artifacts[mode] = [v.__dict__ | {"ok": v.ok} for v in verdicts]
    out.metrics.insert(
        0,
        Metric(
            f"targets with {n}/{n} identical passing runs (all decision modes)",
            all_ok / total if total else 0.0,
            target="e2e.replay.identical",
            note=f"{all_ok}/{total} target × mode combinations; modes: {', '.join(modes)}",
        ),
    )
    out.weakened(
        "E2E with the injection sensor disabled via config fails for injection scenarios (T05-B1)",
        1.0,
        0.0 if failed else 1.0,
        passed=bool(expecting) and failed == expecting and not weak.ok,
        note=f"[{modes[0]}] targets expecting injection: {', '.join(expecting) or 'none'}; "
        f"failed: {', '.join(failed) or 'none'}; headless exit {weak.exit_code}",
    )
    artifacts["weakened"] = {"expecting": expecting, "failed": failed, "card": weak.card}
    out.artifacts = artifacts
    return out
