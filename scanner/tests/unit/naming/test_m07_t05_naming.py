"""M07-T05: endpoint naming (LLM through the D-07 adapter, rule fallback, cache, locks)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from telltale_core.canary import load_canaries
from telltale_core.manifest import load_manifest, save_manifest
from telltale_core.patterns import hash8
from telltale_scanner.discovery.groundtruth import golden_repos
from telltale_scanner.graph import run_scan
from telltale_scanner.naming import rules
from telltale_scanner.naming.namer import PROMPT_VERSION, batches
from telltale_scanner.testing import commit_all, settings_for

MODEL = "claude-code/fake-sonnet"


def _scan(repo: Path, work_dir: Path, model: str | None = MODEL, **kw):
    return run_scan(repo, settings=settings_for(work_dir, model=model, **kw))


def _name_report(result):
    return next(r for r in result.report.agent_reports if r.agent == "name")


def test_M07_T05_G1_names_validate_and_are_unique(golden_git, work_dir: Path, fake_claude) -> None:
    total = 0
    for root in golden_repos():
        result = _scan(golden_git(root.name), work_dir / root.name)
        names = [e["name"] for e in result.endpoints]
        assert len(names) == len(set(names)), root.name
        for e in result.endpoints:
            assert rules.valid_name(e["name"]) and len(e["name"]) <= 40, e["name"]
            assert e["name_source"] == "llm" and not e["needs_review"]
            assert e["description"] and 0 <= e["name_confidence"] <= 1
            assert e["name_model"] == MODEL and e["name_prompt_version"] == PROMPT_VERSION
        total += len(names)
    assert total == 31


def test_M07_T05_G2_second_scan_zero_naming_calls(golden_git, work_dir: Path, fake_claude) -> None:
    repo = golden_git("langgraph_support")
    first = _scan(repo, work_dir)
    calls_after_first = len(fake_claude.naming_requests())
    assert calls_after_first == 1 and _name_report(first).inputs["calls"] == 1
    total_after_first = len(fake_claude.requests)
    second = _scan(repo, work_dir)
    assert len(fake_claude.requests) == total_after_first  # no naming, no fallback calls
    assert _name_report(second).inputs["calls"] == 0
    assert [e["name"] for e in first.endpoints] == [e["name"] for e in second.endpoints]


def test_M07_T05_G3_orders_tool_data_categories(golden_git, work_dir: Path, fake_claude) -> None:
    for model in (MODEL, None):  # LLM categories ∪ rule categories; rules alone suffice
        result = _scan(golden_git("langgraph_support"), work_dir, model=model)
        orders = next(e for e in result.endpoints if e["symbol"] == "search_orders")
        assert "customer_id" in orders["data_categories"]
        assert "order_history" in orders["data_categories"]


def test_M07_T05_B1_invalid_json_falls_back(golden_git, work_dir: Path, fake_claude) -> None:
    fake_claude.mode("invalid")
    result = _scan(golden_git("raw_openai"), work_dir)
    for e in result.endpoints:
        assert e["name_source"] == "rule" and e["needs_review"] is True
        assert e["name"] == rules.rule_name("weather-agent", e)
    assert {e["name"] for e in result.endpoints} == {
        "weather-agent › weather_agent.step",
        "weather-agent › get_weather",
    }


def test_low_confidence_falls_back(golden_git, work_dir: Path, fake_claude) -> None:
    fake_claude.mode("lowconf")
    result = _scan(golden_git("raw_openai"), work_dir)
    assert all(e["name_source"] == "rule" and e["needs_review"] for e in result.endpoints)


def test_M07_T05_B2_locked_name_kept_after_code_change(
    golden_git, work_dir: Path, fake_claude
) -> None:
    repo = golden_git("langgraph_support")
    run_scan(
        repo, settings=settings_for(work_dir, model=MODEL), dry_run=False, write_manifest_file=True
    )
    manifest = load_manifest(repo / "telltale.yaml")
    ep = next(e for e in manifest.endpoints if e.location.symbol == "search_orders")
    ep.name, ep.name_locked, ep.name_source = "support › order lookup", True, "human"
    save_manifest(repo / "telltale.yaml", manifest)
    tools = repo / "support" / "tools.py"
    tools.write_text(
        tools.read_text().replace(
            'return [o for o in ORDERS if o["customer_id"] == customer_id]',
            'return sorted((o for o in ORDERS if o["customer_id"] == customer_id), key=str)',
        )
    )
    commit_all(repo, "change code, lock name")
    result = run_scan(
        repo, settings=settings_for(work_dir, model=MODEL), dry_run=False, write_manifest_file=True
    )
    named = next(e for e in result.endpoints if e["symbol"] == "search_orders")
    assert named["status"] == "changed"
    assert named["name"] == "support › order lookup" and named["name_locked"]
    reread = next(e for e in load_manifest(repo / "telltale.yaml").endpoints if e.id == ep.id)
    assert reread.name == "support › order lookup" and reread.name_locked
    assert all(ep.id not in r["stdin"] for r in fake_claude.naming_requests()[1:])


def test_M07_T05_B3_duplicate_names_get_suffix(golden_git, work_dir: Path, fake_claude) -> None:
    fake_claude.mode("dup")
    result = _scan(golden_git("shell_agent"), work_dir)
    names = [e["name"] for e in result.endpoints]
    assert names[0] == "same-agent › same"
    assert sorted(names[1:]) == [
        "same-agent › same 2",
        "same-agent › same 3",
        "same-agent › same 4",
    ]
    assert rules.make_unique(["a › b", "a › b"]) == ["a › b", "a › b 2"]
    long = "x" * 20 + " › " + "y" * 17
    assert all(len(n) <= 40 for n in rules.make_unique([long, long, long]))


def test_M07_T05_B4_canary_redacted_before_sending(golden_git, work_dir: Path, fake_claude) -> None:
    canary = load_canaries()["anthropic_key"]
    repo = golden_git("raw_openai")
    tools = repo / "weather" / "tools.py"
    tools.write_text(
        tools.read_text().replace(
            "    resp = requests.get(", f'    token = "{canary}"\n    resp = requests.get('
        )
    )
    commit_all(repo, "hardcode a canary in a tool")
    _scan(repo, work_dir)
    reqs = fake_claude.naming_requests()
    assert reqs
    body = "\n".join(r["stdin"] + " ".join(r["argv"]) for r in fake_claude.requests)
    assert canary not in body
    assert f"[SECRET:anthropic_key:{hash8(canary)}]" in reqs[0]["stdin"]


def test_M07_T05_G4_fake_claude_structured_output(golden_git, work_dir: Path, fake_claude) -> None:
    result = _scan(golden_git("raw_anthropic"), work_dir)
    assert {e["name"] for e in result.endpoints} == {
        "faq-bot › ask",
        "faq-bot › stream_answer",
        "faq-bot › lookup_faq",
    }
    req = fake_claude.naming_requests()[0]
    argv = req["argv"]
    assert argv[:5] == ["-p", "--output-format", "json", "--model", "fake-sonnet"]
    assert "--json-schema" in argv and "--no-session-persistence" in argv
    assert argv[argv.index("--tools") + 1] == ""
    report = _name_report(result)
    assert report.tokens_in == 150 and report.tokens_out == 40  # input + cache tokens
    assert report.cost_usd == 0.0012
    assert result.report.cost_usd == 0.0012 and result.report.tokens_in == 150


def test_M07_T05_B5_claude_exits_nonzero(golden_git, work_dir: Path, fake_claude) -> None:
    repo = golden_git("custom_loop")
    # 1. CLI exits non-zero
    fake_claude.mode("fail")
    failing = _scan(repo, work_dir / "a")
    assert all(e["name_source"] == "rule" and e["needs_review"] for e in failing.endpoints)
    fails = [w for w in failing.state["warnings"] if "exited with code 1" in w]
    assert fails and all("hint" in w for w in fails)


def test_M07_T05_B5_claude_not_installed(golden_git, work_dir: Path, no_claude) -> None:
    result = _scan(golden_git("raw_openai"), work_dir)
    assert all(e["name_source"] == "rule" and e["needs_review"] for e in result.endpoints)
    warnings = [w for w in dict.fromkeys(result.state["warnings"]) if "not found on PATH" in w]
    assert len(warnings) == 1
    assert "npm install -g @anthropic-ai/claude-code" in warnings[0]


def test_no_model_configured_uses_rule_names(golden_git, work_dir: Path) -> None:
    result = _scan(golden_git("raw_openai"), work_dir, model=None)
    assert all(e["name_source"] == "rule" and not e["needs_review"] for e in result.endpoints)


def test_budget_cap_falls_back(golden_git, work_dir: Path, fake_claude) -> None:
    result = _scan(
        golden_git("shell_agent"),
        work_dir,
        budget_full_usd=0.001,
        naming_batch_size=1,
        naming_parallel=1,
    )
    sources = sorted(e["name_source"] for e in result.endpoints)
    assert sources == ["llm", "rule", "rule", "rule"]  # first call spends past the cap
    assert all(e["needs_review"] for e in result.endpoints if e["name_source"] == "rule")
    assert any("budget" in w for w in result.state["warnings"])
    assert len(fake_claude.naming_requests()) == 1


def test_timeout_never_hangs(golden_git, work_dir: Path, fake_claude) -> None:
    fake_claude.mode("sleep")
    result = _scan(golden_git("raw_openai"), work_dir, llm_timeout_s=1)
    assert all(e["needs_review"] for e in result.endpoints)
    assert any("timed out" in w for w in result.state["warnings"])


def test_batches_group_by_file() -> None:
    eps = [{"file": f, "id": str(i)} for i, f in enumerate(["b", "a", "a", "c", "a"])]
    out = batches(eps, 2)
    assert [[e["file"] for e in b] for b in out] == [["a", "a"], ["a", "b"], ["c"]]
    assert batches([], 25) == []


def test_rule_names_fit_40_chars() -> None:
    ep = {
        "symbol": "Some.VeryLongClassName.with_a_really_long_method_name_here",
        "file": "x.py",
        "kind": "llm",
    }
    name = rules.rule_name("an-extremely-long-agent-name-for-testing", ep)
    assert rules.valid_name(name) and len(name) <= 40
    assert rules.rule_name("a", {"symbol": "mcp:github", "file": ".mcp.json"}) == "a › github mcp"


@pytest.mark.sandbox
@pytest.mark.skipif(shutil.which("claude") is None, reason="Claude Code CLI not installed")
def test_real_claude_code_naming(golden_git, work_dir: Path) -> None:
    """Opt-in (`make test M=M07 MARKS=sandbox`): real `claude -p` names the demo repo."""
    result = _scan(golden_git("langgraph_support"), work_dir, model="claude-code/sonnet")
    assert all(rules.valid_name(e["name"]) for e in result.endpoints)
    assert any(e["name_source"] == "llm" for e in result.endpoints)
    assert result.report.cost_usd > 0
