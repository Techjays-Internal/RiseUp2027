import types

from chatsvc import service
from chatsvc.tools import summarize_thread


def _resp(content=None, tool_calls=None):
    msg = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


def test_summarize_thread_reads_list():
    msgs = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
    out = summarize_thread(msgs, limit=1)
    assert out.startswith("2 messages")
    assert "assistant: b" in out and "user: a" not in out


def test_reply_runs_tool_then_answers(monkeypatch):
    call = types.SimpleNamespace(
        id="c1", function=types.SimpleNamespace(name="summarize_thread", arguments='{"limit": 2}')
    )
    replies = [_resp(tool_calls=[call]), _resp(content="you said hi")]
    seen = []

    def create(**kw):
        seen.append(list(kw["messages"]))
        return replies.pop(0)

    fake = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setattr(service, "get_client", lambda provider="openai": fake)
    svc = service.ChatService()
    assert svc.reply("t1", "hi") == "you said hi"
    tool_msg = [m for m in seen[1] if m.get("role") == "tool"][0]
    assert "user: hi" in tool_msg["content"]
    assert svc.threads["t1"][-1] == {"role": "assistant", "content": "you said hi"}
