import json

import pytest

from standup_copilot.data.repositories.file_eval_case_source import FileEvalCaseSource


def _write_case(root, name, expected=None, transcript="Maya: hi", seed=None):
    d = root / name
    d.mkdir()
    exp = {"id": name, "meeting_date": "2026-12-01", "category": "missed-item",
           "items": [{"type": "action", "owner": "Maya"}]}
    exp.update(expected or {})
    if transcript is not None:
        (d / "transcript.txt").write_text(transcript)
    (d / "expected.json").write_text(exp if isinstance(exp, str) else json.dumps(exp))
    if seed is not None:
        (d / "seed.json").write_text(json.dumps(seed))
    return d


def test_file_source_loads_case_with_seed(tmp_path):
    seed = [{"id": 1, "type": "blocker", "summary": "DB migration", "owner": "Omar",
             "state": "open", "first_seen": "2026-11-30", "last_seen": "2026-11-30",
             "source_quote": "q", "meeting_date": "2026-11-30"}]
    _write_case(tmp_path, "c02", seed=seed, transcript="Omar: done")
    _write_case(tmp_path, "c01")
    (tmp_path / "README.md").write_text("ignore me")
    (tmp_path / ".hidden").mkdir()

    cases = FileEvalCaseSource(tmp_path).load()

    assert [c.id for c in cases] == ["c01", "c02"]
    assert cases[0].seed == [] and cases[0].transcript == "Maya: hi"
    assert cases[1].transcript == "Omar: done"
    assert cases[1].seed[0].id == 1 and cases[1].seed[0].owner == "Omar"


def test_file_source_bad_json_names_case_dir(tmp_path):
    d = _write_case(tmp_path, "c01")
    (d / "expected.json").write_text("{not json")

    with pytest.raises(ValueError, match="c01"):
        FileEvalCaseSource(tmp_path).load()


def test_file_source_missing_transcript_names_case_dir(tmp_path):
    _write_case(tmp_path, "c01", transcript=None)
    with pytest.raises(ValueError, match="c01"):
        FileEvalCaseSource(tmp_path).load()


def test_file_source_invalid_schema_and_bad_seed_name_dir(tmp_path):
    _write_case(tmp_path, "c01", expected={"bogus": 1})
    with pytest.raises(ValueError, match="c01"):
        FileEvalCaseSource(tmp_path).load()
    other = tmp_path / "o"
    other.mkdir()
    _write_case(other, "c02", seed=[{"nope": 1}])
    with pytest.raises(ValueError, match="c02"):
        FileEvalCaseSource(other).load()


def test_file_source_id_must_match_dir(tmp_path):
    _write_case(tmp_path, "c01", expected={"id": "other"})
    with pytest.raises(ValueError, match="c01"):
        FileEvalCaseSource(tmp_path).load()


def test_file_source_only_filter(tmp_path):
    for name in ("c01", "c02", "c03"):
        _write_case(tmp_path, name)
    src = FileEvalCaseSource(tmp_path)

    assert [c.id for c in src.load(["c03", "c01"])] == ["c01", "c03"]
    with pytest.raises(ValueError, match="c99"):
        src.load(["c99"])


def test_file_source_missing_root(tmp_path):
    with pytest.raises(ValueError, match="nope"):
        FileEvalCaseSource(tmp_path / "nope").load()
