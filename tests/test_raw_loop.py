import json
from types import SimpleNamespace as NS

from agent.config import Settings
from agent.trace import Tracer
from raw_loop.loop import run_raw


class FakeToolbox:
    def __init__(self):
        self.calls = []

    def dispatch(self, name, args):
        self.calls.append((name, json.loads(args)))
        return '{"count": 0, "matches": []}'


def _resp(content=None, tool=None):
    tcs = None
    if tool:
        tcs = [NS(id="c1", type="function", function=NS(name=tool[0], arguments=json.dumps(tool[1])))]
    msg = NS(content=content, tool_calls=tcs, role="assistant")
    return NS(choices=[NS(message=msg, finish_reason="tool_calls" if tcs else "stop")],
              usage=NS(prompt_tokens=10, completion_tokens=2))


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.seen = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kw):
        self.seen.append(kw)
        return self.script.pop(0) if self.script else _resp(tool=("find_text", {"query": "again"}))


def _settings(tmp_path, steps=5):
    return Settings(base_url="x", api_key="x", model="claude", max_steps=steps, app_dir=tmp_path)


def test_loop_executes_tool_then_finishes(tmp_path):
    client = FakeClient([_resp(tool=("find_text", {"query": "paywall"})), _resp(content="Done: 0 changes")])
    tb = FakeToolbox()
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_raw("sys", "user", tb, tr, _settings(tmp_path), client=client)
    assert out == "Done: 0 changes"
    assert tb.calls == [("find_text", {"query": "paywall"})]
    # tool result was sent back to the model with the matching id
    assert client.seen[1]["messages"][-1] == {"role": "tool", "tool_call_id": "c1", "content": '{"count": 0, "matches": []}'}
    assert "temperature" not in client.seen[0]


def test_loop_stops_at_max_steps(tmp_path):
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_raw("sys", "user", FakeToolbox(), tr, _settings(tmp_path, steps=3), client=FakeClient([]))
    assert out.startswith("STOPPED: reached max steps (3)")
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "max_steps" and summary["model_calls"] == 3


def test_model_error_finishes_trace(tmp_path):
    class Boom(FakeClient):
        def _create(self, **kw):
            raise RuntimeError("504 CLI request timed out")
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_raw("sys", "user", FakeToolbox(), tr, _settings(tmp_path), client=Boom([]))
    assert out.startswith("ERROR: model call failed")
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "error"
