"""Stock history tool backed by Alpha Vantage (free tier).

Verified on 2026-12-03: TIME_SERIES_DAILY with outputsize=compact works for
BSE symbols such as RELIANCE.BSE and returns the last 100 trading days.
`outputsize=full` and NSE symbols are not used because they were not verified
on the free tier.

The API key is sent as a query parameter and is never included in results,
error messages, traces or logs.
"""

import re

import requests

from config import Settings
from tools.analytics import build_series, parse_iso_date, period_start, summarize_period

STOCK_PERIODS = ["1w", "1m", "3m", "max"]  # max = everything in the compact window (~100 trading days)
SOURCE = "Alpha Vantage TIME_SERIES_DAILY (compact: last 100 trading days, daily closes, not real-time)"
_SYMBOL_PATTERN = re.compile(r"^[A-Z0-9&\-]{1,20}\.BSE$")


def _ok(data: dict) -> dict:
    return {"ok": True, "data": data}


def _error(error_type: str, message: str) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message}}


class StockTools:
    def __init__(self, settings: Settings):
        self._api_key = settings.alpha_vantage_api_key
        self.base_url = settings.alpha_vantage_base_url
        self.timeout = settings.alpha_vantage_timeout_seconds

    def _scrub(self, text: str) -> str:
        return text.replace(self._api_key, "***") if self._api_key else text

    def get_stock_history(self, symbol: str, period: str = "3m") -> dict:
        if not self._api_key:
            return _error("not_configured", "ALPHA_VANTAGE_API_KEY is not set, so stock data is unavailable.")
        symbol = symbol.strip().upper()
        if not _SYMBOL_PATTERN.match(symbol):
            return _error("invalid_arguments",
                          "Only BSE symbols are supported, in the form TICKER.BSE (for example RELIANCE.BSE).")

        params = {"function": "TIME_SERIES_DAILY", "symbol": symbol, "outputsize": "compact", "apikey": self._api_key}
        # Error messages are generic on purpose: request exceptions include the URL, which contains the key.
        try:
            response = requests.get(f"{self.base_url}/query", params=params, timeout=self.timeout)
        except requests.Timeout:
            return _error("timeout", f"Alpha Vantage did not respond within {self.timeout}s.")
        except requests.ConnectionError:
            return _error("connection_error", "Could not connect to Alpha Vantage.")
        except requests.RequestException:
            return _error("http_error", "Request to Alpha Vantage failed.")
        if response.status_code >= 400:
            return _error("http_error", f"Alpha Vantage returned HTTP {response.status_code}.")
        try:
            body = response.json()
        except ValueError:
            return _error("unexpected_response", "Alpha Vantage returned a non-JSON response.")
        if not isinstance(body, dict):
            return _error("unexpected_response", "Unexpected response shape from Alpha Vantage.")

        # Alpha Vantage reports errors and limits with HTTP 200.
        if "Error Message" in body:
            return _error("invalid_symbol", f"Alpha Vantage has no daily data for symbol {symbol}.")
        for key in ("Note", "Information"):
            if key in body:
                return _error("rate_limited", "Alpha Vantage refused the request (rate limit or plan restriction): "
                              + self._scrub(str(body[key]))[:200])

        series_data = body.get("Time Series (Daily)")
        if not isinstance(series_data, dict) or not series_data:
            return _error("unexpected_response", "Alpha Vantage response has no daily time series.")
        rows = [(day, values.get("4. close")) for day, values in series_data.items() if isinstance(values, dict)]
        series = build_series(rows, parse_iso_date)
        if len(series) < 2:
            return _error("insufficient_data", f"Not enough daily prices returned for {symbol}.")

        end = series[-1].date
        start = series[0].date if period == "max" else period_start(end, period)
        try:
            stats = summarize_period(series, start, end)
        except ValueError as exc:
            return _error("insufficient_data", str(exc))

        return _ok({
            "symbol": symbol,
            "period": period,
            "latest_close": series[-1].raw,
            "latest_date": end.isoformat(),
            "start_date": stats["start_date"],
            "start_close": stats["start_value"],
            "end_date": stats["end_date"],
            "end_close": stats["end_value"],
            "return_pct": stats["return_pct"],
            "highest_close": stats["high"],
            "lowest_close": stats["low"],
            "trading_days": stats["data_points"],
            "available_range": {"first_date": series[0].date.isoformat(), "last_date": end.isoformat()},
            "recent_closes": [{"date": p.date.isoformat(), "close": p.raw} for p in series[-5:]],
            "range_note": stats["range_note"],
            "calculation": "return_pct = (end_close / start_close - 1) * 100, computed in Python",
            "source": SOURCE,
        })
