"""The held-out split can be run against a real model once. A second run needs --force and is recorded."""
import json

from evals import run_evals as r


def test_first_real_heldout_run_is_allowed_and_then_locked(tmp_path):
    assert r.heldout_lock_problem("heldout", "anthropic/claude-haiku-5-5", False, tmp_path) is None
    r.write_heldout_lock("pydantic_ai", "anthropic/claude-haiku-5-5", 15, tmp_path)
    msg = r.heldout_lock_problem("heldout", "anthropic/claude-haiku-5-5", False, tmp_path)
    assert msg and "already" in msg and "--force" in msg


def test_force_allows_a_rerun_and_the_lock_remembers_it(tmp_path):
    r.write_heldout_lock("raw", "m", 15, tmp_path)
    assert r.heldout_lock_problem("heldout", "m", True, tmp_path) is None
    r.write_heldout_lock("raw", "m", 15, tmp_path, forced=True)
    runs = json.loads((tmp_path / r.HELDOUT_LOCK).read_text())["runs"]
    assert len(runs) == 2 and runs[1]["forced"] is True and runs[0]["forced"] is False


def test_dev_split_and_the_scripted_model_are_never_locked(tmp_path):
    r.write_heldout_lock("raw", "m", 15, tmp_path)
    assert r.heldout_lock_problem("dev", "m", False, tmp_path) is None
    assert r.heldout_lock_problem("heldout", "fake", False, tmp_path) is None   # plumbing check, no real model


def test_an_unreadable_lock_blocks_rather_than_allows(tmp_path):
    (tmp_path / r.HELDOUT_LOCK).write_text("{nope")
    assert r.heldout_lock_problem("heldout", "m", False, tmp_path)


def test_the_lock_is_written_before_any_case_runs(tmp_path, monkeypatch):
    """An interrupted held-out run must still use up the single run: the lock goes down first."""
    from evals import run_evals
    seen = {}

    def boom(*a, **k):
        seen["lock_exists"] = (tmp_path / run_evals.HELDOUT_LOCK).exists()
        raise KeyboardInterrupt

    monkeypatch.setattr(run_evals, "RESULTS", tmp_path)
    monkeypatch.setattr(run_evals, "run_case", boom)
    monkeypatch.setattr("sys.argv", ["run_evals", "--split", "heldout", "--model", "anthropic/claude-haiku-5-5", "--cases", "h01"])
    import pytest
    with pytest.raises(KeyboardInterrupt):
        run_evals.main()
    assert seen["lock_exists"] is True
    assert run_evals.heldout_lock_problem("heldout", "anthropic/claude-haiku-5-5", False, tmp_path)


def test_a_corrupt_lock_is_kept_aside_not_erased_by_a_forced_rerun(tmp_path):
    from evals.run_evals import HELDOUT_LOCK, write_heldout_lock
    (tmp_path / HELDOUT_LOCK).write_text("{not json")
    write_heldout_lock("pydantic_ai", "m", 15, tmp_path, forced=True)
    assert (tmp_path / (HELDOUT_LOCK + ".corrupt")).read_text() == "{not json"
