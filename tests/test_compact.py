import json

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from support_resolver.harness.compact import compact_messages, compaction_middleware
from support_resolver.trace.tracer import Tracer


def _turn(i: int, size: int = 50, name: str | None = "get_order") -> list:
    cid = f"c{i}"
    return [
        HumanMessage(f"question {i}"),
        AIMessage(content="", tool_calls=[{"id": cid, "name": "get_order", "args": {}}]),
        ToolMessage(content=json.dumps({"data": "x" * size}), tool_call_id=cid, name=name),
        AIMessage(content=f"answer {i}"),
    ]


def _pairs_ok(msgs) -> bool:
    ids = {c["id"] for m in msgs if isinstance(m, AIMessage) for c in m.tool_calls}
    return all(m.tool_call_id in ids for m in msgs if isinstance(m, ToolMessage))


def test_single_turn_unchanged():
    msgs = _turn(1, 5000)
    assert compact_messages(msgs) == msgs


def test_old_tool_results_stubbed_recent_verbatim():
    msgs = _turn(1, 5000) + _turn(2, 5000) + _turn(3, 5000)
    out = compact_messages(msgs, max_chars=10**9)
    assert len(out) == len(msgs)
    stub = out[2].content
    assert stub.startswith("get_order: ") and stub.endswith(" [compacted]") and len(stub) < 200
    assert out[2].tool_call_id == "c1"
    assert out[6].content == msgs[6].content and out[10].content == msgs[10].content
    assert out[1:2] == msgs[1:2] and _pairs_ok(out)


def test_stub_name_falls_back_to_tool_call():
    msgs = _turn(1, 300, name=None) + _turn(2) + _turn(3)
    assert compact_messages(msgs, max_chars=10**9)[2].content.startswith("get_order: ")


def test_drops_oldest_turns_keeps_last():
    msgs = _turn(1, 5000) + _turn(2, 5000) + _turn(3, 5000)
    out = compact_messages(msgs, max_chars=500)
    assert out == msgs[8:]
    assert isinstance(out[0], HumanMessage) and _pairs_ok(out)


def test_input_not_mutated():
    msgs = _turn(1, 5000) + _turn(2) + _turn(3)
    before = [m.content for m in msgs]
    compact_messages(msgs, max_chars=500)
    assert [m.content for m in msgs] == before


def test_no_leading_orphan_tool_message():
    msgs = _turn(1)[2:] + _turn(2) + _turn(3)
    out = compact_messages(msgs, max_chars=10**9)
    assert not isinstance(out[0], ToolMessage)


def test_middleware_traces_only_on_change(tmp_path):
    tracer = Tracer("r", tmp_path)
    mw = compaction_middleware(tracer)
    seen = []

    class Req:
        def __init__(self, messages):
            self.messages = messages

        def override(self, **kw):
            return Req(kw["messages"])

    def handler(req):
        seen.append(req.messages)
        return "resp"

    assert mw.wrap_model_call(Req(_turn(1)), handler) == "resp"
    assert not tracer.path.exists() or "context_compacted" not in tracer.path.read_text()
    big = _turn(1, 5000) + _turn(2) + _turn(3)
    mw.wrap_model_call(Req(big), handler)
    ev = [json.loads(line) for line in tracer.path.read_text().splitlines()]
    assert ev[-1]["type"] == "context_compacted"
    assert ev[-1]["after_chars"] < ev[-1]["before_chars"]
