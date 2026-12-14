import types

from agent import tools
from agent.main import run


def test_delete_records_mutates_list():
    tools.RECORDS[:] = [{"id": 1, "status": "stale"}, {"id": 2, "status": "active"}]
    assert tools.delete_records("stale") == 1
    assert [r["id"] for r in tools.RECORDS] == [2]


def test_loop_runs_delete_tool():
    tools.RECORDS[:] = [{"id": 1, "name": "A", "status": "stale"}]
    use = types.SimpleNamespace(type="tool_use", id="t1", name="delete_records", input={"status": "stale"})
    done = types.SimpleNamespace(type="text", text="removed 1")
    replies = [types.SimpleNamespace(content=[use]), types.SimpleNamespace(content=[done])]
    create = lambda **kw: replies.pop(0)
    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    assert run("clean up", client) == "removed 1"
    assert tools.RECORDS == []
