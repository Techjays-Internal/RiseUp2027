from desk import graph, tools


def test_search_kb_finds_article():
    hits = tools.search_kb("refund")
    assert hits == [tools.KB["refund"]]
    assert tools.search_kb("nonexistent") == []


def test_escalate_ticket_mutates_list():
    tools.ESCALATIONS.clear()
    msg = tools.escalate_ticket("angry customer", priority="high")
    assert msg == "Escalated as ticket #1"
    assert tools.ESCALATIONS == [{"id": 1, "summary": "angry customer", "priority": "high"}]


def test_call_model_uses_bound_model(monkeypatch):
    seen = []

    class FakeModel:
        def invoke(self, messages):
            seen.append(messages)
            return "AI-REPLY"

    monkeypatch.setattr(graph, "get_model", lambda: FakeModel())
    out = graph.call_model({"messages": [("user", "hi")]})
    assert out == {"messages": ["AI-REPLY"]}
    assert seen == [[("user", "hi")]]
    assert graph.get_model is not None
