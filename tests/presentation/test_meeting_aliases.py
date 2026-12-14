import json

import pytest

from standup_copilot.presentation.meeting_aliases import load_or_create_aliases


def test_aliases_file_created_with_default(tmp_path):
    path = tmp_path / "cfg" / "meeting_aliases.json"
    aliases = load_or_create_aliases(path)
    assert aliases == {"Acme Update Standup": "acme-standup"}
    assert json.loads(path.read_text()) == aliases


def test_existing_aliases_are_loaded_not_overwritten(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps({"Weekly Sync": "weekly"}))
    assert load_or_create_aliases(path) == {"Weekly Sync": "weekly"}


def test_aliases_invalid_json_names_file(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    with pytest.raises(ValueError, match="bad.json"):
        load_or_create_aliases(path)


def test_aliases_wrong_shape_names_file(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[1, 2]")
    with pytest.raises(ValueError, match="list.json"):
        load_or_create_aliases(path)


@pytest.mark.parametrize("bad", ["../x", "/abs", "", "A b"])
def test_alias_invalid_slug_value_names_file_and_key(tmp_path, bad):
    path = tmp_path / "al.json"
    path.write_text(json.dumps({"Weekly Sync": bad}))
    with pytest.raises(ValueError, match=r"al\.json.*Weekly Sync"):
        load_or_create_aliases(path)
