import json

import pytest

from forkcast import cli


def test_one_offline_turn_prints_the_call_the_reply_and_a_costed_summary(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    trace = tmp_path / "run.jsonl"
    code = cli.main(["--offline", "--trace", str(trace), "I just drank a glass of water."])
    out = capsys.readouterr().out
    assert code == 0
    assert "offline planner" in out
    assert "You: I just drank a glass of water." in out
    assert "→ tool_call log_water(ml=250)" in out
    assert "Forkcast: " in out
    assert "cost $0.0000" in out and trace.as_posix() in out
    last = json.loads(trace.read_text(encoding="utf-8").splitlines()[-1])
    assert last["kind"] == "summary" and last["tool_calls"] == 1


def test_no_key_falls_back_to_the_offline_planner_and_says_so(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    code = cli.main(["--trace", str(tmp_path / "t.jsonl"), "I get chest pain after eating."])
    out = capsys.readouterr().out
    assert code == 0
    assert "offline planner (no API key)" in out
    assert "rule-based stand-in" in out


def test_turns_are_required():
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code == 2


def test_a_fault_can_be_injected_by_hand(capsys, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    code = cli.main(
        [
            "--offline",
            "--fault",
            "down",
            "--trace",
            str(tmp_path / "t.jsonl"),
            "I had chicken biryani for lunch.",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "rough estimate" in out and "broken on purpose: down" in out


def test_the_cli_says_when_trace_export_is_on(capsys, tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(cli, "configure_export", lambda: "Langfuse at http://localhost:3000")
    cli.main(["--offline", "--trace", str(tmp_path / "t.jsonl"), "I just drank a glass of water."])
    assert "Trace export: Langfuse at http://localhost:3000" in capsys.readouterr().out
