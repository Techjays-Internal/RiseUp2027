from standup_copilot.data.agents.prompts import system_prompt


def test_system_prompt_core_rules_in_both_modes():
    for mode in ("native", "text"):
        p = system_prompt(mode)
        for word in ("action", "blocker", "decision", "risk", "resolve_date",
                     "search", "source_quote", "verbatim", "submit_extraction"):
            assert word in p, (mode, word)
        assert "never guess" in p.lower()


def test_text_mode_renders_given_tools():
    tools = [{"type": "function", "function": {
        "name": "frobnicate", "description": "Frob a thing.",
        "parameters": {"type": "object", "properties": {"thing": {"type": "string"}}}}}]
    p = system_prompt("text", tools)
    assert "frobnicate: Frob a thing." in p
    assert '{"type": "object", "properties": {"thing": {"type": "string"}}}' in p
    assert "frobnicate" not in system_prompt("native", tools)


def test_text_mode_has_no_hard_coded_tool_list():
    assert "Available tools" not in system_prompt("text")


def test_text_mode_adds_json_protocol():
    assert '{"tool": "<name>", "args": {...}}' in system_prompt("text")
    assert "exactly one JSON object" in system_prompt("text")
    assert "exactly one JSON object" not in system_prompt("native")


def test_unowned_work_is_still_an_action():
    # Eval baseline (c02, c09): unowned tasks were typed `blocker`. The action
    # definition must not require an owner or a due date.
    for mode in ("native", "text"):
        p = system_prompt(mode)
        assert "has an owner and a due_date" not in p, mode
        assert "with no owner is still an action" in p, mode
        assert 'owner "unknown"' in p, mode
        assert "not a blocker" in p, mode
