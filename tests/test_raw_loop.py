"""Raw loop tested with a fake Anthropic client (no API calls)."""
from types import SimpleNamespace as NS

from raw_loop.agent import run_agent
from tests.test_agent import login


def text(t):
    return NS(type="text", text=t)


def tool(name, args, id_="tu_1"):
    return NS(type="tool_use", name=name, input=args, id=id_)


class FakeClient:
    """Mimics client.messages.create(...) returning scripted responses; records requests."""
    def __init__(self, replies):
        self.replies, self.requests = list(replies), []
        self.messages = self

    def create(self, **kw):
        self.requests.append(kw)
        content = self.replies.pop(0)
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
        return NS(content=content, stop_reason=stop, usage=NS(input_tokens=100, output_tokens=10))


def test_tool_then_answer(app_db):
    c = FakeClient([[tool("get_training_status", {})], [text("JAVA201 is overdue.")]])
    r = run_agent(login("arjun"), "what is overdue?", client=c, model="m", log=lambda *a: None)
    assert r["answer"] == "JAVA201 is overdue." and r["stopped_by"] == "end_turn" and r["steps"] == 2
    # the tool result went back to the model, matched by id, and contains real data
    result = c.requests[1]["messages"][-1]["content"][0]
    assert result["tool_use_id"] == "tu_1" and "JAVA201" in result["content"] and not result["is_error"]


def test_permission_error_is_sent_back_not_raised(app_db):
    c = FakeClient([[tool("get_training_status", {"employee": "Divya"})], [text("Not allowed.")]])
    r = run_agent(login("arjun"), "Divya's training?", client=c, model="m", log=lambda *a: None)
    result = c.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "not authorized" in result["content"]
    assert r["answer"] == "Not allowed."


def test_max_steps_stops_a_looping_model(app_db):
    c = FakeClient([[tool("list_courses", {}, f"tu_{i}")] for i in range(10)])
    r = run_agent(login("arjun"), "loop forever", client=c, model="m", max_steps=3, log=lambda *a: None)
    assert r["stopped_by"] == "max_steps" and len(c.requests) == 3
