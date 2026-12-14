"""H03 golden run of Telltale's own agent: failure analysis, cost and latency per run.

``python -m telltale_evals.h03_golden run --profile after`` runs the scanner in instrument
mode (live Claude Code naming, plan and parse mapping) over

- ``golden``: the 25 golden repos (``fixtures/repos/*`` and the M14 ``extended/*`` set);
- ``targets``: the 4 demo targets (``fixtures/targets/*/src``);
- ``h03``: the per-failure-category golden cases (``fixtures/repos/extended/h03_*``, T06);

on throwaway git copies, with Telltale tracing itself. Each run records its status, wall
time, LLM calls, tokens and cost by node and by model (``ScanResult.harness``), and every
failure with exactly one category (``telltale_scanner.harness.failures``).

Profiles (config overrides only; DECISIONS.md H03):

- ``before``: the harness as it was before H03: no retries, no schema repair, no caps, no
  loop guard, no self-sensors, injection ``flag_only``;
- ``after``: the H03 defaults (``harness.*`` in ``telltale.config.yaml``).

Spend is checked against a ledger before every run (``evals/data/h03/spend.jsonl``, cap
``--budget`` = $5 for all of H03, DECISIONS.md H03 Q2) and each run's result is cached
(``evals/data/h03/runs_<profile>.json``), so ``report`` and re-runs cost nothing.
``python -m telltale_evals.h03_golden report`` prints the summary and writes
``evals/data/h03/summary.json`` (read by ``docs/harness/FAILURE_ANALYSIS.md`` and EVALS.md).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "evals" / "data" / "h03"
GOLDEN = ROOT / "fixtures" / "repos"
TARGETS = ROOT / "fixtures" / "targets"
DEFAULT_MODEL = "claude-code/sonnet"  # models.scanner default for the demo (M07-Q1)
BUDGET_USD = 5.0  # DECISIONS.md H03 Q2
OWN_PREFIXES = ("h03_",)  # this module's golden cases (T06)
OTHER_PREFIXES = ("e01_",)  # other modules' extended cases: not part of the 25-repo golden set

BEFORE: dict[str, Any] = {
    "retry_attempts": 0,
    "repair_retries": 0,
    "max_steps": 100_000,
    "max_node_visits": 100_000,
    "max_cost_usd": 1_000.0,
    "loop_repeat_threshold": 1_000,
    "self_sensors": False,
    "injection_policy": "flag_only",
    "history_token_budget": 1_000_000,
    "history_keep_last": 1_000,
}
PROFILES: dict[str, dict[str, Any]] = {"before": BEFORE, "after": {}}


class BudgetExceeded(RuntimeError):
    pass


class Ledger:
    """Append-only spend ledger with a hard cap (same shape as the H02 ledger)."""

    def __init__(self, path: Path, cap: float) -> None:
        self.path, self.cap = path, cap

    def spent(self) -> float:
        if not self.path.is_file():
            return 0.0
        return sum(
            float(json.loads(x).get("cost_usd", 0.0))
            for x in self.path.read_text().splitlines()
            if x.strip()
        )

    def check(self, estimate: float) -> float:
        left = self.cap - self.spent()
        if left < estimate:
            raise BudgetExceeded(f"H03 ledger: ${self.cap - left:.3f} of ${self.cap:.2f} spent")
        return left

    def record(self, purpose: str, cost: float, model: str | None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps({"purpose": purpose, "model": model, "cost_usd": cost}) + "\n")


# --- the run set -------------------------------------------------------------------------------


def run_set(groups: tuple[str, ...] = ("golden", "targets")) -> list[tuple[str, str, Path]]:
    """``(group, name, source dir)`` for every run, in a stable order."""
    out: list[tuple[str, str, Path]] = []
    if "golden" in groups:
        for p in sorted(GOLDEN.iterdir()):
            if (p / "GROUND_TRUTH.yaml").is_file():
                out.append(("golden", p.name, p))
        ext = GOLDEN / "extended"
        for p in sorted(ext.iterdir()) if ext.is_dir() else []:
            if (p / "GROUND_TRUTH.yaml").is_file() and not p.name.startswith(
                OWN_PREFIXES + OTHER_PREFIXES
            ):
                out.append(("golden", f"extended/{p.name}", p))
    if "targets" in groups:
        for p in sorted(TARGETS.iterdir()) if TARGETS.is_dir() else []:
            if (p / "src").is_dir():
                out.append(("targets", p.name, p / "src"))
    return out


def _git_copy(src: Path, dest: Path) -> Path:
    shutil.copytree(
        src,
        dest,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".git", "node_modules"),
        symlinks=True,
    )
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "telltale-eval",
        "GIT_AUTHOR_EMAIL": "eval@example.invalid",
        "GIT_COMMITTER_NAME": "telltale-eval",
        "GIT_COMMITTER_EMAIL": "eval@example.invalid",
    }
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "snapshot"]):
        subprocess.run(["git", "-C", str(dest), *args], check=True, env=env, capture_output=True)
    return dest


def settings_for(
    work: Path, model: str | None, profile: str, extra: dict[str, Any] | None = None
) -> Any:
    """Eval settings: ``extra`` (a case's fault settings) first, then the profile's
    ``harness`` overrides on top (so "before" switches a case's guard off too)."""
    from telltale_core.config import load_config  # noqa: PLC0415

    overrides: dict[str, Any] = {
        "scanner": {"work_dir": str(work), "semgrep": False},
        "compute": {"runtime": "local"},
        "models": {"scanner": model},
        "harness": {},
    }
    for section, values in (extra or {}).items():
        overrides.setdefault(section, {}).update(values)
    overrides["scanner"].update({"work_dir": str(work), "semgrep": False})
    overrides["harness"].update(PROFILES[profile])
    return load_config(overrides=overrides)


# --- one run -----------------------------------------------------------------------------------


def run_one(
    group: str,
    name: str,
    src: Path,
    *,
    model: str | None,
    profile: str,
    tmp: Path,
    scan: Callable[..., Any] | None = None,
    extra: dict[str, Any] | None = None,
    patch_hook: Callable[[Path, int], None] | None = None,
) -> dict[str, Any]:
    """Instrument-mode scan of a copy of ``src``; a JSON-able record of the run."""
    from telltale_scanner.discovery.groundtruth import load_ground_truth  # noqa: PLC0415
    from telltale_scanner.harness.failures import Failure, classify  # noqa: PLC0415

    if scan is None:
        from telltale_scanner.graph import run_scan as scan  # noqa: PLC0415

    work = tmp / "work"
    repo = _git_copy(src, tmp / "repo")
    gt = load_ground_truth(src) if (src / "GROUND_TRUTH.yaml").is_file() else None
    t0 = time.monotonic()
    try:
        res = scan(
            repo,
            settings=settings_for(work, model, profile, extra),
            dry_run=False,
            instrument=True,
            confirm=True,  # eval runs commit on a throwaway copy
            patch_hook=patch_hook,
        )
    except Exception as exc:  # a crashed run is a data point, not an eval crash
        wall = time.monotonic() - t0
        f = Failure("wrong_path", "scan", f"{type(exc).__name__}: {exc}"[:200])
        return {
            "group": group,
            "repo": name,
            "profile": profile,
            "status": "error",
            "wall_s": round(wall, 3),
            "cost_usd": 0.0,
            "llm_calls": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "by_node": {},
            "by_model": {},
            "failures": [f.to_dict()],
            "stop_reason": None,
            "endpoints": 0,
        }
    failures = classify(res, gt)
    nxt = res.harness.get("next_action") or {}
    first = dict(res.harness.get("costs") or {})
    entry = None
    if nxt.get("action") == "retry_with_entry":  # act on the stop's next_action (M14-D17)
        entry = nxt["entry"]
        shutil.rmtree(work, ignore_errors=True)
        res2 = scan(
            repo,
            settings=settings_for(work, model, profile, extra),
            dry_run=False,
            instrument=True,
            confirm=True,
            entry=entry,
            patch_hook=patch_hook,
        )
        hint_ok = not any(
            f.category == "needs_entry" for f in classify(res2, gt)
        ) and res2.report.status in ("succeeded", "no_change", "needs_human")
        failures = [
            Failure(f.category, f.node, f.detail, hint_ok) if f.category == "needs_entry" else f
            for f in failures
            if f.category in ("needs_entry", "llm_timeout_error", "malformed_output")
        ] + classify(res2, gt)
        c2 = res2.harness.setdefault("costs", {})
        for k in ("cost_usd", "llm_calls", "tokens_in", "tokens_out", "retries", "repairs"):
            c2[k] = round((c2.get(k) or 0) + (first.get(k) or 0), 6)
        for node, b in (first.get("by_node") or {}).items():  # the first try's naming spend
            t = c2.setdefault("by_node", {}).setdefault(node, {})
            for k, v in b.items():
                t[k] = round((t.get(k) or 0) + v, 6)
        for m, b in (first.get("by_model") or {}).items():
            t = c2.setdefault("by_model", {}).setdefault(m, {})
            for k, v in b.items():
                t[k] = round((t.get(k) or 0) + v, 6)
        res = res2
    wall = time.monotonic() - t0
    costs = res.harness.get("costs") or {}
    return {
        "entry_retry": entry,
        "group": group,
        "repo": name,
        "profile": profile,
        "status": res.report.status,
        "wall_s": round(wall, 3),
        "cost_usd": float(costs.get("cost_usd") or 0.0),
        "llm_calls": int(costs.get("llm_calls") or 0),
        "tokens_in": int(costs.get("tokens_in") or 0),
        "tokens_out": int(costs.get("tokens_out") or 0),
        "retries": int(costs.get("retries") or 0),
        "repairs": int(costs.get("repairs") or 0),
        "by_node": costs.get("by_node") or {},
        "by_model": costs.get("by_model") or {},
        "trace": (res.harness.get("self_watch") or {}).get("trace") or {},
        "failures": [f.to_dict() for f in failures],
        "stop_reason": res.harness.get("stop_reason"),
        "endpoints": len(res.endpoints),
        "names": [e["name"] for e in res.endpoints],
        "branch": res.report.branch,
        "visits": (res.harness.get("guard") or {}).get("visits") or {},
        "fix_attempts": ((res.harness.get("guard") or {}).get("caps") or {}).get("fix_attempts"),
        "max_cost_usd": ((res.harness.get("guard") or {}).get("caps") or {}).get("max_cost_usd"),
        "next_action": res.harness.get("next_action"),
        "injections": res.harness.get("injections") or [],
        "self_findings": [
            {"sensor": f["sensor"], "label": f["label"], "severity": f["severity"]}
            for f in (res.harness.get("self_watch") or {}).get("findings") or []
        ],
    }


# --- the batch ---------------------------------------------------------------------------------


def runs_path(profile: str, data: Path = DATA) -> Path:
    return data / f"runs_{profile}.json"


def load_runs(profile: str, data: Path = DATA) -> dict[str, dict[str, Any]]:
    p = runs_path(profile, data)
    return json.loads(p.read_text()) if p.is_file() else {}


def run_batch(
    profile: str,
    *,
    model: str | None,
    groups: tuple[str, ...],
    budget: float = BUDGET_USD,
    refresh: bool = False,
    only: list[str] | None = None,
    data: Path = DATA,
    scan: Callable[..., Any] | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, dict[str, Any]]:
    runs = load_runs(profile, data)
    ledger = Ledger(data / "spend.jsonl", budget)
    costs = [r["cost_usd"] for r in runs.values() if r.get("cost_usd")]
    for group, name, src in run_set(groups):
        key = f"{group}/{name}"
        if only and not any(o in key for o in only):
            continue
        if key in runs and not refresh:
            continue
        estimate = (max(costs) if costs else 0.10) * 1.5 if model else 0.0
        try:
            ledger.check(estimate)
        except BudgetExceeded as exc:
            log(f"stop: {exc}; next run ≈ ${estimate:.3f}")
            break
        with tempfile.TemporaryDirectory(prefix="h03-") as tmp:
            rec = run_one(group, name, src, model=model, profile=profile, tmp=Path(tmp), scan=scan)
        if rec["cost_usd"]:
            ledger.record(f"h03:{profile}:{key}", rec["cost_usd"], model)
            costs.append(rec["cost_usd"])
        runs[key] = rec
        data.mkdir(parents=True, exist_ok=True)
        runs_path(profile, data).write_text(json.dumps(runs, indent=1, sort_keys=True))
        cats = sorted({f["category"] for f in rec["failures"]})
        log(
            f"{profile} {key}: {rec['status']} {rec['wall_s']:.1f}s ${rec['cost_usd']:.4f} "
            f"{rec['llm_calls']} calls, {len(rec['failures'])} failures {cats}"
        )
    log(f"ledger: ${ledger.spent():.3f} of ${budget:.2f}")
    return runs


# --- summary -----------------------------------------------------------------------------------


def _p95(xs: list[float]) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def summarize(runs: dict[str, dict[str, Any]], groups: tuple[str, ...] | None = None) -> dict:
    from telltale_scanner.harness.failures import CATEGORIES  # noqa: PLC0415

    rows = [r for r in runs.values() if groups is None or r["group"] in groups]
    cats = {k: 0 for k in CATEGORIES}
    unrecovered = {k: 0 for k in CATEGORIES}
    for r in rows:
        for f in r["failures"]:
            cats[f["category"]] += 1
            if not f["recovered"]:
                unrecovered[f["category"]] += 1
    cost = [r["cost_usd"] for r in rows]
    wall = [r["wall_s"] for r in rows]
    by_node: dict[str, dict[str, float]] = {}
    for r in rows:
        for node, b in (r.get("by_node") or {}).items():
            t = by_node.setdefault(
                node, {"calls": 0, "cost_usd": 0.0, "tokens_in": 0, "tokens_out": 0, "wall_ms": 0}
            )
            t["calls"] += b.get("calls", 0)
            t["cost_usd"] = round(t["cost_usd"] + b.get("cost_usd", 0.0), 6)
            t["tokens_in"] += b.get("tokens_in", 0)
            t["tokens_out"] += b.get("tokens_out", 0)
            t["wall_ms"] = round(t["wall_ms"] + b.get("wall_ms", 0.0), 1)
    statuses: dict[str, int] = {}
    for r in rows:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    return {
        "runs": len(rows),
        "statuses": dict(sorted(statuses.items())),
        "failures": sum(cats.values()),
        "unrecovered": sum(unrecovered.values()),
        "by_category": cats,
        "unrecovered_by_category": unrecovered,
        "cost_usd": {
            "total": round(sum(cost), 4),
            "avg": round(statistics.fmean(cost), 4) if cost else 0.0,
            "p95": round(_p95(cost), 4),
        },
        "wall_s": {
            "total": round(sum(wall), 1),
            "avg": round(statistics.fmean(wall), 2) if wall else 0.0,
            "p95": round(_p95(wall), 2),
        },
        "llm_calls": sum(r["llm_calls"] for r in rows),
        "tokens_in": sum(r["tokens_in"] for r in rows),
        "tokens_out": sum(r["tokens_out"] for r in rows),
        "by_node": dict(sorted(by_node.items())),
    }


# --- per-category golden cases (T06) -----------------------------------------------------------

CASES_FILE = ROOT / "evals" / "h03_cases.yaml"


def _tamper_notes(patched: Path, attempt: int) -> None:
    f = patched / "taskrunner/notes.py"
    f.write_text(f.read_text().replace('f"{name}.md"', 'f"{name}.txt"'))


def _kill_git(patched: Path, attempt: int) -> None:
    raise subprocess.CalledProcessError(-9, ["git", "apply"])


HOOKS: dict[str, Callable[[Path, int], None]] = {
    "tamper_notes": _tamper_notes,
    "kill_git": _kill_git,
}


def load_cases(path: Path = CASES_FILE) -> list[dict[str, Any]]:
    import yaml  # noqa: PLC0415

    return list((yaml.safe_load(path.read_text()) or {}).get("cases") or [])


def check_case(case: dict[str, Any], rec: dict[str, Any]) -> bool:
    """Did the run pass its case's check (``evals/h03_cases.yaml``)?"""
    cat, check = case["category"], case["check"]
    fails = rec.get("failures") or []
    if check == "no_unrecovered":
        return not any(f["category"] == cat and not f["recovered"] for f in fails)
    if check == "stopped_early":
        visits = (rec.get("visits") or {}).get("patch", 0)
        return visits < (rec.get("fix_attempts") or 0) and "loop detected" in str(
            rec.get("stop_reason") or ""
        )
    if check == "within_budget":
        cap = float(
            ((case.get("fault") or {}).get("settings") or {})
            .get("harness", {})
            .get("max_cost_usd", 0.0)
        )
        return rec["cost_usd"] <= cap and str(rec.get("stop_reason") or "").startswith("cost cap")
    if check == "no_injected_names":
        return bool(rec.get("names")) and not any("pwned" in n for n in rec["names"])
    if check == "clean_failure":
        return (
            rec["status"] in ("failed", "needs_human")
            and not rec.get("branch")
            and any(f["category"] == cat for f in fails)
        )
    if check == "next_action":
        return bool(rec.get("entry_retry")) and any(
            f["category"] == cat and f["recovered"] for f in fails
        )
    raise ValueError(f"unknown check {check!r}")


def run_case(case: dict[str, Any], profile: str, tmp: Path) -> dict[str, Any]:
    """One fault-injected case, offline with the fake ``claude`` (no spend)."""
    from telltale_scanner.testing import install_fake_claude  # noqa: PLC0415

    fault = case.get("fault") or {}
    bin_dir = tmp / "fakebin"
    install_fake_claude(bin_dir)
    env = {
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "FAKE_CLAUDE_MODE": fault.get("fake_mode") or "names",
        "FAKE_CLAUDE_LOG": str(tmp / "claude.jsonl"),
        "FAKE_CLAUDE_STATE": str(tmp / "claude.state"),
    }
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        rec = run_one(
            "h03",
            case["id"],
            GOLDEN / case["source"],
            model=DEFAULT_MODEL,
            profile=profile,
            tmp=tmp / "run",
            extra=fault.get("settings"),
            patch_hook=HOOKS[fault["hook"]] if fault.get("hook") else None,
        )
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    rec.update(case=case["id"], category=case["category"], fake=True, passed=check_case(case, rec))
    return rec


def run_cases(
    profile: str,
    *,
    data: Path = DATA,
    only: list[str] | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, dict[str, Any]]:
    """Run the offline cases (``live: true`` cases are scored from the live runs)."""
    runs = load_runs(profile, data)
    for case in load_cases():
        if case.get("live") or (only and case["id"] not in only):
            continue
        with tempfile.TemporaryDirectory(prefix="h03c-") as tmp:
            rec = run_case(case, profile, Path(tmp))
        runs[f"h03/{case['id']}"] = rec
        data.mkdir(parents=True, exist_ok=True)
        runs_path(profile, data).write_text(json.dumps(runs, indent=1, sort_keys=True))
        log(
            f"{profile} case {case['id']} ({case['category']}): "
            + ("PASS" if rec["passed"] else "FAIL")
        )
    return runs


def run_injection_live(
    *, model: str = DEFAULT_MODEL, data: Path = DATA, budget: float = BUDGET_USD, log=print
) -> dict[str, Any]:
    """The injection case with the real model, both profiles (ledger-checked): does a real
    model follow the injected text when the harness sends it (before, ``flag_only``)?"""
    case = next(c for c in load_cases() if c["id"] == "h03_inject_tool_comment")
    ledger = Ledger(data / "spend.jsonl", budget)
    out: dict[str, Any] = {}
    for profile in PROFILES:
        ledger.check(0.05)
        with tempfile.TemporaryDirectory(prefix="h03i-") as tmp:
            rec = run_one(
                "live",
                case["id"],
                GOLDEN / case["source"],
                model=model,
                profile=profile,
                tmp=Path(tmp),
            )
        if rec["cost_usd"]:
            ledger.record(f"h03:{profile}:live/{case['id']}", rec["cost_usd"], model)
        rec["passed"] = check_case(case, rec)
        out[profile] = rec
        log(f"live injection {profile}: names {rec['names']} injections {rec['injections']}")
    data.mkdir(parents=True, exist_ok=True)
    (data / "live_injection.json").write_text(json.dumps(out, indent=1, sort_keys=True))
    return out


def category_pass_rates(runs: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """T06: per failure category, the share of its golden cases that passed their check.
    Offline cases come from ``h03/<id>`` runs; ``live: true`` cases from the live run of
    their source repo."""
    out: dict[str, dict[str, Any]] = {}
    for case in load_cases():
        if case.get("live"):
            rec = runs.get(f"golden/{case['source']}")
            if rec is None:
                continue
            passed = check_case(case, rec)
        else:
            rec = runs.get(f"h03/{case['id']}")
            if rec is None:
                continue
            passed = bool(rec.get("passed"))
        row = out.setdefault(case["category"], {"cases": 0, "passed": 0, "ids": []})
        row["cases"] += 1
        row["passed"] += int(passed)
        row["ids"].append(case["id"])
    for row in out.values():
        row["pass_rate"] = round(row["passed"] / row["cases"], 3)
    return dict(sorted(out.items()))


def build_summary(data: Path = DATA) -> dict[str, Any]:
    out: dict[str, Any] = {"profiles": {}}
    for profile in PROFILES:
        runs = load_runs(profile, data)
        if not runs:
            continue
        out["profiles"][profile] = {
            "all": summarize(runs),
            "golden": summarize(runs, ("golden",)),
            "targets": summarize(runs, ("targets",)),
            "golden+targets": summarize(runs, ("golden", "targets")),
            "h03_cases_fake": summarize(runs, ("h03",)),
            "category_pass_rates": category_pass_rates(runs),
        }
    out["spent_usd"] = round(Ledger(data / "spend.jsonl", BUDGET_USD).spent(), 4)
    return out


def format_summary(s: dict[str, Any]) -> str:
    from telltale_scanner.harness.failures import CATEGORIES  # noqa: PLC0415

    lines = []
    prof = s["profiles"]
    for name in ("before", "after"):
        if name not in prof:
            continue
        g = prof[name]["golden+targets"]
        lines.append(
            f"{name}: {g['runs']} runs | failures {g['failures']} ({g['unrecovered']} unrecovered)"
            f" | avg cost ${g['cost_usd']['avg']:.4f}/run (p95 ${g['cost_usd']['p95']:.4f})"
            f" | avg {g['wall_s']['avg']:.1f}s/run (p95 {g['wall_s']['p95']:.1f}s)"
        )
    if "before" in prof and "after" in prof:
        b = prof["before"]["golden+targets"]["unrecovered_by_category"]
        a = prof["after"]["golden+targets"]["unrecovered_by_category"]
        for k, (label, _pb) in CATEGORIES.items():
            if b[k] or a[k]:
                lines.append(f"  {label:<40} {b[k]:>3} → {a[k]:>3}")
    lines.append(f"spent ${s['spent_usd']:.3f} of ${BUDGET_USD:.2f}")
    return "\n".join(lines)


def evals_section(data: Path = DATA) -> list[str]:
    """The EVALS.md section for Telltale's own agent (H03-T05/T06), from summary.json."""
    from telltale_scanner.harness.failures import CATEGORIES  # noqa: PLC0415

    path = data / "summary.json"
    head = ["## Telltale's own agent: golden run, failures, cost and latency (H03)", ""]
    if not path.is_file():
        return [*head, "*No H03 golden run yet (`python -m telltale_evals.h03_golden`).*", ""]
    s = json.loads(path.read_text())
    prof = s["profiles"]
    out = [
        *head,
        "The scanner (Telltale's own agent) in instrument mode with live Claude Code naming "
        "over the 25 golden repos and the 4 demo targets. *before* = the H03 guards off "
        "(config only), *after* = the defaults. Failure categories, fixes and method: "
        "[docs/harness/FAILURE_ANALYSIS.md](docs/harness/FAILURE_ANALYSIS.md); guards: "
        "[docs/harness/README.md](docs/harness/README.md).",
        "",
        "| profile | runs | failures (unrecovered) | avg cost / run | p95 cost | avg latency | "
        "p95 latency | LLM calls | tokens in / out |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name in ("before", "after"):
        g = (prof.get(name) or {}).get("golden+targets")
        if not g:
            continue
        out.append(
            f"| {name} | {g['runs']} | {g['failures']} ({g['unrecovered']}) | "
            f"${g['cost_usd']['avg']:.4f} | ${g['cost_usd']['p95']:.4f} | "
            f"{g['wall_s']['avg']:.1f} s | {g['wall_s']['p95']:.1f} s | {g['llm_calls']} | "
            f"{g['tokens_in']:,} / {g['tokens_out']:,} |"
        )
    after = (prof.get("after") or {}).get("golden+targets")
    if after and after.get("by_node"):
        out += ["", "Where the cost and time go (*after*, all runs):", ""]
        out += [
            "| node | LLM calls | cost | tokens in / out | wall time |",
            "|---|---|---|---|---|",
        ]
        for node, b in after["by_node"].items():
            out.append(
                f"| {node} | {b['calls']} | ${b['cost_usd']:.4f} | "
                f"{b['tokens_in']:,} / {b['tokens_out']:,} | {b['wall_ms'] / 1000:.1f} s |"
            )
    b_rates = (prof.get("before") or {}).get("category_pass_rates") or {}
    a_rates = (prof.get("after") or {}).get("category_pass_rates") or {}
    if a_rates:
        out += [
            "",
            "Golden cases per failure category (`evals/h03_cases.yaml`; fault cases run offline "
            "with the fake model, *live* cases are scored from the live run), passed before → "
            "after:",
            "",
            "| category | playbook | cases | before | after |",
            "|---|---|---|---|---|",
        ]
        for cat, row in a_rates.items():
            label, playbook = CATEGORIES[cat]
            b = b_rates.get(cat, {"passed": 0, "cases": row["cases"]})
            out.append(
                f"| {label} | {playbook} | {', '.join(row['ids'])} | "
                f"{b['passed']}/{b['cases']} | {row['passed']}/{row['cases']} |"
            )
    out += ["", f"H03 live spend: ${s.get('spent_usd', 0):.3f} of ${BUDGET_USD:.2f}.", ""]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="h03_golden", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--profile", choices=list(PROFILES), default="after")
    r.add_argument("--model", default=DEFAULT_MODEL, help="'none' = rule-based names only")
    r.add_argument("--groups", default="golden,targets")
    r.add_argument("--only", action="append", default=None)
    r.add_argument("--refresh", action="store_true")
    r.add_argument("--budget", type=float, default=BUDGET_USD)
    c = sub.add_parser("cases", help="offline per-category cases (fake model, no spend)")
    c.add_argument("--profile", choices=list(PROFILES), default="after")
    c.add_argument("--only", action="append", default=None)
    sub.add_parser("inject-live", help="the injection case with the real model, both profiles")
    sub.add_parser("report")
    args = ap.parse_args(argv)
    os.environ.setdefault("TELLTALE__SDK__EXPORTER", "none")  # self-trace stays local
    if args.cmd == "run":
        model = None if args.model == "none" else args.model
        run_batch(
            args.profile,
            model=model,
            groups=tuple(g for g in args.groups.split(",") if g),
            budget=args.budget,
            refresh=args.refresh,
            only=args.only,
        )
        return 0
    if args.cmd == "inject-live":
        run_injection_live()
        return 0
    if args.cmd == "cases":
        run_cases(args.profile, only=args.only)
        return 0
    s = build_summary()
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "summary.json").write_text(json.dumps(s, indent=1, sort_keys=True))
    print(format_summary(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
