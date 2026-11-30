"""Backend selection from .env settings."""
import pytest

from incident_agent.llm import GEMINI_BASE_URL, SUBAPI_BASE_URL, ConfigError, load_config


def test_defaults_to_subapi_with_placeholder_key_and_no_retries():
    config = load_config({})
    assert config.backend == 'subapi'
    assert config.base_url == SUBAPI_BASE_URL
    assert config.api_key == 'local-dev'
    assert config.model == 'claude'
    assert config.max_retries == 0


def test_subapi_uses_gateway_key_and_model_when_set():
    config = load_config({'LLM_BACKEND': 'subapi', 'SUBAPI_API_KEY': 'gw-secret',
                          'SUBAPI_MODEL': 'claude/opus'})
    assert config.api_key == 'gw-secret'
    assert config.model == 'claude/opus'


def test_gemini_uses_openai_compatible_endpoint_and_hydrogen():
    config = load_config({'LLM_BACKEND': 'Gemini', 'GEMINI_API_KEY': 'abc'})
    assert config.backend == 'gemini'
    assert config.base_url == GEMINI_BASE_URL
    assert config.api_key == 'abc'
    assert config.model == 'gemini-4-hydrogen'


def test_gemini_without_key_is_a_clear_error():
    with pytest.raises(ConfigError, match='GEMINI_API_KEY'):
        load_config({'LLM_BACKEND': 'gemini'})


def test_unknown_backend_is_rejected():
    with pytest.raises(ConfigError, match='LLM_BACKEND'):
        load_config({'LLM_BACKEND': 'openai'})


# AGENT_LOOP picks the loop: PydanticAI (default) or the raw week-1 loop.
from incident_agent.llm import load_agent_loop  # noqa: E402


def test_agent_loop_defaults_to_pydantic():
    assert load_agent_loop({}) == 'pydantic'


def test_agent_loop_accepts_raw_ignoring_case_and_spaces():
    assert load_agent_loop({'AGENT_LOOP': ' RAW '}) == 'raw'


def test_unknown_agent_loop_is_rejected():
    with pytest.raises(ConfigError, match='AGENT_LOOP'):
        load_agent_loop({'AGENT_LOOP': 'langgraph'})
