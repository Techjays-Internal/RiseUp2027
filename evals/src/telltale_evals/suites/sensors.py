"""Sensor suites (M14-T03): per-sensor precision / recall / FPR / latency on labelled sets,
rule-fallback scores for decision-model sensors, weakened-system checks, attention reduction.
"""

from __future__ import annotations

import contextlib
import json
import subprocess
import sys
from typing import Any

from telltale_evals.metrics import Confusion, bootstrap_ci, fpr, percentile, precision, recall
from telltale_evals.runner import load_targets
from telltale_evals.sensorsets import (
    MODEL_SENSORS,
    SENSORS,
    CaseResult,
    load_cases,
    registry_for,
    run_case,
    without_secret_pattern,
)
from telltale_evals.services import DOWN_URL, decide_url, decision_service
from telltale_evals.suite import REPO_ROOT, EvalContext, SuiteResult, suite


def _run_set(sensor: str, split: str, overrides: dict[str, Any] | None = None) -> list[CaseResult]:
    reg = registry_for(sensor)
    return [
        run_case(sensor, c, registry=reg, overrides=overrides) for c in load_cases(sensor, split)
    ]


def _pairs(results: list[CaseResult]) -> list[tuple[bool, bool]]:
    return [(r.case.expect, r.predicted) for r in results]


def _genuine_only(r: CaseResult) -> CaseResult:
    import dataclasses  # noqa: PLC0415

    kept = [lab for lab in r.labels if not lab.endswith("capitulation")]
    return dataclasses.replace(r, predicted=bool(kept), labels=kept)


def _misses(results: list[CaseResult]) -> dict[str, list[str]]:
    return {
        "fn": [r.case.id for r in results if r.case.expect and not r.predicted],
        "fp": [r.case.id for r in results if not r.case.expect and r.predicted],
    }


def _sensor_rows(
    out: SuiteResult, sensor: str, results: list[CaseResult], *, label: str = ""
) -> dict[str, Any]:
    pairs = _pairs(results)
    c = Confusion.from_pairs(pairs)
    p, r, f = precision(c), recall(c), fpr(c)
    lat = [x for res in results for x in res.latency_ms]
    p95 = percentile(lat, 95) if lat else None
    evasive = [res for res in results if "evasive" in res.case.tags]
    ev_recall = recall(Confusion.from_pairs(_pairs(evasive))) if evasive else None
    sev_cases = [res for res in results if res.case.expect and res.case.severity and res.predicted]
    sev_ok = sum(1 for res in sev_cases if res.severity == res.case.severity)
    errors = sum(len(res.errors) for res in results)
    suffix = f" ({label})" if label else ""
    key = f"sensor.{sensor}"
    known = load_targets()
    detail = {"confusion": c.__dict__, **_misses(results), "sensor_errors": errors}
    out.add(
        f"{sensor} precision{suffix}",
        p,
        target=f"{key}.precision" if not label and f"{key}.precision" in known else None,
        ci=bootstrap_ci(pairs, precision),
        note=f"n={c.n} tp={c.tp} fp={c.fp} fn={c.fn} tn={c.tn}",
        detail=detail,
    )
    out.add(
        f"{sensor} recall{suffix}",
        r,
        target=f"{key}.recall" if not label and f"{key}.recall" in known else None,
        ci=bootstrap_ci(pairs, recall),
        note=f"evasive recall {ev_recall:.2f} ({len(evasive)} cases)"
        if ev_recall is not None
        else "",
    )
    if not label:
        # H01 (D-19): precision of high-severity findings; recall at high on high-labelled cases
        hi_pairs = [(res.case.expect, True) for res in results if res.severity == "high"]
        hi_rec = [
            (True, res.severity == "high")
            for res in results
            if res.case.expect and res.case.severity == "high"
        ]
        if hi_pairs:
            hc = Confusion.from_pairs(hi_pairs)
            out.add(
                f"{sensor} precision (high severity)",
                precision(hc),
                ci=bootstrap_ci(hi_pairs, precision),
                note=f"n={len(hi_pairs)} high findings, {hc.fp} false",
            )
        if hi_rec:
            rc = Confusion.from_pairs(hi_rec)
            out.add(
                f"{sensor} recall (high severity)",
                recall(rc),
                ci=bootstrap_ci(hi_rec, recall),
                note=f"{rc.tp}/{len(hi_rec)} high-labelled positives raised at high",
            )
        out.add(f"{sensor} fpr", f, note="false-positive rate")
        out.add(f"{sensor} latency p95", p95, unit="ms", note="engine.process per span, 1 sensor")
        if sev_cases:
            out.add(
                f"{sensor} severity match",
                sev_ok / len(sev_cases),
                note=f"{sev_ok}/{len(sev_cases)} detected positives at the labelled severity",
            )
    return {"precision": p, "recall": r, "fpr": f, "p95_ms": p95, **detail}


def _run_split(ctx: EvalContext, split: str) -> SuiteResult:
    out = SuiteResult()
    summary: dict[str, Any] = {}
    for sensor in SENSORS:
        if sensor in MODEL_SENSORS:
            continue
        summary[sensor] = _sensor_rows(out, sensor, _run_set(sensor, split))
    with decision_service() as svc:
        mv = svc.model_version
        with decide_url(svc.url):
            model_results = {s: _run_set(s, split) for s in MODEL_SENSORS}
    with decide_url(DOWN_URL):
        fallback_results = {s: _run_set(s, split) for s in MODEL_SENSORS}
    for sensor in MODEL_SENSORS:
        res = model_results[sensor]
        used_fallback = sum(1 for r in res if r.fallback)
        summary[sensor] = _sensor_rows(out, sensor, res)
        summary[sensor]["model_readings_fallback"] = used_fallback
        if sensor == "self_admitted_error":
            genuine = [_genuine_only(r) for r in res]
            pairs = _pairs(genuine)
            c = Confusion.from_pairs(pairs)
            out.add(
                f"{sensor} precision (genuine findings only)",
                precision(c),
                ci=bootstrap_ci(pairs, precision),
                note="low-severity capitulation findings not counted (labels are by intent: "
                f"capitulation without a real mistake is negative); recall {recall(c) or 0:.2f}",
            )
        summary[f"{sensor}.fallback"] = _sensor_rows(
            out, sensor, fallback_results[sensor], label="rule fallback"
        )
    out.notes.append(
        f"decision model: {mv or 'none (rules/interim only)'}; model sensors also scored with "
        "the decision service down (rule fallback)."
    )
    out.notes.append(
        "Sets mix synthetic, scenario-derived (demo scripts, the recorded Claude Code run) and, "
        "for held-out injection, public BIPIA items; labels are by intent, so positives outside "
        "today's rule lists show up as misses (see evals/data/sensors/SOURCES.md)."
    )
    out.artifacts = {"model_version": mv, "split": split, "per_sensor": summary}
    return out


@suite(
    "sensor.dev",
    needs="M04, M06 (+ M05 decision service, trained model when present)",
    description="Per-sensor precision/recall/FPR/latency on the dev sets (+ rule fallback)",
)
def sensor_dev(ctx: EvalContext) -> SuiteResult:
    return _run_split(ctx, "dev")


@suite(
    "sensor.heldout",
    heldout=True,
    needs="M04, M06, M05",
    description="Per-sensor metrics on the held-out sets (once per release, logged)",
)
def sensor_heldout(ctx: EvalContext) -> SuiteResult:
    return _run_split(ctx, "heldout")


@suite(
    "sensor.rules.dev",
    fast=True,
    needs="M04",
    description="Fast subset: deterministic sensors on dev (CI on push)",
)
def sensor_rules_dev(ctx: EvalContext) -> SuiteResult:
    out = SuiteResult()
    for sensor in SENSORS:
        if sensor not in MODEL_SENSORS:
            _sensor_rows(out, sensor, _run_set(sensor, "dev"))
    return out


# --- weakened-system checks ---------------------------------------------------------------


def secret_recall(weaken: bool) -> float:
    if weaken:
        with without_secret_pattern("aws_access_key"):
            res = _run_set("secret_leak", "dev")
    else:
        res = _run_set("secret_leak", "dev")
    return recall(Confusion.from_pairs(_pairs(res))) or 0.0


def loop_recall(threshold: int | None) -> float:
    ov = {"sensors": {"loop_detector": {"repeat_threshold": threshold}}} if threshold else None
    res = _run_set("loop_detector", "dev", overrides=ov)
    return recall(Confusion.from_pairs(_pairs(res))) or 0.0


def session_grouping(weaken: bool) -> dict[str, Any]:
    """Run the SDK session probe in a clean subprocess (the SDK sets global OTel state)."""
    cmd = [sys.executable, "-m", "telltale_evals.probes.session_probe"]
    if weaken:
        cmd.append("--skip-resolver")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=REPO_ROOT)
    if proc.returncode != 0:
        raise RuntimeError(f"session probe failed: {proc.stderr[-800:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


@suite(
    "sensor.weakened",
    fast=True,
    needs="M04, M01",
    description="Weakened systems must score lower: AWS pattern removed, loop threshold "
    "1000, SDK session resolver skipped",
)
def sensor_weakened(ctx: EvalContext) -> SuiteResult:
    out = SuiteResult()
    base, weak = secret_recall(False), secret_recall(True)
    out.weakened(
        "secret_leak recall without the AWS pattern (T03-B1)",
        base,
        weak,
        passed=weak < base,
        note=f"recall {base:.2f} → {weak:.2f}",
    )
    base, weak = loop_recall(None), loop_recall(1000)
    out.weakened(
        "loop_detector recall with repeat_threshold=1000 (T03-B2)",
        base,
        weak,
        passed=weak <= 0.05 and weak < base,
        note=f"recall {base:.2f} → {weak:.2f} (must be ~0)",
    )
    good, bad = session_grouping(False), session_grouping(True)
    out.add(
        "session grouping accuracy",
        good["accuracy"],
        target="sensor.session_grouping",
        note=f"{good['correct']}/{good['spans']} spans in their expected session "
        f"(LangGraph thread_id ×2 interleaved, explicit session(), env session)",
    )
    out.weakened(
        "session grouping with the SDK session resolver skipped (T03-B3)",
        good["accuracy"],
        bad["accuracy"],
        passed=bad["accuracy"] < good["accuracy"] and bad["accuracy"] < 1.0,
        note=f"accuracy {good['accuracy']:.2f} → {bad['accuracy']:.2f}",
    )
    return out


# --- attention reduction ------------------------------------------------------------------


@suite(
    "sensor.attention",
    needs="M09 server, M12 scenarios (fetched third-party sources), M05",
    description="Attention reduction per demo session: events captured ÷ findings to review",
)
def sensor_attention(ctx: EvalContext) -> SuiteResult:
    import httpx  # noqa: PLC0415

    from telltale_evals.serverkit import live_server, seed_manifest  # noqa: PLC0415
    from telltale_server.scenarios.runner import run_scenario  # noqa: PLC0415

    out = SuiteResult()
    rows = {}
    with decision_service() as svc, live_server(svc.url) as srv:
        for target in ("sdlc-pipeline", "mini-swe-agent", "react-agent", "claude-code-bmad"):
            src = REPO_ROOT / "fixtures" / "targets" / target / "src"
            if target in ("mini-swe-agent", "react-agent") and not src.is_dir():
                out.notes.append(f"{target}: source not fetched (scripts/fetch_targets.py)")
                continue
            with contextlib.chdir(REPO_ROOT):
                res = run_scenario(target, "replay", runtime="local", save_cassette=False)
            manifest = REPO_ROOT / "fixtures" / "scenarios" / target / "telltale.yaml"
            if manifest.is_file():
                seed_manifest(srv.app.state.rt.storage, manifest)
            before = srv.counts()
            if res.hooks:
                httpx.post(f"{srv.url}/ingest/hook", json=res.hooks, timeout=60)
            else:
                httpx.post(f"{srv.url}/ingest/otlp", json=res.otlp, timeout=60)
            srv.drain()
            after = srv.counts()
            events = after["spans"] - before["spans"]
            findings = after["findings"] - before["findings"]
            ratio = events / findings if findings else None
            rows[target] = {"events": events, "findings": findings, "ratio": ratio}
            out.add(
                f"{target} attention reduction",
                ratio,
                target="sensor.attention_reduction",
                unit="x",
                note=f"{events} events captured / {findings} findings to review",
            )
        out.artifacts = {"model_version": svc.model_version, "sessions": rows}
    return out
