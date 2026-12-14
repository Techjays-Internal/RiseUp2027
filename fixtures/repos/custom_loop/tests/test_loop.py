import json

from taskrunner import fallback, loop


class FakeClient:
    def __init__(self, replies):
        self.replies = replies

    def generate(self, prompt):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_loop_writes_note(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client = FakeClient([json.dumps({"tool": "write_note", "args": {"name": "hi", "text": "hello"}}), json.dumps({"done": "ok"})])
    assert loop.run_loop("say hi", client=client) == "ok"
    assert (tmp_path / "notes" / "hi.md").read_text() == "hello"


def test_fallback_on_error(monkeypatch):
    monkeypatch.setattr(loop, "local_generate", lambda p: json.dumps({"done": "local"}))
    assert loop.run_loop("x", client=FakeClient([OSError("down")])) == "local"
    assert fallback.OLLAMA_URL.startswith("http://localhost")
