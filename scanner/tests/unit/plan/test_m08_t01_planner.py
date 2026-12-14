"""M08-T01: planner rule ladder → PatchStep list."""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_scanner.plan import PlanError
from telltale_scanner.testing import commit_all, langgraph_only, plan_for, settings_for

pytestmark = pytest.mark.usefixtures("quiet_sdk", "no_claude")


DECORATOR = '@telltale.capture(endpoint="ep_custom", kind="file")'


def _actions(plan: dict, action: str) -> list[dict]:
    return [s for s in plan["steps"] if s["action"] == action]


def test_M08_T01_G1_langgraph_repo_plan_is_init_only(golden_git, work_dir: Path) -> None:
    repo = langgraph_only(golden_git("langgraph_support"))
    commit_all(repo, "pure langgraph")
    _, plan = plan_for(repo, work_dir)
    inits = _actions(plan, "add_init")
    # the console script's function wins over the __main__ guard in the same file
    assert [(s["file"], s["symbol"], s["where"]) for s in inits] == [
        ("support/main.py", "main", "function")
    ]
    assert _actions(plan, "add_decorator") == []
    methods = {e["method"] for e in plan["entries"]}
    assert methods <= {"instrumentor", "framework"}, plan["entries"]
    assert plan["summary"].startswith("init() in main.py, @capture on 0 functions")


def test_M08_T01_G2_custom_loop_plan_decorates_client_and_tools(golden_git, work_dir) -> None:
    _, plan = plan_for(golden_git("custom_loop"), work_dir)
    decs = {(s["file"], s["symbol"]): s for s in _actions(plan, "add_decorator")}
    assert set(decs) == {
        ("taskrunner/llmclient/client.py", "InferenceClient.generate"),
        ("taskrunner/fallback.py", "local_generate"),
        ("taskrunner/notes.py", "write_note"),
    }
    assert decs[("taskrunner/notes.py", "write_note")]["kind"] == "file"
    assert decs[("taskrunner/fallback.py", "local_generate")]["parse"] is True
    assert all(s["endpoint_id"].startswith("ep_") for s in decs.values())
    assert [(s["file"], s["where"]) for s in _actions(plan, "add_init")] == [
        ("taskrunner/loop.py", "main_guard")
    ]
    tail = [s["action"] for s in plan["steps"][-3:]]
    assert tail == ["add_dependency", "env_example", "write_manifest"]
    assert plan["summary"] == "init() in loop.py, @capture on 3 functions, 1 parse mapping"


def test_M08_T01_B1_already_decorated_endpoint_gets_no_duplicate_step(golden_git, work_dir) -> None:
    repo = golden_git("custom_loop")
    notes = repo / "taskrunner/notes.py"
    text = notes.read_text(encoding="utf-8")
    notes.write_text(
        text.replace(
            "from pathlib import Path\n", "from pathlib import Path\n\nimport telltale\n"
        ).replace("def write_note", f"{DECORATOR}\ndef write_note"),
        encoding="utf-8",
    )
    commit_all(repo, "decorate write_note by hand")
    _, plan = plan_for(repo, work_dir)
    targets = [(s["file"], s["symbol"]) for s in _actions(plan, "add_decorator")]
    assert ("taskrunner/notes.py", "write_note") not in targets
    assert len(targets) == 2
    entry = next(e for e in plan["entries"] if e["name"] and "write_note" in e["name"])
    assert entry["method"] == "existing"


def test_M08_T01_B2_no_entry_point_fails_with_candidates(golden_git, work_dir) -> None:
    repo = golden_git("custom_loop")
    loop = repo / "taskrunner/loop.py"
    text = loop.read_text(encoding="utf-8")
    loop.write_text(text.split('if __name__ == "__main__":')[0], encoding="utf-8")
    commit_all(repo, "library only")
    with pytest.raises(PlanError) as err:
        plan_for(repo, work_dir)
    msg = str(err.value)
    assert "no entry point detected" in msg
    assert "taskrunner/loop.py:run_loop" in msg
    assert "--entry" in msg


def test_M08_T01_extra_entry_override_and_llm_for_unmatched(golden_git, work_dir) -> None:
    """--entry places init() where asked; an explicit entry with a bad function fails."""
    repo = golden_git("custom_loop")
    _, plan = plan_for(repo, work_dir, entry="taskrunner/loop.py:run_loop")
    assert [(s["file"], s["symbol"], s["where"]) for s in _actions(plan, "add_init")] == [
        ("taskrunner/loop.py", "run_loop", "function")
    ]
    with pytest.raises(PlanError, match="no function 'nope'"):
        plan_for(repo, work_dir / "2", entry="taskrunner/loop.py:nope")


def test_M08_T01_extra_llm_only_for_endpoints_without_rule_match(
    golden_git, work_dir, fake_claude
) -> None:
    """A module-level call site has no function to decorate → the LLM is asked (with the
    file's functions); its answer becomes a plan entry with a justification."""
    from telltale_scanner.naming.budget import LLMRunner
    from telltale_scanner.plan.planner import _ask_llm

    repo = golden_git("custom_loop")
    settings = settings_for(work_dir, model="claude-code/haiku")
    runner = LLMRunner(model=settings.models.scanner, budget_usd=1.0, timeout_s=30)
    item = {
        "id": "ep_mod001",
        "file": "taskrunner/notes.py",
        "symbol": "<module>",
        "kind": "llm",
        "line": 3,
    }
    answers = _ask_llm(runner, [item], repo)
    assert answers["ep_mod001"]["method"] == "capture"
    assert answers["ep_mod001"]["symbol"] == "write_note"
    assert answers["ep_mod001"]["justification"]
    sent = [r for r in fake_claude.requests if "plan_items" in r["stdin"]]
    assert len(sent) == 1
