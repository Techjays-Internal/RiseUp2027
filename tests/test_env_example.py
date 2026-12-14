"""Every SUKHAMANO_* value in .env.example matches the code's default, so copying it changes nothing."""

from pathlib import Path

from sukhamano import context, guardrails, llm


def test_env_example_values_equal_code_defaults(monkeypatch):
    monkeypatch.delenv("SUKHAMANO_HISTORY_DAYS", raising=False)
    defaults = {
        "SUKHAMANO_QA_TOKEN_BUDGET": context.DEFAULT_BUDGET,
        "SUKHAMANO_HISTORY_DAYS": context.history_days(),  # the default sits inline in history_days()
        "SUKHAMANO_RUN_COST_CAP_USD": llm.DEFAULT_RUN_COST_CAP,
        "SUKHAMANO_PRICE_IN_PER_MTOK": llm.DEFAULT_PRICE[0],
        "SUKHAMANO_PRICE_OUT_PER_MTOK": llm.DEFAULT_PRICE[1],
        "SUKHAMANO_MAX_ELDER_MSGS": guardrails.DEFAULT_LIMITS["elder"],
        "SUKHAMANO_MAX_FAMILY_MSGS": guardrails.DEFAULT_LIMITS["family"],
    }
    env = Path(__file__).parent.parent / ".env.example"
    found = {}
    for line in env.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key in defaults and value:
            found[key] = value
            assert float(value) == defaults[key], f"{key}={value} in .env.example, code default {defaults[key]}"
    assert set(found) == set(defaults)  # every harness limit is listed, so none is checked by accident
