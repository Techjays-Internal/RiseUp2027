"""H03-T05: cost and latency per run of Telltale's own agent, by node and by model, from its
self-trace."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_scanner.graph import run_scan
from telltale_scanner.testing import instrument, instrument_settings, settings_for

pytestmark = pytest.mark.usefixtures("quiet_sdk")
MODEL = "claude-code/sonnet"


def test_H03_T05_G1_per_run_report_sums_match_trace_totals(
    golden_git, work_dir: Path, fake_claude
) -> None:
    settings = instrument_settings(work_dir, models={"scanner": MODEL})
    res = instrument(golden_git("custom_loop"), work_dir, settings=settings)
    costs = res.harness["costs"]
    trace = res.harness["self_watch"]["trace"]
    assert costs["llm_calls"] >= 3  # naming + plan/parse mapping
    # report totals == self-trace totals (llm_call spans)
    assert costs["llm_calls"] == trace["llm_calls"]
    assert costs["tokens_in"] == trace["tokens_in"]
    assert costs["tokens_out"] == trace["tokens_out"]
    assert costs["cost_usd"] == pytest.approx(trace["cost_usd"])
    # by node and by model add up to the totals
    for table in ("by_node", "by_model"):
        rows = costs[table].values()
        assert sum(b["calls"] for b in rows) == costs["llm_calls"]
        assert sum(b["cost_usd"] for b in rows) == pytest.approx(costs["cost_usd"])
        assert sum(b["tokens_in"] for b in rows) == costs["tokens_in"]
    assert set(costs["by_model"]) == {MODEL}
    assert {"discover", "name", "plan", "patch", "verify", "write"} <= set(costs["by_node"])
    assert costs["by_node"]["name"]["calls"] >= 1
    assert all(b.get("wall_ms", 0) >= 0 for b in costs["by_node"].values())
    assert costs["wall_s"] > 0
    # the same numbers are in the harness file beside the scan report and in the self-trace
    saved = json.loads(res.report_path.with_suffix(".harness.json").read_text())
    assert saved["costs"]["cost_usd"] == costs["cost_usd"]
    spans = [json.loads(x) for x in res.selftrace_path.read_text().splitlines()]
    llm = [d["span"] for d in spans if "span" in d and d["span"]["event_type"] == "llm_call"]
    assert len(llm) == costs["llm_calls"]
    assert sum(s["attributes"]["telltale.cost_usd"] for s in llm) == pytest.approx(
        costs["cost_usd"]
    )
    # the token_counter sensor counted the same tokens on the self-trace
    assert res.harness["self_watch"]["token_counter_tokens"] >= costs["tokens_out"]


def test_H03_T05_B1_rules_only_run_reports_zero_cost_not_missing(
    golden_git, work_dir: Path, no_claude
) -> None:
    res = run_scan(golden_git("raw_openai"), settings=settings_for(work_dir))  # no model
    costs = res.harness["costs"]
    assert costs["cost_usd"] == 0.0 and costs["llm_calls"] == 0
    assert costs["tokens_in"] == 0 and costs["tokens_out"] == 0
    assert costs["by_model"] == {}
    assert "name" in costs["by_node"] and costs["by_node"]["name"]["cost_usd"] == 0.0
    assert costs["wall_s"] is not None and costs["wall_s"] > 0
    assert res.report.cost_usd == 0.0
