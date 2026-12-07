"""Mutual fund tools backed by MFapi.in (https://www.mfapi.in/docs/).

These functions only talk to the external API and shape the result. They know
nothing about the LLM or the agent loop.

Every function returns a structured result:
    {"ok": True,  "data": {...}}
    {"ok": False, "error": {"type": "...", "message": "..."}}

Values such as NAV and NAV date are passed through exactly as MFapi.in returns
them; nothing is computed or invented here.
"""

import requests  # noqa: F401  HTTP goes through services.retry; tests patch <module>.requests.get

from config import Settings
from services.retry import get_with_retries, provider_policy

MAX_SEARCH_RESULTS = 20
SOURCE = "MFapi.in"


def _ok(data: dict) -> dict:
    return {"ok": True, "data": data}


def _error(error_type: str, message: str) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message}}


def _scheme_code(value) -> int | None:
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


class MutualFundTools:
    def __init__(self, settings: Settings):
        self.base_url = settings.mfapi_base_url
        self.timeout = settings.mfapi_timeout_seconds
        self.max_retries = settings.mfapi_max_retries
        self.backoff = settings.mfapi_retry_backoff_seconds
        self.policy = provider_policy(settings, settings.mfapi_max_retries, settings.mfapi_retry_backoff_seconds)

    def _get_json(self, url: str, params: dict | None = None):
        """GET a URL and return (json_body, None) or (None, error_result).

        Transient failures (timeout, connection error, HTTP 429 and 5xx) are retried by the shared
        policy in services/retry.py: up to `mfapi_max_retries` times, exponential backoff with
        jitter, Retry-After honoured, bounded by RETRY_BUDGET_SECONDS. Other 4xx responses, bad
        JSON and unexpected shapes are never retried: the same request would give the same answer.
        """
        outcome = get_with_retries(url, params=params, timeout=self.timeout, policy=self.policy, provider=SOURCE)
        count = len(outcome.attempts)
        suffix = f" ({count} attempts)" if count > 1 else ""
        if outcome.error_type:
            # Generic messages: exception text can contain hosts, ports and URLs.
            messages = {
                "timeout": f"MFapi.in did not respond within {self.timeout}s.",
                "connection_error": "Could not connect to MFapi.in.",
                "http_error": "Request to MFapi.in failed.",
                "run_deadline_exceeded": "The run's time limit was reached before MFapi.in could answer.",
            }
            return None, _error(outcome.error_type, messages[outcome.error_type] + suffix)
        return self._parse(outcome.response, suffix)

    @staticmethod
    def _parse(response, suffix: str = ""):
        if response.status_code == 429:
            return None, _error("rate_limited", f"MFapi.in is rate limiting requests (HTTP 429){suffix}.")
        if response.status_code >= 400:
            detail = ""
            try:
                body = response.json()
                if isinstance(body, dict) and body.get("error"):
                    detail = f": {str(body['error'])[:200]}"
            except ValueError:
                pass
            return None, _error("http_error", f"MFapi.in returned HTTP {response.status_code}{detail}{suffix}")

        try:
            return response.json(), None
        except ValueError:
            content = getattr(response, "content", None)
            if isinstance(content, (bytes, str)) and not content.strip():
                return None, _error("empty_response", "MFapi.in returned an empty response body.")
            return None, _error("unexpected_response", "MFapi.in returned a non-JSON response.")

    def search_mutual_funds(self, query: str) -> dict:
        body, error = self._get_json(f"{self.base_url}/mf/search", params={"q": query})
        if error:
            return error
        if not isinstance(body, list):
            return _error("unexpected_response", "Expected a list of schemes from MFapi.in search.")

        # Keep only well-formed items: an integer code (digit strings accepted) and a string name.
        schemes = [
            {"scheme_code": code, "scheme_name": item["schemeName"]}
            for item in body
            if isinstance(item, dict) and isinstance(item.get("schemeName"), str)
            and (code := _scheme_code(item.get("schemeCode"))) is not None
        ]

        if not schemes:
            return _ok({
                "query": query,
                "count": 0,
                "total_matches": 0,
                "truncated": False,
                "results": [],
                "message": f"No mutual fund schemes matched '{query}'.",
                "source": SOURCE,
            })

        shown = schemes[:MAX_SEARCH_RESULTS]
        return _ok({
            "query": query,
            "count": len(shown),
            "total_matches": len(schemes),
            "truncated": len(schemes) > len(shown),
            "results": shown,
            "source": SOURCE,
        })

    def get_mutual_fund_nav(self, scheme_code: int) -> dict:
        body, error = self._get_json(f"{self.base_url}/mf/{scheme_code}/latest")
        if error:
            return error
        if not isinstance(body, dict) or not isinstance(body.get("data"), list):
            return _error("unexpected_response", "Unexpected response shape from MFapi.in NAV endpoint.")

        # MFapi returns HTTP 200 with empty data for unknown scheme codes.
        if not body["data"]:
            return _error("not_found", f"No NAV data found for scheme code {scheme_code}. The code may be invalid.")

        latest = body["data"][0]
        meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        if not isinstance(latest, dict) or not latest.get("nav") or not latest.get("date"):
            return _error("unexpected_response", "MFapi.in NAV response is missing 'nav' or 'date'.")

        return _ok({
            "scheme_code": scheme_code,
            "scheme_name": meta.get("scheme_name") or None,
            "fund_house": meta.get("fund_house") or None,
            "nav": latest["nav"],
            "nav_date": latest["date"],
            "source": SOURCE,
        })

    # ----- Thursday: full NAV history (used by tools/research_tools.py) -----

    def fetch_nav_history(self, scheme_code: int) -> tuple[dict | None, dict | None]:
        """GET /mf/{scheme_code}: full NAV history, newest first.

        Returns (body, None) on success or (None, error_result). The raw body can
        contain thousands of rows, so callers must summarise it, never pass it to
        the LLM.
        """
        body, error = self._get_json(f"{self.base_url}/mf/{scheme_code}")
        if error:
            return None, error
        if not isinstance(body, dict) or not isinstance(body.get("data"), list):
            return None, _error("unexpected_response", "Unexpected response shape from MFapi.in history endpoint.")
        if not body["data"]:
            return None, _error("not_found", f"No NAV data found for scheme code {scheme_code}. The code may be invalid.")
        return body, None
