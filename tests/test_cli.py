"""QA regression tests for the command line: bad inputs must give clear errors, not crashes.
No model calls."""

from cia.__main__ import main


def test_run_missing_notice_gives_clear_error(capsys):
    assert main(["run", "does/not/exist.md"]) == 2
    out = capsys.readouterr().out
    assert "notice file not found" in out and "available notices" in out


def test_run_empty_notice_is_rejected_before_any_model_call(tmp_path, capsys):
    empty = tmp_path / "empty.md"
    empty.write_text("   \n")
    assert main(["run", str(empty)]) == 2
    assert "notice file is empty" in capsys.readouterr().out


def test_eval_unknown_case_id_lists_valid_ids(capsys):
    assert main(["eval", "--case", "no-such-case"]) == 2
    out = capsys.readouterr().out
    assert "unknown case id" in out and "pay-01" in out


def test_model_server_down_returns_error_result_not_crash(monkeypatch, tmp_path):
    from cia import config
    from cia.graph import run
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path)  # keep the real traces folder clean
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setattr(config, "LLM_TIMEOUT_S", 3)
    result = run(str(config.NOTICES_DIR / "ai-model-retirement.md"))
    assert result["error"] and "could not parse notice" in result["error"]
    assert result["verdicts"] == []
