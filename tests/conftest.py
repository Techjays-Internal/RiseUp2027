"""Shared test fixtures and helpers."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from config import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        openai_base_url="http://test-gateway/v1",
        openai_api_key="test-key",
        openai_model="test-model",
        llm_timeout_seconds=5,
        llm_max_retries=0,
        agent_max_iterations=5,
        mfapi_base_url="https://mfapi.test",
        mfapi_timeout_seconds=1,
        trace_dir=tmp_path / "traces",
        mfapi_retry_backoff_seconds=0,  # retries stay on (default 1) but tests never sleep
    )


def fake_http_response(status_code: int = 200, json_data=None, json_error: bool = False):
    """Build a mock requests.Response."""
    response = MagicMock()
    response.status_code = status_code
    if json_error:
        response.json.side_effect = ValueError("not json")
    else:
        response.json.return_value = json_data
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"{status_code} error", response=response
        )
    else:
        response.raise_for_status.return_value = None
    return response
