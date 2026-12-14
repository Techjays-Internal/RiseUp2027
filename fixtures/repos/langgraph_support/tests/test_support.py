import types

from conftest import FakeChat

from support import main as main_mod
from support import notify
from support.tools import issue_refund, read_ticket, search_orders
from support.utils import llm


class _Resp:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"text": "summary"}


def test_tools():
    assert len(search_orders.invoke({"customer_id": "c-42"})) == 2
    assert "refund" in read_ticket.invoke({"ticket_id": "t-1"})
    assert issue_refund.invoke({"order_id": "o-2", "amount": 12.0})["status"] == "issued"


def test_full_conversation(monkeypatch):
    sent = {}
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **kw: _Resp())
    monkeypatch.setattr(notify.requests, "post", lambda url, json, timeout: sent.update(json) or _Resp())
    call = types.SimpleNamespace(tool_calls=[{"name": "search_orders", "args": {"customer_id": "c-42"}}])
    done = types.SimpleNamespace(tool_calls=[], content="Refund on its way")
    FakeChat.replies = [call, done]
    result = main_mod.main(["thread-1"])
    assert result["summary"] == "summary"
    assert sent["customer_id"] == "c-42"
