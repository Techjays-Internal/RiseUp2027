import asyncio
import types

from market import tools
from market.agent import MarketAgent


def _resp(content=None, tool_calls=None):
    msg = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


class FakeHttp:
    def __init__(self, timeout):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, params=None):
        data = {"price": 42.5} if "symbol" in params else {"headlines": ["a", "b"]}
        return types.SimpleNamespace(json=lambda: data)


def _call(id_, name, args):
    return types.SimpleNamespace(id=id_, function=types.SimpleNamespace(name=name, arguments=args))


def test_tools_run_via_gather(monkeypatch):
    monkeypatch.setattr(tools.httpx, "AsyncClient", FakeHttp)
    calls = [_call("a", "get_stock_price", '{"symbol": "ACME"}'), _call("b", "get_news", '{"topic": "ACME"}')]
    replies = [_resp(tool_calls=calls), _resp(content="done")]
    seen = []

    async def create(**kw):
        seen.append(list(kw["messages"]))
        return replies.pop(0)

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    assert asyncio.run(MarketAgent(client).run("acme?")) == "done"
    tool_msgs = [m for m in seen[1] if m.get("role") == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["a", "b"]
    assert "42.5" in tool_msgs[0]["content"]
