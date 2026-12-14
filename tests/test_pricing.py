import pytest

from forkcast import pricing
from forkcast.pricing import cost_usd, live_cost_usd


def test_gemini_4_live_text_tokens_use_the_published_rates():
    # $0.75 in, $4.50 out per million text tokens
    assert cost_usd("gemini-4-live", {"prompt": 1_000_000, "output": 1_000_000}) == pytest.approx(5.25)


def test_text_model_tokens_are_priced():
    # gemini-3.5-flash-lite: $0.30 in, $2.50 out per million (thinking billed as output)
    assert cost_usd("gemini-3.5-flash-lite", {"prompt": 2_000, "output": 100}) == pytest.approx(0.00085)


def test_missing_output_tokens_count_as_zero():
    assert cost_usd("gemini-3.5-flash-lite", {"prompt": 1_000_000, "output": None}) == pytest.approx(0.30)


def test_the_offline_planner_costs_nothing():
    assert cost_usd("offline-planner", None) == 0.0


def test_an_unknown_model_is_not_guessed():
    assert cost_usd("some-future-model", {"prompt": 10, "output": 10}) is None


def test_a_priced_model_without_usage_data_is_unknown():
    assert cost_usd("gemini-3.5-flash-lite", None) is None


def test_live_minutes_use_the_published_per_minute_rates():
    # audio in $0.005/min, audio out $0.018/min, video $0.002/min
    cost = live_cost_usd("gemini-4-live", audio_in_s=60, audio_out_s=60, video_s=60)
    assert cost == pytest.approx(0.025)


def test_live_cost_adds_instruction_text_tokens():
    cost = live_cost_usd("gemini-4-live", audio_in_s=0, audio_out_s=0, video_s=0, text_in_tokens=1_000_000)
    assert cost == pytest.approx(0.75)


def test_live_cost_of_an_unknown_model_is_not_guessed():
    assert live_cost_usd("not-a-live-model", audio_in_s=60, audio_out_s=0, video_s=0) is None


# --- Week 3: the swap, judge and weakened models, and prices that change on a date -------------


def test_week3_models_are_priced_from_the_page():
    million_in, million_out = {"prompt": 1_000_000, "output": 0}, {"prompt": 0, "output": 1_000_000}
    assert pricing.cost_usd("gemini-3.8-flash", million_in) == 0.75
    assert pricing.cost_usd("gemini-3.8-flash", million_out) == 3.75
    assert pricing.cost_usd("gemini-3.6-flash", million_in) == 0.75
    assert pricing.cost_usd("gemini-2.5-flash-lite", million_out) == 0.40
    assert pricing.cost_usd("gemini-3.1-flash-lite", million_in) == 0.25


def test_a_scheduled_price_applies_from_its_date():
    from datetime import date

    tokens = {"prompt": 1_000_000, "output": 1_000_000}
    assert pricing.cost_usd("gemini-3.8-flash", tokens, on=date(2026, 12, 31)) == 0.75 + 3.75
    assert pricing.cost_usd("gemini-3.8-flash", tokens, on=date(2027, 1, 1)) == 1.50 + 7.50
    assert pricing.cost_usd("gemini-3.5-flash-lite", tokens, on=date(2027, 1, 1)) == 0.30 + 2.50
    assert pricing.next_change("gemini-3.8-flash", date(2026, 12, 14)) == (
        date(2027, 1, 1),
        pricing.Price(1.50, 7.50),
    )
    assert pricing.next_change("gemini-3.5-flash-lite", date(2026, 12, 14)) is None


def test_live_cost_from_tokens_by_modality_uses_the_per_token_rates():
    m = 1_000_000
    assert pricing.live_cost_from_tokens("gemini-4-live", {"in": {"text": m}, "out": {}}) == 0.75
    assert pricing.live_cost_from_tokens("gemini-4-live", {"in": {"audio": m}, "out": {}}) == 3.00
    assert pricing.live_cost_from_tokens("gemini-4-live", {"in": {"video": m, "image": m}, "out": {}}) == 2.00
    assert (
        pricing.live_cost_from_tokens("gemini-4-live", {"in": {}, "out": {"audio": m, "text": m}})
        == 12.00 + 4.50
    )
    assert pricing.live_cost_from_tokens("gemini-3.5-flash-lite", {"in": {"audio": m}, "out": {}}) is None
