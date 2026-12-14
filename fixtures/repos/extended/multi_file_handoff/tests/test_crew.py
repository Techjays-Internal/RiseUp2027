import types

from crew.main import build, run


def _client(texts):
    def create(**kw):
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=texts.pop(0))])

    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def test_full_handoff_chain_with_revision():
    texts = ["1. add route", "def health(): ...", "REVISE add tests", "def health(): return 'ok'", "APPROVE"]
    result = run("Add /health", _client(texts))
    assert result["status"] == "approved"
    assert result["notes"] == "REVISE add tests"


def test_router_trail_and_hop_limit():
    router = build(_client(["plan", "code", "APPROVE"]))
    router.hand_off("planner", {"task": "t"})
    assert router.trail == ["planner", "coder", "reviewer"]
    router.max_hops = 3
    assert router.hand_off("planner", {"task": "t"})["status"] == "hop limit"
