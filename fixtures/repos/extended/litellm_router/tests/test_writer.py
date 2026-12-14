import types

from writer import agent, llm


def _resp(content=None, tool_calls=None):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))])


def test_draft_passes_fallbacks(monkeypatch):
    seen = {}
    monkeypatch.setattr(llm, "completion", lambda **kw: seen.update(kw) or _resp(content="x"))
    llm.draft([{"role": "user", "content": "hi"}])
    assert seen["fallbacks"] == llm.FALLBACKS and len(seen["fallbacks"]) == 2


def test_report_saved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    call = types.SimpleNamespace(id="1", function=types.SimpleNamespace(arguments='{"name": "week1", "body": "# Done"}'))
    replies = [_resp(tool_calls=[call]), _resp(content="saved")]
    monkeypatch.setattr(agent, "draft", lambda messages: replies.pop(0))
    assert agent.write_report("shipped login") == "saved"
    assert (tmp_path / "reports" / "week1.md").read_text() == "# Done"
