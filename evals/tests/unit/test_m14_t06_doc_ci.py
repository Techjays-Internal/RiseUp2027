"""M14-T06 — ``EVALS.md`` from the scorecards; CI regression gate and workflow."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from telltale_evals import evalsdoc
from telltale_evals.cli import main as run_main
from telltale_evals.gate import floor_for, gate_card
from telltale_evals.gate import main as gate_main
from telltale_evals.runner import load_targets
from telltale_evals.suite import REPO_ROOT

TARGETS = {
    "x.recall": {"op": ">=", "value": 0.95, "tolerance": 0.02},
    "x.gap": {"op": ">=", "value": 0.85, "tolerance": 0.03, "ci_floor": 0.60},
    "x.model": {"op": ">=", "value": 0.85, "tolerance": 0.03, "needs_model": True},
    "x.latency": {"op": "<", "value": 5.0},
    "x.info": {"op": "report"},
}


def _row(name: str, value: float, target: str | None = None, **kw) -> dict:
    return {
        "name": name,
        "value": value,
        "target": target,
        "weakened": False,
        "unit": "",
        "ci": None,
        "note": "",
        "status": "PASS",
        "target_text": "",
        **kw,
    }


def _card(*rows: dict, artifacts: dict | None = None, status: str = "ok") -> dict:
    return {
        "date": "2026-12-11",
        "split": "dev",
        "suites": [
            {"suite": "s", "status": status, "metrics": list(rows), "artifacts": artifacts or {}}
        ],
    }


def test_M14_T06_B1_ci_fails_when_metric_drops_below_target_by_more_than_tolerance() -> None:
    within = gate_card(_card(_row("r", 0.94, "x.recall")), TARGETS)
    assert within.ok, within.failures  # 0.94 ≥ 0.95 − 0.02
    dropped = gate_card(_card(_row("r", 0.92, "x.recall")), TARGETS)
    assert not dropped.ok and "x.recall" in dropped.failures[0]
    # lower-is-better targets: tolerance 0 → the target itself
    assert gate_card(_card(_row("lat", 4.9, "x.latency")), TARGETS).ok
    assert not gate_card(_card(_row("lat", 5.1, "x.latency")), TARGETS).ok
    # report rows and untargeted rows are never gated
    assert gate_card(_card(_row("i", 0.0, "x.info"), _row("n", 0.0)), TARGETS).ok


def test_M14_T06_B1_extra_known_gap_floor_weakened_errors_and_model_rows() -> None:
    assert floor_for(TARGETS["x.gap"]) == 0.60
    assert gate_card(_card(_row("g", 0.62, "x.gap")), TARGETS).ok  # known gap, above floor
    assert not gate_card(_card(_row("g", 0.55, "x.gap")), TARGETS).ok  # regressed below floor
    weak = _row("broken", 0.9, weakened=True, passed=False)
    assert not gate_card(_card(weak), TARGETS).ok
    errored = _card(status="error")
    errored["suites"][0]["error"] = "RuntimeError: boom"
    assert not gate_card(errored, TARGETS).ok
    no_model = gate_card(
        _card(_row("m", 0.1, "x.model"), artifacts={"model_version": None}), TARGETS
    )
    assert no_model.ok and no_model.rows[0].status == "not_gated"
    with_model = gate_card(
        _card(_row("m", 0.1, "x.model"), artifacts={"model_version": "v"}), TARGETS
    )
    assert not with_model.ok


def test_M14_T06_B1_extra_gate_cli_exit_codes(tmp_path: Path) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_card(_row("d", 0.8, "dummy.score"))))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_card(_row("d", 0.1, "dummy.score"))))
    assert gate_main([str(good)]) == 0
    assert gate_main([str(bad)]) == 1
    assert gate_main([str(tmp_path / "missing.json")]) == 2


def test_M14_T06_B1_extra_run_gate_flag_uses_the_gate(tmp_path: Path) -> None:
    """``evals/run.py --gate`` exits by the gate: a fast suite within its targets passes."""
    code = run_main(["--suite", "perf.tokenizer", "--gate", "--out", str(tmp_path)])
    assert code == 0


def test_M14_T06_extra_every_gated_target_is_consistent() -> None:
    """Known gaps say why; a ci_floor never tightens the target ∓ tolerance bar."""
    for key, t in load_targets().items():
        if "ci_floor" in t:
            assert t.get("gap"), f"{key}: ci_floor needs a gap reason"
            want, tol = float(t["value"]), float(t.get("tolerance") or 0)
            bar = want - tol if t["op"] in (">=", ">") else want + tol
            loosens = t["ci_floor"] <= bar if t["op"] in (">=", ">") else t["ci_floor"] >= bar
            assert loosens, key


def _results(tmp_path: Path) -> Path:
    res = tmp_path / "results"
    base = _card(
        _row(
            "secret_leak recall",
            0.80,
            "sensor.secret_leak.recall",
            status="FAIL",
            target_text=">=0.95",
        )
    )
    final = _card(
        _row("secret_leak recall", 0.97, "sensor.secret_leak.recall", target_text=">=0.95"),
        _row("broken", 0.1, weakened=True, passed=True, note="0.97 → 0.10"),
    )
    for day, card in (("2026-12-06", base), ("2026-12-11", final)):
        (res / day).mkdir(parents=True)
        card["date"] = day
        (res / day / "scorecard.json").write_text(json.dumps(card))
    (res / "heldout_log.jsonl").write_text(
        json.dumps({"suite": "sensor.heldout", "at": "2026-12-06T13:14:38+00:00"}) + "\n"
    )
    return res


def test_M14_T06_G1_evals_md_regenerates_from_latest_scorecard(tmp_path: Path) -> None:
    res = _results(tmp_path)
    text = evalsdoc.render(res)
    assert (
        "newest 2026-12-11" in text
        and "Baseline = M14's first full dev run (**2026-12-06**" in (text)
    )
    assert re.search(r"\| s \| secret_leak recall \| 0\.800 \| 0\.970 \| >=0\.95 \| PASS \|", text)
    assert "| s | broken | 0.97 → 0.10 | yes |" in text
    assert "sensor.heldout" not in text.split("## Dev vs held-out")[0]
    assert "1 suite runs so far: 2026-12-06 ×1" in text
    assert "## Known gaps (honest)" in text and "## CI" in text
    out = tmp_path / "EVALS.md"
    assert evalsdoc.main(["--results", str(res), "--out", str(out)]) == 0
    assert out.read_text() == text
    assert evalsdoc.main(["--results", str(res), "--out", str(out), "--check"]) == 0
    # a newer scorecard makes the page stale until regenerated
    (res / "2026-12-12").mkdir()
    newer = _card(_row("secret_leak recall", 0.99, "sensor.secret_leak.recall"))
    (res / "2026-12-12" / "scorecard.json").write_text(json.dumps(newer))
    assert evalsdoc.main(["--results", str(res), "--out", str(out), "--check"]) == 1
    assert evalsdoc.main(["--results", str(res), "--out", str(out)]) == 0
    assert "0.990" in out.read_text()


def test_M14_T06_G1_extra_make_target_and_committed_page_current() -> None:
    mk = (REPO_ROOT / "Makefile").read_text()
    assert re.search(r"^evals-doc:.*\n\tuv run python -m telltale_evals\.evalsdoc$", mk, re.M)
    assert evalsdoc.main(["--check"]) == 0, "EVALS.md is stale: run `make evals-doc`"


def test_M14_T06_extra_ci_workflow_fast_on_pr_nightly_full_never_heldout() -> None:
    wf = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "evals.yml").read_text())
    on = wf[True] if True in wf else wf["on"]  # YAML 1.1 reads `on` as True
    assert "pull_request" in on and on["push"]["branches"] == ["main"]
    assert on["schedule"][0]["cron"]
    runs = {
        name: " ".join(step.get("run", "") for step in job["steps"])
        for name, job in wf["jobs"].items()
    }
    assert "evals/run.py --fast --gate" in runs["evals-fast"]
    assert "evals/run.py --gate" in runs["evals-nightly"]
    assert "schedule" in wf["jobs"]["evals-nightly"]["if"]
    assert "pull_request" in wf["jobs"]["evals-fast"]["if"]
    assert all("--heldout" not in r for r in runs.values())
