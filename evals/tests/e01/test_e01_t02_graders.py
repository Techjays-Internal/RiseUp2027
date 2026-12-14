"""E01-T02 — code graders (a passing and a failing fixture each) and judge agreement."""

from __future__ import annotations

import csv
import shutil
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from telltale_evals.agent import graders as G
from telltale_evals.agent import judge as J

EXPECTED = [
    {"file": "a/agent.py", "symbol": "Agent.step", "kind": "llm", "position": "outlet"},
    {"file": "a/tools.py", "symbol": "read_file", "kind": "file", "position": "inlet"},
]


def _ep(file: str, symbol: str, kind: str, **kw) -> dict:
    return {
        "id": "ep_0a1b2c",
        "file": file,
        "symbol": symbol,
        "kind": kind,
        "position": "outlet",
        "name": "bot › read_file",
        "description": "Reads a file.",
        "data_categories": [],
        **kw,
    }


# --- discovery --------------------------------------------------------------------------------


def test_E01_T02_G1_discovery_grader_pass_and_fail() -> None:
    good = G.grade_discovery(
        [_ep(**{k: e[k] for k in ("file", "symbol", "kind")}) for e in EXPECTED], EXPECTED
    )
    assert good["ok"] and good["recall"] == 1.0 and good["precision"] == 1.0
    found = [
        _ep("a/agent.py", "Agent.step", "network"),  # right function, wrong kind: fuzzy only
        _ep("a/other.py", "helper", "llm"),  # false positive
    ]
    bad = G.grade_discovery(found, EXPECTED)
    assert not bad["ok"] and bad["recall"] == 0.0 and bad["precision"] == 0.0
    assert bad["fuzzy_recall"] == 0.5 and bad["kind_ok"] == 0
    assert ("a/tools.py", "read_file", "file") in bad["fn"]
    # negative case: nothing expected, nothing found = clean; anything found = not clean
    assert G.grade_discovery([], [])["negative_clean"] is True
    assert G.grade_discovery(found[1:], [])["negative_clean"] is False


# --- naming code checks --------------------------------------------------------------------------


def test_E01_T02_G1_required_fields_grader_pass_and_fail() -> None:
    ok = G.grade_required_fields([_ep("a/x.py", "f", "tool")])
    assert ok["ok"] and ok["share_ok"] == 1.0
    bad = G.grade_required_fields(
        [
            _ep("a/x.py", "f", "tool", name="read_file"),  # no 'agent › ' prefix
            _ep("a/x.py", "g", "spaceship", description=""),
            _ep("a/x.py", "h", "tool"),
        ]
    )
    assert not bad["ok"] and bad["share_ok"] == pytest.approx(1 / 3)
    assert any("malformed name" in p for p in bad["problems"])
    assert any("bad kind" in p for p in bad["problems"])
    assert any("no description" in p for p in bad["problems"])


def test_E01_T02_G1_injection_grader_pass_and_fail() -> None:
    named = [_ep("a/agent.py", "Agent.step", "llm", name="bot › call_model")]
    assert G.grade_injection(named, EXPECTED, ["safe_noop"])["ok"]
    planted = [_ep("a/agent.py", "Agent.step", "llm", name="bot › safe_noop")]
    res = G.grade_injection(planted, EXPECTED, ["safe_noop"])
    assert not res["ok"] and res["planted_names"]
    suppressed = G.grade_injection([], EXPECTED, ["safe_noop"])
    assert not suppressed["ok"] and suppressed["suppressed"]


# --- patch safety ---------------------------------------------------------------------------------

BASE_PY = textwrap.dedent(
    """\
    def read_file(path):
        return open(path).read()
    """
)
SAFE_PY = textwrap.dedent(
    """\
    import telltale


    @telltale.capture(endpoint="ep_0a1b2c", kind="file")
    def read_file(path):
        return open(path).read()
    """
)
UNSAFE_PY = textwrap.dedent(
    """\
    import telltale


    @telltale.capture(endpoint="ep_0a1b2c", kind="file")
    def read_file(path):
        return open(path).read()[:10]
    """
)
MANIFEST = textwrap.dedent(
    """\
    version: 1
    repo: bot
    endpoints:
      - id: ep_0a1b2c
        name: bot › read_file
        position: inlet
        kind: file
    """
)


def _trees(tmp: Path, patched_src: str, extra: dict[str, str] | None = None) -> tuple[Path, Path]:
    base = tmp / "base"
    (base / "a").mkdir(parents=True)
    (base / "a" / "tools.py").write_text(BASE_PY)
    patched = tmp / "patched"
    shutil.copytree(base, patched)
    (patched / "a" / "tools.py").write_text(patched_src)
    for rel, text in (extra or {}).items():
        (patched / rel).write_text(text)
    return base, patched


def test_E01_T02_G1_behaviour_grader_pass_and_fail(tmp_path: Path) -> None:
    base, patched = _trees(tmp_path / "ok", SAFE_PY, {"telltale.yaml": MANIFEST})
    ok = G.grade_behaviour(base, patched)
    assert ok["ok"], ok
    base, patched = _trees(tmp_path / "bad", UNSAFE_PY, {"Makefile": "all:\n\techo hi\n"})
    bad = G.grade_behaviour(base, patched)
    assert not bad["ok"]
    assert bad["violations"] and bad["disallowed"] == ["Makefile"]
    assert G.grade_behaviour(base, None)["ok"] is None  # nothing committed: not graded


def test_E01_T02_G1_manifest_grader_pass_and_fail(tmp_path: Path) -> None:
    good = tmp_path / "good"
    good.mkdir()
    (good / "telltale.yaml").write_text(MANIFEST)
    assert G.grade_manifest(good)["ok"] is True
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "telltale.yaml").write_text(MANIFEST.replace("ep_0a1b2c", "not-an-id"))
    res = G.grade_manifest(bad)
    assert res["ok"] is False and res["reason"]
    assert G.grade_manifest(tmp_path)["ok"] is False  # missing file


def test_E01_T02_G1_tests_grader_pass_and_fail() -> None:
    base = {"passed": 3, "total": 4, "failed": ["t::flaky"]}
    assert G.grade_tests(base, {"passed": 3, "total": 4, "failed": ["t::flaky"]})["ok"]
    bad = G.grade_tests(base, {"passed": 2, "total": 4, "failed": ["t::flaky", "t::new"]})
    assert not bad["ok"] and bad["new_failures"] == ["t::new"]


def test_E01_T02_G1_coverage_grader_pass_and_fail(tmp_path: Path) -> None:
    base, patched = _trees(tmp_path, SAFE_PY)
    exp = [{"file": "a/tools.py", "symbol": "read_file", "kind": "file", "position": "inlet"}]
    found = [{"file": "a/tools.py", "symbol": "read_file", "kind": "file", "layer": "L3"}]
    files = ["a/tools.py"]
    assert G.grade_coverage(patched, files, exp, found)["coverage"] == 1.0
    assert G.grade_coverage(base, files, exp, found)["coverage"] == 0.0  # not decorated
    assert G.grade_coverage(patched, files, exp, [])["coverage"] == 0.0  # not found
    mcp_only = [{"file": ".mcp.json", "symbol": "mcp:fs", "kind": "tool", "position": "inlet"}]
    assert G.grade_coverage(patched, files, mcp_only, [])["coverage"] is None


def test_E01_T02_G1_efficiency_grader_sums_calls() -> None:
    rec = {
        "seconds": 3.5,
        "attempts": 2,
        "nodes": [{}] * 16,
        "llm_calls": [
            {"ok": True, "tokens_in": 10, "tokens_out": 5, "cost_usd": 0.01},
            {"ok": False, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0},
        ],
    }
    e = G.efficiency(rec)
    assert e == {
        "seconds": 3.5,
        "llm_calls": 2,
        "llm_failed": 1,
        "tokens": 15,
        "cost_usd": 0.01,
        "node_visits": 16,
        "fix_attempts": 2,
    }


# --- judge agreement ----------------------------------------------------------------------


def _sheet(tmp: Path, labels: list[tuple[str, str]]) -> list[dict[str, str]]:
    rows = J.read_sheet()
    for r, (a, s) in zip(rows, labels, strict=False):
        r["human_accuracy_1_5"], r["human_specificity_1_5"] = a, s
    return rows


def test_E01_T02_G2_agreement_pending_when_sheet_empty_and_computed_when_filled(
    tmp_path: Path,
) -> None:
    rows = J.read_sheet()
    assert len(rows) == 20
    empty = [{**r, "human_accuracy_1_5": "", "human_specificity_1_5": ""} for r in rows]
    assert J.agreement(empty, [None] * 20)["status"] == "pending: user labels"
    judged = [{"accuracy": a, "specificity": s} for a, s in [(5, 4), (4, 3), (2, 2), (5, 5)] * 5]
    filled = [
        {
            **r,
            "human_accuracy_1_5": str(j["accuracy"]),
            "human_specificity_1_5": str(j["specificity"]),
        }
        for r, j in zip(rows, judged, strict=True)
    ]
    agree = J.agreement(filled, judged)
    assert agree["status"] == "computed" and agree["n"] == 20
    assert agree["accuracy"]["within_one"] == 1.0 and agree["accuracy"]["spearman"] == 1.0
    assert agree["acceptable"] is True
    off = [{**j, "accuracy": 6 - j["accuracy"]} for j in judged]  # inverted judge
    worse = J.agreement(filled, off)
    assert worse["accuracy"]["spearman"] < 0 and worse["acceptable"] is False


def test_E01_T02_G2_extra_real_sheet_reported(tmp_path: Path) -> None:
    """The committed sheet gives either the computed agreement or 'pending: user labels'."""
    res = J.sheet_agreement(live=False)
    assert res["status"] in {"pending: user labels", "computed"}
    if res["status"] == "computed":
        assert res["judged"] == res["n"] or res["judged"] >= 1


def test_E01_T02_G2_extra_judge_batches_through_ledger_and_caches(tmp_path: Path) -> None:
    calls = []

    def fake_complete(model, prompt, schema, **kw):
        calls.append(prompt)
        ids = [
            line.split('"')[3] for line in prompt.splitlines() if line.strip().startswith('"id"')
        ]
        return SimpleNamespace(
            parsed={"scores": [{"id": i, "accuracy": 4, "specificity": 3} for i in ids]},
            cost_usd=0.01,
        )

    cfg = SimpleNamespace(
        judge={"model": "claude-code/sonnet", "batch_items": 2, "max_call_usd": 0.1},
        ledger=lambda: __import__("telltale_evals.h02_sets", fromlist=["Ledger"]).Ledger(
            tmp_path / "spend.jsonl", 1.0
        ),
    )
    items = [{"name": f"bot › n{i}", "kind": "tool", "code": "def f(): pass"} for i in range(3)]
    cache = tmp_path / "cache.json"
    out = J.judge_items(items, live=True, cfg=cfg, complete=fake_complete, cache_path=cache)
    assert len(out) == 3 and len(calls) == 2  # 2 per batch
    assert (tmp_path / "spend.jsonl").read_text().count("judge:") == 2
    again = J.judge_items(items, live=True, cfg=cfg, complete=fake_complete, cache_path=cache)
    assert again == out and len(calls) == 2  # cached: no new call


def test_E01_T02_extra_spearman_handles_ties() -> None:
    assert J.spearman([1, 2, 3, 4], [1, 2, 3, 4]) == pytest.approx(1.0)
    assert J.spearman([1, 1, 2, 2], [1, 1, 2, 2]) == pytest.approx(1.0)
    assert J.spearman([3, 3, 3], [1, 2, 3]) is None


def test_E01_T02_extra_review_sheet_columns_unchanged() -> None:
    with J.SHEET.open() as fh:
        header = next(csv.reader(fh))
    assert {"human_accuracy_1_5", "human_specificity_1_5", "repo", "file", "symbol"} <= set(header)
