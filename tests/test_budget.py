import json

from support_resolver.harness.budget import over_budget
from support_resolver.trace.tracer import Tracer


def test_over_budget(tmp_path):
    t = Tracer("b", tmp_path, model="claude/sonnet")
    t.event("model_call", step=1, prompt_tokens=150_000, completion_tokens=0)  # $0.30
    assert not over_budget(t, 0.50)
    t.event("model_call", step=2, prompt_tokens=150_000, completion_tokens=0)  # $0.60
    assert over_budget(t, 0.50)


def test_unknown_price_skips_cap_once(tmp_path):
    t = Tracer("b", tmp_path, model="codex")
    t.event("model_call", step=1, prompt_tokens=10, completion_tokens=1)
    assert not over_budget(t, 0.01) and not over_budget(t, 0.01)
    types = [json.loads(line)["type"] for line in t.path.read_text().splitlines()]
    assert types.count("cost_cap_unavailable") == 1
