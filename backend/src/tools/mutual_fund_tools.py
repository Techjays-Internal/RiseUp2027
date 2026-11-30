"""Mutual fund tools backed by MFapi.in (https://www.mfapi.in/docs/).

These functions only talk to the external API and shape the result. They know
nothing about the LLM or the agent loop.

Every function returns a structured result:
    {"ok": True,  "data": {...}}
    {"ok": False, "error": {"type": "...", "message": "..."}}

Values such as NAV and NAV date are passed through exactly as MFapi.in returns
them; nothing is computed or invented here.
"""

import logging
import time

import requests

from config import Settings

logger = logging.getLogger(__name__)

MAX_SEARCH_RESULTS = 20
SOURCE = "MFapi.in"


def _ok(data: dict) -> dict:
    return {"ok": True, "data": data}


def _error(error_type: str, message: str) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message}}


class MutualFundTools:
    def __init__(self, settings: Settings):
        self.base_url = settings.mfapi_base_url
        self.timeout = settings.mfapi_timeout_seconds
        self.max_retries = settings.mfapi_max_retries
        self.backoff = settings.mfapi_retry_backoff_seconds

    def _get_json(self, url: str, params: dict | None = None):
        """GET a URL and return (json_body, None) or (None, error_result).

        Transient failures (timeout, connection error, HTTP 5xx) are retried up to
        `mfapi_max_retries` times. 4xx responses, bad JSON and unexpected shapes are
        never retried: repeating the same request would give the same answer.
        """
        attempts = 1 + self.max_retries
        for attempt in range(1, attempts + 1):
            response, error = self._request(url, params)
            transient = error is not None or response.status_code >= 500
            if not transient or attempt == attempts:
                break
            reason = error["error"]["type"] if error else f"HTTP {response.status_code}"
            logger.info("MFapi.in %s on attempt %d/%d; retrying", reason, attempt, attempts)
            time.sleep(self.backoff)

        suffix = f" ({attempts} attempts)" if attempts > 1 else ""
        if error:
            error["error"]["message"] += suffix
            return None, error
        return self._parse(response, suffix)

    def _request(self, url: str, params: dict | None):
        """One HTTP attempt: (response, None) or (None, error_result) for network failures."""
        try:
            return requests.get(url, params=params, timeout=self.timeout), None
        except requests.Timeout:
            return None, _error("timeout", f"MFapi.in did not respond within {self.timeout}s.")
        except requests.ConnectionError as exc:
            return None, _error("connection_error", f"Could not connect to MFapi.in: {exc}")
        except requests.RequestException as exc:
            return None, _error("http_error", f"Request to MFapi.in failed: {exc}")

    @staticmethod
    def _parse(response, suffix: str = ""):
        if response.status_code >= 400:
            detail = ""
            try:
                body = response.json()
                if isinstance(body, dict) and body.get("error"):
                    detail = f": {body['error']}"
            except ValueError:
                pass
            retried = suffix if response.status_code >= 500 else ""
            return None, _error("http_error", f"MFapi.in returned HTTP {response.status_code}{detail}{retried}")

        try:
            return response.json(), None
        except ValueError:
            return None, _error("unexpected_response", "MFapi.in returned a non-JSON response.")

    def search_mutual_funds(self, query: str) -> dict:
        body, error = self._get_json(f"{self.base_url}/mf/search", params={"q": query})
        if error:
            return error
        if not isinstance(body, list):
            return _error("unexpected_response", "Expected a list of schemes from MFapi.in search.")

        schemes = [
            {"scheme_code": item["schemeCode"], "scheme_name": item["schemeName"]}
            for item in body
            if isinstance(item, dict) and "schemeCode" in item and "schemeName" in item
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
