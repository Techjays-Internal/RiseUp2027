"""W01-T02 tests for the hand-written raw loop (offline, scripted model)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import raw_loop  # noqa: E402
import show_trace  # noqa: E402

REPO = ROOT / "fixtures" / "repos" / "shell_agent"
FILE = "devbot/tools.py"


def _run(script: str, max_steps: int = 8) -> tuple[dict, list[dict]]:
    events: list[dict] = []
    model = raw_loop.scripted_model(FILE, script)
    out = raw_loop.run(REPO, FILE, "dev-bot", model, max_steps, events.append)
    return out, events


def test_W01_T02_G1_offline_run_names_every_endpoint() -> None:
    out, events = _run("name")
    assert out["status"] == "done"
    assert out["names"] == {
        "run_command": "dev-bot › run_command",
        "read_file": "dev-bot › read_file",
        "write_file": "dev-bot › write_file",
    }
    types = [e["type"] for e in events]
    assert types[:2] == ["model_call", "tool_call"] and types[-1] == "stop"
    for e in events:  # every step event has its latency; model calls carry token fields
        if e["type"] != "stop":
            assert e["latency_ms"] >= 0
        if e["type"] == "model_call":
            assert {"tokens_in", "tokens_out", "cost_usd", "reply"} <= e.keys()


def test_W01_T02_G1_stops_at_max_steps_on_a_looping_script() -> None:
    out, events = _run("loop", max_steps=4)
    assert out["status"] == "max_steps" and out["steps"] == 4
    assert sum(e["type"] == "model_call" for e in events) == 4
    assert events[-1] == {"step": 4, "type": "stop", "reason": "max_steps"}


def test_W01_T02_G1_cli_writes_a_json_lines_trace(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    code = raw_loop.main(["--repo", str(REPO), "--file", FILE, "--trace", str(trace)])
    assert code == 0
    records = [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines()]
    assert records[-1]["reason"] == "done"
    assert raw_loop.main(["--repo", str(REPO), "--script", "loop", "--max-steps", "2"]) == 1


def test_W01_T02_B1_tool_error_becomes_an_actionable_message() -> None:
    out, events = _run("typo")
    first = next(e for e in events if e["type"] == "tool_call")
    assert first["result"]["error"] == "no file tools.py"
    assert FILE in first["result"]["hint"]  # tells the model which path exists
    assert "Traceback" not in json.dumps(events)
    assert out["status"] == "done"  # the model used the hint and recovered


def test_W01_T02_B1_every_tool_failure_is_returned_not_raised() -> None:
    state = {"repo": REPO, "agent": "dev-bot", "endpoints": [], "names": {}}
    cases = [
        ("nope", {}),  # unknown tool
        ("list_endpoints", {}),  # missing argument
        ("list_endpoints", {"path": "../../../etc/passwd"}),  # outside the repo
        ("propose_name", {"symbol": "x", "name": "no separator"}),
        ("propose_name", {"symbol": "x", "name": "other › x"}),  # wrong agent part
        ("propose_name", {"symbol": "x", "name": "dev-bot › " + "a" * 40}),  # too long
        ("finish", {}),  # nothing listed yet
        ("list_endpoints", {"path": None}),  # bad type: still a message
    ]
    for tool, args in cases:
        result = raw_loop.run_tool(state, tool, args)
        assert set(result) == {"error", "hint"}, (tool, args, result)
        assert result["hint"]


def test_W01_T02_G1_live_model_errors_stop_the_loop_cleanly() -> None:
    def broken(prompt: str, history: list, agent: str) -> tuple[dict, dict]:
        raise RuntimeError("claude -p exited with code 1")

    events: list[dict] = []
    out = raw_loop.run(REPO, FILE, "dev-bot", broken, 5, events.append)
    assert out["status"] == "model_error"
    assert events == [
        {
            "step": 1,
            "type": "stop",
            "reason": "model_error",
            "error": "claude -p exited with code 1",
        }
    ]


def test_W01_T03_show_trace_reads_the_committed_live_trace(capsys) -> None:
    trace = HERE / "traces" / "live-claude-code-haiku.jsonl"
    assert show_trace.main([str(trace)]) == 0
    out = capsys.readouterr().out
    assert "step 1 model" in out and "step 6 stop   done" in out


def test_W01_T02_spike_langgraph_matches_the_raw_loop() -> None:
    import spike_langgraph

    for script, max_steps in (("name", 8), ("typo", 8), ("loop", 3)):
        raw_events: list[dict] = []
        lg_events: list[dict] = []
        raw = raw_loop.run(
            REPO,
            FILE,
            "dev-bot",
            raw_loop.scripted_model(FILE, script),
            max_steps,
            raw_events.append,
        )
        lg = spike_langgraph.run(
            REPO,
            FILE,
            "dev-bot",
            raw_loop.scripted_model(FILE, script),
            max_steps,
            lg_events.append,
        )
        assert lg["status"] == raw["status"], script
        strip = [{k: v for k, v in e.items() if k != "latency_ms"} for e in raw_events]
        assert [{k: v for k, v in e.items() if k != "latency_ms"} for e in lg_events] == strip
