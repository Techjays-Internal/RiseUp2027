"""Unit tests for the Alpha Vantage stock tool (HTTP mocked). The API key must never leak."""

import dataclasses
import json
from datetime import date, timedelta
from unittest.mock import patch

import pytest
import requests

from tests.conftest import fake_http_response
from tools.stock_tools import StockTools

PATCH = "tools.stock_tools.requests.get"
SECRET = "SECRET-KEY-123"


@pytest.fixture
def stock(settings):
    return StockTools(dataclasses.replace(settings, alpha_vantage_api_key=SECRET,
                                          alpha_vantage_base_url="https://av.test"))


def av_body(days=100, start=date(2026, 7, 1)):
    series = {}
    for i in range(days):
        d = start + timedelta(days=i)
        series[d.isoformat()] = {"1. open": "1", "2. high": "1", "3. low": "1",
                                 "4. close": f"{1000 + i:.4f}", "5. volume": "10"}
    return {"Meta Data": {"2. Symbol": "RELIANCE.BSE"}, "Time Series (Daily)": series}


def no_secret(result):
    assert SECRET not in json.dumps(result)


def test_success_summary(stock):
    with patch(PATCH, return_value=fake_http_response(json_data=av_body())) as get:
        result = stock.get_stock_history("reliance.bse", "1m")
    assert get.call_args.args[0] == "https://av.test/query"
    assert get.call_args.kwargs["params"]["symbol"] == "RELIANCE.BSE"
    assert get.call_args.kwargs["params"]["outputsize"] == "compact"
    data = result["data"]
    assert data["latest_date"] == "2026-10-08" and data["latest_close"] == "1099.0000"
    assert data["start_date"] == "2026-09-08"
    assert data["return_pct"] == round((1099 / 1069 - 1) * 100, 2)
    assert len(data["recent_closes"]) == 5
    no_secret(result)


def test_max_period_uses_whole_window(stock):
    with patch(PATCH, return_value=fake_http_response(json_data=av_body())):
        data = stock.get_stock_history("RELIANCE.BSE", "max")["data"]
    assert data["start_date"] == "2026-07-01" and data["trading_days"] == 100


def test_missing_key(settings):
    result = StockTools(settings).get_stock_history("RELIANCE.BSE", "1m")
    assert result["error"]["type"] == "not_configured"


@pytest.mark.parametrize("symbol", ["RELIANCE", "RELIANCE.NS", "AAPL", "RELIANCE.BSE;DROP"])
def test_only_bse_symbols(stock, symbol):
    with patch(PATCH) as get:
        result = stock.get_stock_history(symbol, "1m")
    get.assert_not_called()
    assert result["error"]["type"] == "invalid_arguments"


def test_invalid_symbol_from_provider(stock):
    body = {"Error Message": "Invalid API call."}
    with patch(PATCH, return_value=fake_http_response(json_data=body)):
        result = stock.get_stock_history("NOPE.BSE", "1m")
    assert result["error"]["type"] == "invalid_symbol"


def test_rate_limit_message_is_scrubbed(stock):
    body = {"Information": f"Rate limit reached for key {SECRET}. Please upgrade."}
    with patch(PATCH, return_value=fake_http_response(json_data=body)):
        result = stock.get_stock_history("RELIANCE.BSE", "1m")
    assert result["error"]["type"] == "rate_limited"
    no_secret(result)


@pytest.mark.parametrize("exc,error_type", [
    (requests.Timeout(f"timeout https://av.test/query?apikey={SECRET}"), "timeout"),
    (requests.ConnectionError(f"refused https://av.test/query?apikey={SECRET}"), "connection_error"),
    (requests.RequestException(f"boom apikey={SECRET}"), "http_error"),
])
def test_network_errors_never_include_key(stock, exc, error_type):
    with patch(PATCH, side_effect=exc):
        result = stock.get_stock_history("RELIANCE.BSE", "1m")
    assert result["error"]["type"] == error_type
    no_secret(result)


def test_http_and_shape_errors(stock):
    with patch(PATCH, return_value=fake_http_response(status_code=503)):
        assert stock.get_stock_history("RELIANCE.BSE", "1m")["error"]["type"] == "http_error"
    with patch(PATCH, return_value=fake_http_response(json_error=True)):
        assert stock.get_stock_history("RELIANCE.BSE", "1m")["error"]["type"] == "unexpected_response"
    with patch(PATCH, return_value=fake_http_response(json_data={"Meta Data": {}})):
        assert stock.get_stock_history("RELIANCE.BSE", "1m")["error"]["type"] == "unexpected_response"


def test_settings_repr_hides_keys(settings):
    s = dataclasses.replace(settings, alpha_vantage_api_key=SECRET)
    assert SECRET not in repr(s)
