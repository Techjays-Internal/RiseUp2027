"""M07-T02: graph skeleton, state, snapshot."""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_core.models import AgentReport
from telltale_scanner import graph as graph_mod
from telltale_scanner.discovery import aggregate as aggregate_mod
from telltale_scanner.discovery import snapshot
from telltale_scanner.discovery.groundtruth import golden_dir
from telltale_scanner.discovery.registry import AGENTS
from telltale_scanner.discovery.source import list_python_files
from telltale_scanner.graph import ScanError, ScanState, resume_scan, run_scan
from telltale_scanner.testing import commit_all, settings_for


def test_scan_state_has_lld_fields() -> None:
    keys = set(ScanState.__annotations__)
    assert {
        "scan_id",
        "repo_path",
        "commit_sha",
        "mode",
        "files",
        "findings",
        "repo_model",
        "plan",
        "patches",
        "verify",
        "attempts",
        "agent_reports",
    } <= keys


def test_M07_T02_G1_full_snapshot_lists_all_python_files(golden_git, work_dir: Path) -> None:
    repo = golden_git("langgraph_support")
    expected = list_python_files(golden_dir() / "langgraph_support")
    result = run_scan(repo, settings=settings_for(work_dir))
    assert sorted(result.state["files"]) == sorted(expected)
    assert "tests/test_support.py" in result.state["files"]  # listed, even if not discovered
    snap = Path(result.state["snapshot_dir"])
    assert snap.is_dir() and work_dir in snap.parents
    assert result.state["commit_sha"] == snapshot.resolve(repo).commit_sha


def test_M07_T02_G2_resume_after_crash_in_aggregate(
    golden_git, work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = golden_git("raw_openai")
    settings = settings_for(work_dir)
    calls = {"discover": 0}
    real_agents = dict(AGENTS)

    def counting(fn):
        def wrapped(ctx):
            calls["discover"] += 1
            return fn(ctx)

        return wrapped

    for name, fn in real_agents.items():
        monkeypatch.setitem(AGENTS, name, counting(fn))
    real_aggregate = aggregate_mod.aggregate

    def crash(*args, **kwargs):
        raise RuntimeError("simulated crash in aggregate")

    monkeypatch.setattr(aggregate_mod, "aggregate", crash)
    with pytest.raises(RuntimeError, match="simulated crash"):
        run_scan(repo, settings=settings, scan_id="sc_resume1")
    assert calls["discover"] == len(AGENTS)

    monkeypatch.setattr(aggregate_mod, "aggregate", real_aggregate)
    result = resume_scan("sc_resume1", settings=settings, work_dir=work_dir.resolve())
    assert calls["discover"] == len(AGENTS)  # discovery not re-run: resumed from checkpoint
    assert {e["symbol"] for e in result.endpoints} == {"WeatherAgent.step", "get_weather"}
    assert result.report.scan_id == "sc_resume1"


def test_resume_unknown_scan_is_clear_error(work_dir: Path) -> None:
    work_dir.mkdir(parents=True)
    with pytest.raises(ScanError, match="no checkpoint"):
        resume_scan("sc_nothing", settings=settings_for(work_dir), work_dir=work_dir)


def test_M07_T02_B1_not_a_git_repo(tmp_path: Path, work_dir: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "agent.py").write_text("print('hi')\n")
    with pytest.raises(ScanError, match="not a git repository"):
        run_scan(plain, settings=settings_for(work_dir))
    with pytest.raises(ScanError, match="does not exist"):
        run_scan(tmp_path / "missing", settings=settings_for(work_dir))


def test_M07_T02_B2_unknown_commit_no_partial_state(golden_git, work_dir: Path) -> None:
    repo = golden_git("raw_openai")
    with pytest.raises(ScanError, match="commit not found"):
        run_scan(
            repo, commit="0123456789abcdef0123456789abcdef01234567", settings=settings_for(work_dir)
        )
    # nothing written: no snapshot, no checkpoint DB, no report
    assert not work_dir.exists() or not any(work_dir.iterdir())


def test_every_node_writes_an_agent_report(golden_git, work_dir: Path) -> None:
    result = run_scan(golden_git("raw_anthropic"), settings=settings_for(work_dir))
    agents = [r.agent for r in result.report.agent_reports]
    expected = {"snapshot", "discover.llm_fallback", "aggregate", "name"} | {
        f"discover.{n}" for n in AGENTS
    }
    assert expected == set(agents)
    for r in result.report.agent_reports:
        assert isinstance(r, AgentReport) and r.started_at and r.finished_at
    call_sites = next(r for r in result.report.agent_reports if r.agent == "discover.call_sites")
    assert call_sites.findings and all(f.file and f.line for f in call_sites.findings)
    assert call_sites.actions and call_sites.actions[0].reason


def test_targeted_and_diff_modes_limit_files(golden_git, work_dir: Path) -> None:
    repo = golden_git("shell_agent")
    result = run_scan(
        repo, mode="targeted", files=["devbot/tools.py"], settings=settings_for(work_dir)
    )
    assert result.state["files"] == ["devbot/tools.py"]
    assert {e["file"] for e in result.endpoints} == {"devbot/tools.py"}
    with pytest.raises(ScanError, match="needs a file list"):
        run_scan(repo, mode="diff", settings=settings_for(work_dir))
    with pytest.raises(ScanError, match="unknown scan mode"):
        run_scan(repo, mode="sideways", settings=settings_for(work_dir))


def test_snapshot_of_older_commit_and_subfolder(golden_git, tmp_path: Path, work_dir: Path) -> None:
    repo = golden_git("litellm_agent")
    first = snapshot.resolve(repo).commit_sha
    (repo / "mathbot" / "extra.py").write_text("X = 1\n")
    commit_all(repo, "add extra")
    old = run_scan(repo, commit=first, settings=settings_for(work_dir))
    assert "mathbot/extra.py" not in old.state["files"]
    sub = run_scan(repo / "mathbot", settings=settings_for(work_dir))
    assert "extra.py" in sub.state["files"]
    assert (repo / "mathbot" / "extra.py").read_text() == "X = 1\n"


def test_self_tracing_is_guarded_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Telltale traces its own scanner when the SDK exists (M01); otherwise a silent no-op."""
    import sys
    import types

    monkeypatch.setattr(graph_mod, "_SELF_TRACED", False)
    monkeypatch.setitem(sys.modules, "telltale", types.ModuleType("telltale"))  # no init()
    assert graph_mod.init_self_tracing() is False
    seen = {}
    fake = types.ModuleType("telltale")
    fake.init = lambda **kw: seen.update(kw)
    monkeypatch.setitem(sys.modules, "telltale", fake)
    assert graph_mod.init_self_tracing() is True
    assert seen == {"service": "telltale-scanner"}
    broken = types.ModuleType("telltale")
    broken.init = lambda **kw: (_ for _ in ()).throw(RuntimeError("boom"))
    monkeypatch.setattr(graph_mod, "_SELF_TRACED", False)
    monkeypatch.setitem(sys.modules, "telltale", broken)
    assert graph_mod.init_self_tracing() is False  # never raises into the scanner
