"""Unit tests for MFapi.in tool functions (HTTP is mocked)."""

from unittest.mock import patch

import requests

from tests.conftest import fake_http_response
from tools.mutual_fund_tools import MutualFundTools

PATCH_TARGET = "tools.mutual_fund_tools.requests.get"


# ---------- search_mutual_funds ----------

def test_search_returns_scheme_names_and_codes(settings):
    api_data = [
        {"schemeCode": 102000, "schemeName": "HDFC Large Cap Fund - Regular Plan - Growth Option"},
        {"schemeCode": 119018, "schemeName": "HDFC Large Cap Fund - Direct Plan - Growth Option"},
    ]
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=api_data)) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC Large Cap")

    get.assert_called_once()
    assert get.call_args.args[0] == "https://mfapi.test/mf/search"
    assert get.call_args.kwargs["params"] == {"q": "HDFC Large Cap"}
    assert get.call_args.kwargs["timeout"] == 1
    assert result["ok"] is True
    assert result["data"]["count"] == 2
    assert result["data"]["truncated"] is False
    assert result["data"]["results"][0] == {
        "scheme_code": 102000,
        "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option",
    }


def test_search_empty_results_is_ok_with_message(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=[])):
        result = MutualFundTools(settings).search_mutual_funds("zzqx nonexistent")

    assert result["ok"] is True
    assert result["data"]["count"] == 0
    assert result["data"]["results"] == []
    assert "no" in result["data"]["message"].lower()


def test_search_caps_results(settings):
    api_data = [{"schemeCode": i, "schemeName": f"Fund {i}"} for i in range(50)]
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=api_data)):
        result = MutualFundTools(settings).search_mutual_funds("Fund")

    assert result["data"]["count"] == 20
    assert result["data"]["total_matches"] == 50
    assert result["data"]["truncated"] is True


def test_search_timeout(settings):
    with patch(PATCH_TARGET, side_effect=requests.Timeout("slow")):
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result == {"ok": False, "error": {"type": "timeout", "message": result["error"]["message"]}}


def test_search_connection_error(settings):
    with patch(PATCH_TARGET, side_effect=requests.ConnectionError("down")):
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is False
    assert result["error"]["type"] == "connection_error"


def test_search_http_error(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(status_code=500)):
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is False
    assert result["error"]["type"] == "http_error"
    assert "500" in result["error"]["message"]


def test_search_non_json_response(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(json_error=True)):
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is False
    assert result["error"]["type"] == "unexpected_response"


def test_search_unexpected_shape(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data={"oops": True})):
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is False
    assert result["error"]["type"] == "unexpected_response"


def test_search_skips_malformed_items(settings):
    api_data = [{"schemeCode": 1, "schemeName": "Good Fund"}, {"bad": "item"}]
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=api_data)):
        result = MutualFundTools(settings).search_mutual_funds("Fund")
    assert result["ok"] is True
    assert result["data"]["results"] == [{"scheme_code": 1, "scheme_name": "Good Fund"}]


# ---------- get_mutual_fund_nav ----------

NAV_OK = {
    "meta": {
        "fund_house": "HDFC Mutual Fund",
        "scheme_code": 102000,
        "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option",
    },
    "data": [{"date": "01-12-2026", "nav": "1234.56700"}],
    "status": "SUCCESS",
}


def test_nav_success_passes_values_through_verbatim(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=NAV_OK)) as get:
        result = MutualFundTools(settings).get_mutual_fund_nav(102000)

    assert get.call_args.args[0] == "https://mfapi.test/mf/102000/latest"
    assert result == {
        "ok": True,
        "data": {
            "scheme_code": 102000,
            "scheme_name": "HDFC Large Cap Fund - Regular Plan - Growth Option",
            "fund_house": "HDFC Mutual Fund",
            "nav": "1234.56700",
            "nav_date": "01-12-2026",
            "source": "MFapi.in",
        },
    }


def test_nav_invalid_code_returns_not_found(settings):
    # MFapi returns HTTP 200 + status SUCCESS but empty data for unknown codes.
    api_data = {
        "meta": {"fund_house": "", "scheme_code": 0, "scheme_name": ""},
        "data": [],
        "status": "SUCCESS",
    }
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=api_data)):
        result = MutualFundTools(settings).get_mutual_fund_nav(1)
    assert result["ok"] is False
    assert result["error"]["type"] == "not_found"


def test_nav_http_400(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(status_code=400, json_data={"error": "invalid scheme_code"})):
        result = MutualFundTools(settings).get_mutual_fund_nav(999)
    assert result["ok"] is False
    assert result["error"]["type"] == "http_error"


def test_nav_missing_fields(settings):
    api_data = {"meta": {}, "data": [{"date": "01-12-2026"}], "status": "SUCCESS"}
    with patch(PATCH_TARGET, return_value=fake_http_response(json_data=api_data)):
        result = MutualFundTools(settings).get_mutual_fund_nav(102000)
    assert result["ok"] is False
    assert result["error"]["type"] == "unexpected_response"


def test_nav_timeout(settings):
    with patch(PATCH_TARGET, side_effect=requests.Timeout("slow")):
        result = MutualFundTools(settings).get_mutual_fund_nav(102000)
    assert result["ok"] is False
    assert result["error"]["type"] == "timeout"


# ---------- retries for transient MFapi.in failures (Friday) ----------

SEARCH_BODY = [{"schemeCode": 102000, "schemeName": "HDFC Large Cap Fund - Regular Plan - Growth Option"}]


def test_retry_after_timeout_then_success(settings):
    with patch(PATCH_TARGET, side_effect=[requests.Timeout("slow"), fake_http_response(json_data=SEARCH_BODY)]) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC Large Cap")
    assert result["ok"] is True and result["data"]["results"][0]["scheme_code"] == 102000
    assert get.call_count == 2


def test_retry_exhausted_reports_timeout_with_attempts(settings):
    with patch(PATCH_TARGET, side_effect=requests.Timeout("slow")) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["error"]["type"] == "timeout"
    assert "(2 attempts)" in result["error"]["message"]
    assert get.call_count == 2


def test_retry_after_connection_error_then_success(settings):
    with patch(PATCH_TARGET, side_effect=[requests.ConnectionError("reset"), fake_http_response(json_data=SEARCH_BODY)]) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is True and get.call_count == 2


def test_retry_after_http_503_then_success(settings):
    with patch(PATCH_TARGET, side_effect=[fake_http_response(status_code=503), fake_http_response(json_data=SEARCH_BODY)]) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["ok"] is True and get.call_count == 2


def test_http_5xx_exhausted_keeps_status_in_message(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(status_code=502)) as get:
        result = MutualFundTools(settings).search_mutual_funds("HDFC")
    assert result["error"]["type"] == "http_error"
    assert "HTTP 502" in result["error"]["message"] and "(2 attempts)" in result["error"]["message"]
    assert get.call_count == 2


def test_http_4xx_is_not_retried(settings):
    with patch(PATCH_TARGET, return_value=fake_http_response(status_code=400)) as get:
        result = MutualFundTools(settings).get_mutual_fund_nav(102000)
    assert result["error"]["type"] == "http_error"
    assert "attempts" not in result["error"]["message"]
    assert get.call_count == 1


def test_not_found_is_not_retried(settings):
    empty = fake_http_response(json_data={"meta": {}, "data": [], "status": "SUCCESS"})
    with patch(PATCH_TARGET, return_value=empty) as get:
        result = MutualFundTools(settings).get_mutual_fund_nav(99999999)
    assert result["error"]["type"] == "not_found"
    assert get.call_count == 1


def test_retries_can_be_disabled(settings):
    import dataclasses
    no_retry = dataclasses.replace(settings, mfapi_max_retries=0)
    with patch(PATCH_TARGET, side_effect=requests.Timeout("slow")) as get:
        result = MutualFundTools(no_retry).search_mutual_funds("HDFC")
    assert result["error"]["type"] == "timeout"
    assert "attempts" not in result["error"]["message"]
    assert get.call_count == 1
