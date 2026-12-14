import types

from tickets.agent import TicketAgent


def test_classify_with_function_call():
    call = types.SimpleNamespace(type="function_call", call_id="fc1", arguments='{"customer_id": "c-1"}')
    replies = [
        types.SimpleNamespace(id="r1", output=[call], output_text=""),
        types.SimpleNamespace(id="r2", output=[types.SimpleNamespace(type="message")], output_text="bug/P1"),
    ]
    seen = []

    def create(**kw):
        seen.append(kw)
        return replies.pop(0)

    agent = TicketAgent(types.SimpleNamespace(responses=types.SimpleNamespace(create=create)))
    assert agent.classify("c-1", "App crashes on login") == "bug/P1"
    assert seen[1]["previous_response_id"] == "r1"
    assert seen[1]["input"][0]["output"] == "enterprise"
