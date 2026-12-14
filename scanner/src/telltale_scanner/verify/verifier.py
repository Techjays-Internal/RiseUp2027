"""Verify node: AST check → target tests (vs baseline) → smoke run → coverage.

Returns a ``VerifyReport`` (core model), details for the scan report, and feedback for the
next Patch attempt when something failed (fix loop, max ``MAX_ATTEMPTS``):

- AST violations or new test failures that point at a patched file → that file's
  decorators are left out next time (``exclude``); with no file to blame, attempt 2 drops
  every decorator in the files the tests touched and attempt 3 keeps only ``init()``.
- A decorated endpoint with no span → that function is left out (reported as a gap).
- A ``parse=`` field that doesn't resolve on the recorded call → dropped (``drop_parse``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_core.backends import ComputeRuntime
from telltale_core.manifest import Manifest
from telltale_core.models import VerifyReport
from telltale_scanner.verify import ast_check
from telltale_scanner.verify.coverage import coverage, coverage_vs_proxy
from telltale_scanner.verify.smoke import SmokeResult, run_smoke
from telltale_scanner.verify.tests_runner import TestRun, new_failures, run_tests

MAX_ATTEMPTS = 3


@dataclass
class VerifyOutcome:
    report: VerifyReport
    details: dict[str, Any]
    feedback: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.report.passed


def smoke_entry(plan: dict[str, Any], repo_model: dict[str, Any]) -> dict[str, Any] | None:
    """Where the smoke run starts: the planned ``init()`` site, else a detected entry."""
    for s in plan.get("steps", []):
        if s["action"] == "add_init":
            return {"file": s["file"], "symbol": s.get("symbol"), "where": s["where"]}
    for ep in repo_model.get("entry_points") or []:
        if ep.get("file") and ep.get("how") != "script":
            return {"file": ep["file"], "symbol": None, "where": "main_guard"}
    return None


def probes_for(patched: Path, manifest: Manifest) -> list[dict[str, Any]]:
    """Every function in the patched tree that carries ``@telltale.capture(endpoint=...)``
    for an endpoint in the manifest."""
    from telltale_scanner.patch import locate  # noqa: PLC0415

    out = []
    for ep in manifest.endpoints:
        if ep.location is None or ep.status == "removed" or (ep.layer or "L3") != "L3":
            continue
        fn = locate.function_in_file(patched / ep.location.file, ep.location.symbol)
        if fn is not None and "telltale.capture" in fn.decorators:
            out.append(
                {"endpoint_id": ep.id, "file": ep.location.file, "qualname": ep.location.symbol}
            )
    return out


def _blamed_files(text: str, patched_py: list[str]) -> list[str]:
    return [f for f in patched_py if re.search(re.escape(f) + r"\b", text)]


def verify_patch(
    *,
    runtime: ComputeRuntime,
    snapshot: Path,
    patched: Path,
    plan: dict[str, Any],
    manifest: Manifest,
    endpoints: list[dict[str, Any]],
    repo_model: dict[str, Any],
    files: list[str],
    attempt: int,
    session_id: str,
    timeout_s: int,
    baseline: TestRun | None,
    baseline_smoke_error: str | None = None,
    prior_feedback: dict[str, Any] | None = None,
    max_attempts: int = MAX_ATTEMPTS,
) -> VerifyOutcome:
    failures: list[str] = []
    warnings: list[str] = []
    prior = prior_feedback or {}
    exclude: set[tuple[str, str]] = {tuple(x) for x in prior.get("exclude", [])}  # type: ignore[misc]
    drop_parse: dict[str, list[str]] = {k: list(v) for k, v in prior.get("drop_parse", {}).items()}

    # 1. AST check over EVERY changed file (anything outside the allowed set fails)
    changed = ast_check.changed_files(snapshot, patched)
    violations = ast_check.check_patch(snapshot, patched, changed)
    failures += [f"AST: {v}" for v in violations]
    patched_py = [f for f in changed if f.endswith(".py")]
    for v in violations:
        f = v.split(":", 1)[0]
        if f.endswith(".py"):
            exclude.add((f, "*"))

    # 2. target tests vs baseline
    tests = run_tests(runtime, patched, timeout_s, name="tests-patched")
    blamed_new = new_failures(baseline, tests) if tests.ran else []
    if blamed_new:
        failures.append(
            f"tests: {len(blamed_new)} new failure(s) after patching: {', '.join(blamed_new[:5])}"
        )
        blamed = _blamed_files(tests.output_tail, patched_py)
        if blamed:
            exclude |= {(f, "*") for f in blamed}
        elif attempt + 1 >= max_attempts:
            exclude.add(("*", "*"))  # last try: init() only
        else:
            exclude |= {(f, "*") for f in patched_py}

    # 3. smoke run with the real SDK
    probes = probes_for(patched, manifest)
    entry = smoke_entry(plan, repo_model)
    smoke = run_smoke(
        runtime,
        patched,
        entry=entry,
        probes=probes,
        manifest=manifest,
        files=files,
        base_url_envs=list(repo_model.get("base_url_envs") or []),
        session_id=session_id,
        timeout_s=timeout_s,
    )
    smoke_problems = list(smoke.problems)
    if (
        baseline_smoke_error
        and smoke.entry_error
        and _same_error(baseline_smoke_error, smoke.entry_error)
    ):
        # the entry point fails the same way before patching: environment, not the patch
        warnings.append(
            f"smoke: entry point fails before patching too ({baseline_smoke_error}); "
            "init() placement checked by AST only"
        )
        smoke_problems = [p for p in smoke_problems if "did not run from the entry" not in p]
        if not probes:
            smoke_problems = [p for p in smoke_problems if "exported no spans" not in p]
    failures += [f"smoke: {p}" for p in smoke_problems]
    for p in probes:
        if p["endpoint_id"] not in smoke.endpoints_matched:
            exclude.add((p["file"], p["qualname"]))
    for c in smoke.parse_checks:
        if c["ok"] is False:
            drop_parse.setdefault(c["parser"], []).extend(e.split(":", 1)[0] for e in c["dropped"])

    # 4. coverage
    cov_before = coverage(snapshot, files, endpoints)
    cov_after = coverage(patched, files, endpoints)
    vs_proxy = coverage_vs_proxy(smoke.span_rows)

    passed = not failures
    report = VerifyReport(
        ast_ok=not violations,
        ast_violations=violations,
        tests_passed=tests.passed,
        tests_total=tests.total,
        baseline_failures=list(baseline.failed) if baseline is not None else [],
        smoke_spans=smoke.spans,
        session_ok=smoke.session_ok,
        endpoints_matched=len(smoke.endpoints_matched),
        endpoints_expected=len(smoke.endpoints_expected),
        attempts=attempt,
        passed=passed,
        failures=failures,
    )
    details = {
        "attempt": attempt,
        "changed_files": changed,
        "tests": tests.to_dict(),
        "new_test_failures": blamed_new,
        "smoke": _smoke_summary(smoke),
        "coverage_before": cov_before,
        "coverage_after": cov_after,
        "coverage_vs_proxy": vs_proxy,
    }
    feedback: dict[str, Any] = {}
    if not passed:
        feedback = {
            "exclude": sorted([list(x) for x in exclude]),
            "drop_parse": {k: sorted(set(v)) for k, v in drop_parse.items()},
            "errors": failures,
        }
    return VerifyOutcome(report=report, details=details, feedback=feedback, warnings=warnings)


def _same_error(a: str, b: str) -> bool:
    return a.splitlines()[-1:] == b.splitlines()[-1:]


def _smoke_summary(s: SmokeResult) -> dict[str, Any]:
    d = s.to_dict()
    d.pop("span_rows", None)
    d["span_count_by_endpoint"] = {}
    for r in s.span_rows:
        if r.get("endpoint_id"):
            d["span_count_by_endpoint"][r["endpoint_id"]] = (
                d["span_count_by_endpoint"].get(r["endpoint_id"], 0) + 1
            )
    return d


def baseline_entry_error(
    runtime: ComputeRuntime,
    snapshot: Path,
    plan: dict[str, Any],
    repo_model: dict[str, Any],
    files: list[str],
    timeout_s: int,
) -> str | None:
    """Run the unpatched entry point once (no probes); its error, if any. ``init()`` isn't
    there yet, so the driver initialises the SDK itself; only the entry error matters."""
    entry = smoke_entry(plan, repo_model)
    if entry is None:
        return None
    from telltale_core.manifest import Manifest as _M  # noqa: PLC0415

    res = run_smoke(
        runtime,
        snapshot,
        entry=entry,
        probes=[],
        manifest=_M(version=1, repo="baseline"),
        files=files,
        base_url_envs=list(repo_model.get("base_url_envs") or []),
        session_id="telltale-baseline",
        timeout_s=timeout_s,
    )
    return res.entry_error
