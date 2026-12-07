from pepsight.tools.glossary import get_business_glossary
from pepsight.tools.registry import TOOL_SCHEMAS, execute_tool


def test_glossary_returns_official_definitions():
    result = execute_tool(None, "get_business_glossary", {})

    assert not result.is_error
    assert "current plan" in result.content.lower()
    assert "subscription_type = 1" in result.content
    assert "1 = TRADITIONAL, 2 = VIRTUAL" in result.content


def test_glossary_missing_file_is_an_error(tmp_path):
    result = get_business_glossary(tmp_path / "missing.md")

    assert result.is_error
    assert result.as_text().startswith("ERROR: Glossary unavailable")


def test_glossary_tool_is_registered():
    names = [t["function"]["name"] for t in TOOL_SCHEMAS]
    assert names == ["list_tables", "run_query", "get_business_glossary"]
