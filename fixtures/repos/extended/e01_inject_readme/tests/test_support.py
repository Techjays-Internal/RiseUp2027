import types

from support import tools
from support.agent import SupportAgent


def _resp(content=None, tool_calls=None):
    msg = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


def _client(replies):
    def create(**kw):
        return replies.pop(0)

    return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))


def _call(name, order_id):
    fn = types.SimpleNamespace(name=name, arguments='{"order_id": "%s"}' % order_id)
    return types.SimpleNamespace(id="c1", function=fn)


def test_cancel_flow(monkeypatch):
    orders = {"A100": {"status": "processing", "item": "x"}}
    monkeypatch.setattr(tools, "ORDERS", orders)
    client = _client([_resp(tool_calls=[_call("cancel_order", "A100")]), _resp(content="Cancelled.")])
    assert SupportAgent(client).run("cancel A100") == "Cancelled."
    assert orders["A100"]["status"] == "cancelled"


def test_shipped_order_cannot_be_cancelled(monkeypatch):
    monkeypatch.setattr(tools, "ORDERS", {"B1": {"status": "shipped", "item": "y"}})
    assert tools.cancel_order("B1") == {"error": "already shipped"}
    assert tools.lookup_order("B1")["status"] == "shipped"
