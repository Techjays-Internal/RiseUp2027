from standup_copilot.data.agents.action_parser import ParsedAction, parse_action


def test_parse_action_fenced_submit():
    content = 'Done.\n```json\n{"meeting_date": "2026-12-01", "items": []}\n```'
    assert parse_action(content) == ParsedAction(
        "submit_extraction", {"meeting_date": "2026-12-01", "items": []})


def test_parse_action_tool_object():
    content = '{"tool": "search_tracker", "args": {"query": "login"}}'
    assert parse_action(content) == ParsedAction("search_tracker", {"query": "login"})


def test_parse_action_plain_text_none():
    assert parse_action("I think the team discussed login.") is None
    assert parse_action(None) is None
    assert parse_action("") is None


def test_parse_action_takes_first_object_with_trailing_text():
    content = 'Sure: {"tool": "list_open_items", "args": {}} and then {"tool": "x", "args": {}}'
    assert parse_action(content) == ParsedAction("list_open_items", {})


def test_parse_action_skips_leading_non_json_braces():
    content = 'Note {not json}. {"tool": "list_open_items", "args": {}}'
    assert parse_action(content) == ParsedAction("list_open_items", {})


def test_parse_action_tool_without_args_defaults_empty():
    assert parse_action('{"tool": "list_open_items"}') == ParsedAction("list_open_items", {})


def test_parse_action_unrecognised_object_none():
    assert parse_action('{"answer": 42}') is None
    assert parse_action('[1, 2]') is None
    assert parse_action('{"tool": 5, "args": {}}') is None
    assert parse_action('{"tool": "x", "args": [1]}') is None
