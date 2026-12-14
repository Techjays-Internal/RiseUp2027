"""Weakened-agent modes (eval-only): each must make the agent measurably worse, be traced, and stay opt-in."""
from __future__ import annotations

import pytest
from typer.testing import CliRunner

from verdictiq.adapters.facts_json import list_cases
from verdictiq.cli import app
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.harness.faults import parse_faults
from verdictiq.harness.weaken import WEAKEN_MODES, check_weaken, weak_model
from verdictiq.llm import MockLLM
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer, node_costs, sum_node_costs

PACK = load_pack_by_id("freight_ratecard")
CASES = {c.name: c for c in list_cases("freight_ratecard")}


def _run(case: str, weaken=None, llm=None, **kw):
    tracer = Tracer(write=False)
    llm = llm or MockLLM(get_settings("mock"))
    return run_case(CASES[case], PACK, llm, tracer, weaken=weaken, **kw), tracer


def test_default_run_is_not_weakened():
    state, tracer = _run("case_12")
    assert "weaken" not in state
    assert not any(e.kind == "weaken" for e in tracer.events)
    assert "weaken" not in tracer.events[0].meta


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        check_weaken("no_rules")
    with pytest.raises(ValueError):
        _run("case_12", weaken="typo")


@pytest.mark.parametrize("mode", WEAKEN_MODES)
def test_weaken_is_traced_at_run_start(mode):
    state, tracer = _run("case_12", weaken=mode)
    assert tracer.events[0].kind == "run_start" and tracer.events[0].meta["weaken"] == mode
    assert tracer.events[1].kind == "weaken" and tracer.events[1].name == mode
    assert state["weaken"] == mode


@pytest.mark.parametrize("case", ["case_12", "case_13", "case_14"])
def test_no_investigate_turns_explained_into_mismatch(case):
    normal, _ = _run(case)
    assert normal["verdict"] == Verdict.PASS_EXPLAINED
    weak, tracer = _run(case, weaken="no_investigate")
    assert weak["verdict"] == Verdict.MISMATCH  # the false alarm the weakening is meant to cause
    # The fallback must not quietly re-run the tools: no tool call at all.
    assert not any(e.kind in ("tool_call", "tool_error") for e in tracer.events)
    assert not any(e.kind == "llm_call" and e.node == "investigate" for e in tracer.events)


def test_no_amendment_tool_breaks_amendment_case_only():
    weak, tracer = _run("case_12", weaken="no_amendment_tool")  # explained by an amendment
    assert weak["verdict"] == Verdict.MISMATCH
    assert not any(e.kind == "tool_call" and e.name == "find_amendment" for e in tracer.events)
    # The mock still asks for it: it is refused as an unknown tool, and the fallback does not run it either.
    assert any(e.kind == "tool_error" and e.name == "find_amendment" and e.meta["error_type"] == "unknown_tool"
               for e in tracer.events)
    credit, _ = _run("case_14", weaken="no_amendment_tool")  # explained by a credit note: unaffected
    assert credit["verdict"] == Verdict.PASS_EXPLAINED


def test_small_model_uses_weak_model_id_and_is_reset(monkeypatch):
    monkeypatch.setenv("VERDICTIQ_WEAK_MODEL", "claude/tiny")
    llm = MockLLM(get_settings("mock"))
    _, tracer = _run("case_12", weaken="small_model", llm=llm)
    models = {e.meta.get("model") for e in tracer.events if e.kind == "llm_call"}
    assert models == {"mock(claude/tiny)"}
    assert llm.model_override is None  # a reused client is not left weakened
    _, tracer2 = _run("case_12", llm=llm)
    assert {e.meta.get("model") for e in tracer2.events if e.kind == "llm_call"} == {"mock"}
    assert weak_model() == "claude/tiny"


def test_run_command_has_no_weaken_option():
    res = CliRunner().invoke(app, ["run", "--case", "case_12", "--llm", "mock", "--weaken", "no_investigate"])
    assert res.exit_code != 0


def test_eval_cli_rejects_unknown_weaken():
    res = CliRunner().invoke(app, ["eval", "--llm", "mock", "--weaken", "nope"])
    assert res.exit_code == 2 and "nope" in res.output


def test_run_evals_weaken_scores_drop_and_is_labelled(monkeypatch, tmp_path):
    import evals.run_evals as rev
    from rich.console import Console
    monkeypatch.setattr(rev, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(rev, "REPO_ROOT", tmp_path.parent)
    cases = ["case_04", "case_12", "case_13", "case_14"]
    quiet = Console(file=open(tmp_path / "out.txt", "w", encoding="utf-8"))
    base = rev.run_evals(llm_mode="mock", cases=cases, console=quiet, write_report=True)
    weak = rev.run_evals(llm_mode="mock", cases=cases, console=quiet, write_report=True, weaken="no_investigate")
    assert base["weaken"] is None and weak["weaken"] == "no_investigate"
    assert weak["summary"]["verdict_accuracy"] < base["summary"]["verdict_accuracy"]
    assert weak["summary"]["false_alarm_rate"] > base["summary"]["false_alarm_rate"]
    assert "weaken-no_investigate" in weak["paths"]["md"]
    md = (tmp_path.parent / weak["paths"]["md"]).read_text(encoding="utf-8")
    assert "WEAKENED AGENT: `no_investigate`" in md
    assert "## Per node (summed across cases)" in md
    quiet.file.close()


# --- per-node cost table --------------------------------------------------------------
def test_node_costs_rows_and_sum():
    llm = MockLLM(get_settings("mock"), tokens=(100, 20))
    _, tracer = _run("case_12", llm=llm)
    rows = {r["node"]: r for r in node_costs(tracer.events)}
    assert list(rows)[:3] == ["load_facts", "connect", "check_rules"]
    assert rows["investigate"]["calls"] == 1 and rows["investigate"]["tool_calls"] >= 1
    assert rows["investigate"]["llm_calls"] >= 1 and rows["report"]["llm_calls"] == 1
    assert sum(r["tokens"] for r in rows.values()) == tracer.tokens
    assert round(sum(r["cost_usd"] for r in rows.values()), 6) == pytest.approx(tracer.cost_usd)
    assert "graph" not in rows
    total = {r["node"]: r for r in sum_node_costs([node_costs(tracer.events)] * 2)}
    assert total["report"]["llm_calls"] == 2 and total["investigate"]["tokens"] == 2 * rows["investigate"]["tokens"]


# --- unexpected-type tool payload (fault probe) ----------------------------------------
@pytest.mark.parametrize("case,tool", [("case_12", "find_amendment"), ("case_14", "find_credit_note"),
                                       ("case_04", "find_amendment")])
def test_badtype_payload_never_passes(case, tool):
    state, tracer = _run(case, faults=parse_faults(f"{tool}=badtype"))
    assert state["verdict"] not in (Verdict.PASS, Verdict.PASS_EXPLAINED)
    assert state["verdict"] in (Verdict.NEEDS_REVIEW, Verdict.MISMATCH)
    errs = [e for e in tracer.events if e.kind == "tool_error" and e.name == tool]
    assert errs and "wrong-typed payload" in errs[0].error


def test_badtype_parses():
    assert parse_faults("apply_tolerance=badtype").tool_fault("apply_tolerance") == "badtype"
