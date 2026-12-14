import asyncio
import types

from research import tools
from research.agent import ResearchAgent


def _resp(content=None, tool_calls=None):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))])


class FakeHttp:
    def __init__(self, timeout):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url):
        return types.SimpleNamespace(text=f"page {url}")


def test_concurrent_tools(monkeypatch):
    monkeypatch.setattr(tools.httpx, "AsyncClient", FakeHttp)
    calls = [
        types.SimpleNamespace(id="a", function=types.SimpleNamespace(name="search_docs", arguments='{"query": "free"}')),
        types.SimpleNamespace(id="b", function=types.SimpleNamespace(name="fetch_page", arguments='{"url": "https://x.test"}')),
    ]
    replies = [_resp(tool_calls=calls), _resp(content="100 per day")]
    seen = []

    async def create(**kw):
        seen.append(list(kw["messages"]))
        return replies.pop(0)

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    assert asyncio.run(ResearchAgent(client).run("free tier?")) == "100 per day"
    tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["a", "b"]
    assert "limits" in tool_msgs[0]["content"]
