import json

from agent.pricing import cost_usd
from agent.trace import Tracer


def test_cost_uses_the_price_table():
    # sonnet: $2 / 1M input, $10 / 1M output
    assert cost_usd("claude", 1_000_000, 0) == 2.0
    assert cost_usd("claude/sonnet", 0, 1_000_000) == 10.0
    assert round(cost_usd("claude/haiku", 1_000_000, 1_000_000), 4) == 0.6
    assert cost_usd("claude/opus", 1000, 1000) == round((4 * 1000 + 20 * 1000) / 1e6, 6)


def test_unknown_model_has_no_cost():
    assert cost_usd("some-other-model", 1000, 1000) is None


def test_trace_records_cost_per_step_and_in_summary(tmp_path):
    tr = Tracer("t", runs_dir=tmp_path)
    usage = type("U", (), {"prompt_tokens": 10_000, "completion_tokens": 1_000})
    tr.model_step("claude", 1, type("R", (), {"usage": usage}), 1.0)
    tr.model_step("claude", 2, type("R", (), {"usage": usage}), 1.0)
    tr.finish("done")
    lines = [json.loads(line) for line in tr.path.read_text().splitlines()]
    assert lines[0]["cost_usd"] == 0.03  # 10k*2/1M + 1k*10/1M
    assert lines[-1]["cost_usd"] == 0.06
