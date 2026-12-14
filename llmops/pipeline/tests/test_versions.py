import subprocess

import versions


def git(cwd, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True)


def test_git_dirty_tracks_uncommitted_changes(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "test")
    (tmp_path / "a.txt").write_text("1")
    git(tmp_path, "add", "a.txt")
    git(tmp_path, "commit", "-qm", "init")
    clean = versions.git_state(tmp_path)
    assert clean["git_dirty"] is False and len(clean["git_commit"]) >= 7
    (tmp_path / "untracked.txt").write_text("scratch")                 # untracked files do not count
    assert versions.git_state(tmp_path)["git_dirty"] is False
    (tmp_path / "a.txt").write_text("2")
    assert versions.git_state(tmp_path)["git_dirty"] is True


def test_git_state_outside_a_repository_is_empty(tmp_path):
    assert versions.git_state(tmp_path) == {}


def test_versions_records_python_and_packages():
    v = versions.versions()
    assert {"python", "machine", "recorded_at"} <= set(v)
    assert "scikit-learn" in v
