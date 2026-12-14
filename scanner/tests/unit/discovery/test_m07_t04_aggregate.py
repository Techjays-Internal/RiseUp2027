"""M07-T04: aggregate findings into the repo model."""

from __future__ import annotations

from pathlib import Path

from telltale_core.ids import endpoint_id
from telltale_core.manifest import load_manifest
from telltale_scanner.discovery.aggregate import aggregate
from telltale_scanner.discovery.groundtruth import golden_repos
from telltale_scanner.discovery.source import SourceIndex, list_python_files
from telltale_scanner.graph import run_scan
from telltale_scanner.testing import commit_all, settings_for


def _index(name: str = "raw_openai") -> SourceIndex:
    root = next(p for p in golden_repos() if p.name == name)
    return SourceIndex.build(root, list_python_files(root))


def _f(kind: str, line: int, confidence: float = 0.9, source: str = "rule", **detail) -> dict:
    return {
        "kind": kind,
        "file": "weather/agent.py",
        "line": line,
        "symbol": "WeatherAgent.step",
        "source": source,
        "confidence": confidence,
        "detail": detail,
    }


def test_M07_T04_G1_two_agents_same_call_site_one_endpoint() -> None:
    findings = {
        "call_sites": [_f("llm", 19, 0.97, sdk="openai", layer="L1")],
        "llm_endpoints": [_f("llm", 19, 0.9, sdk="raw-http", layer="L3")],
    }
    model, report = aggregate(_index(), findings, "weather-agent")
    assert len(model["endpoints"]) == 1
    ep = model["endpoints"][0]
    assert ep["id"] == endpoint_id("weather-agent", "weather/agent.py", "WeatherAgent.step", "llm")
    assert ep["agents"] == ["call_sites", "llm_endpoints"] and ep["confidence"] == 0.97
    assert ep["layer"] == "L1"  # detail from the higher-confidence agent kept first
    assert len(report.findings) == 1


def test_M07_T04_G2_existing_manifest_unchanged_repo(golden_git, work_dir: Path) -> None:
    repo = golden_git("langgraph_support")
    first = run_scan(repo, settings=settings_for(work_dir), dry_run=False, write_manifest_file=True)
    assert all(e["status"] == "new" for e in first.endpoints)
    assert (repo / "telltale.yaml").is_file()
    commit_all(repo, "add manifest")
    second = run_scan(repo, settings=settings_for(work_dir))
    assert [e["status"] for e in second.endpoints] == ["unchanged"] * len(second.endpoints)
    comp = second.repo_model["comparison"]
    assert comp["new"] == comp["changed"] == comp["missing"] == []
    assert len(comp["unchanged"]) == 6


def test_changed_and_missing_against_manifest(golden_git, work_dir: Path) -> None:
    repo = golden_git("shell_agent")
    s = settings_for(work_dir)
    run_scan(repo, settings=s, dry_run=False, write_manifest_file=True)
    tools = repo / "devbot" / "tools.py"
    text = tools.read_text().replace(
        'return f"wrote {len(content)} bytes"', 'return f"wrote {len(content)} chars"'
    )
    text = text.replace('"read_file": read_file, ', "")
    text = text.replace(
        '    {"name": "read_file", "description": "Read a file", '
        '"input_schema": {"type": "object", "properties": {"path": {"type": "string"}}}},\n',
        "",
    )
    tools.write_text(text)
    commit_all(repo, "change write_file, drop read_file tool")
    result = run_scan(repo, settings=settings_for(work_dir))
    status = {e["symbol"]: e["status"] for e in result.endpoints}
    assert status["write_file"] == "changed" and status["run_command"] == "unchanged"
    old = load_manifest(repo / "telltale.yaml")
    read_id = next(e.id for e in old.endpoints if e.location and e.location.symbol == "read_file")
    assert result.repo_model["comparison"]["missing"] == [read_id]
    removed = next(e for e in result.manifest.endpoints if e.id == read_id)
    assert removed.status == "removed"


def test_M07_T04_B1_conflicting_kinds_higher_confidence_wins() -> None:
    findings = {
        "call_sites": [_f("llm", 19, 0.95, layer="L1")],
        "sinks_as_endpoint": [_f("network", 19, 0.6, layer="L1")],
    }
    model, report = aggregate(_index(), findings, "weather-agent")
    assert [e["kind"] for e in model["endpoints"]] == ["llm"]
    conflict = model["conflicts"][0]
    assert conflict["winner"] == "llm" and set(conflict["kinds"]) == {"llm", "network"}
    assert conflict["kinds"]["network"]["agent"] == "sinks_as_endpoint"
    assert any(a.action == "resolve_conflict" for a in report.actions)
    # reversed confidences → the other kind wins
    findings = {"a": [_f("llm", 19, 0.5)], "b": [_f("network", 19, 0.8)]}
    model, _ = aggregate(_index(), findings, "weather-agent")
    assert [e["kind"] for e in model["endpoints"]] == ["network"]
    # tie → rule beats llm
    findings = {"a": [_f("llm", 19, 0.8, source="llm")], "b": [_f("network", 19, 0.8)]}
    model, _ = aggregate(_index(), findings, "weather-agent")
    assert [e["kind"] for e in model["endpoints"]] == ["network"]


def test_positions_kinds_and_gaps_classified(golden_git, work_dir: Path) -> None:
    result = run_scan(golden_git("multi_agent_handoff"), settings=settings_for(work_dir))
    by = {e["symbol"]: e for e in result.endpoints}
    assert (by["triage_agent"]["kind"], by["triage_agent"]["position"]) == ("handoff", "junction")
    assert by["lookup_invoice"]["position"] == "inlet"
    assert by["issue_credit"]["position"] == "outlet"
    assert result.repo_model["gaps"] == []  # SDK/framework layers capture all of it
    shell = run_scan(golden_git("shell_agent"), settings=settings_for(work_dir))
    assert len(shell.repo_model["gaps"]) == 3
    assert all("needs decorator" in g for g in shell.repo_model["gaps"])


def test_decorated_endpoint_is_not_a_gap(golden_git, work_dir: Path) -> None:
    repo = golden_git("litellm_agent")
    calc = repo / "mathbot" / "calculator.py"
    calc.write_text(
        calc.read_text().replace(
            "def calculator(",
            'import telltale\n\n\n@telltale.capture(kind="tool")\ndef calculator(',
        )
    )
    commit_all(repo, "decorate")
    result = run_scan(repo, settings=settings_for(work_dir))
    assert result.repo_model["gaps"] == []


def test_id_collision_extends_to_8_chars(monkeypatch) -> None:
    from telltale_scanner.discovery import aggregate as agg

    def colliding(repo, file, symbol, kind, *, extend=False):
        import hashlib

        digest = hashlib.sha256(f"{symbol}|{kind}".encode()).hexdigest()
        return f"ep_{digest[:8]}" if extend else "ep_aaaaaa"

    monkeypatch.setattr(agg, "endpoint_id", colliding)
    findings = {"x": [_f("llm", 19), {**_f("tool", 8), "symbol": "WeatherAgent.run"}]}
    model, _ = aggregate(_index(), findings, "r")
    ids = [e["id"] for e in model["endpoints"]]
    assert len(set(ids)) == 2 and all(len(i) == 11 for i in ids)
