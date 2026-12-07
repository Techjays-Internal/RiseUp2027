import pytest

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
