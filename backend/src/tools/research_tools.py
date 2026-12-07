"""Mutual fund research tools for the LangGraph agent (Thursday).

- get_mutual_fund_nav: latest NAV, plus optional statistics for a period.
- compare_mutual_funds: compares returns of 2-4 funds over one common date range.

Data comes from MFapi.in (GET /mf/{scheme_code}). All numbers are calculated in
Python (tools/analytics.py); the raw NAV history is never returned to the model.
"""

from datetime import date

from config import Settings
from tools.analytics import (
    PERIOD_DAYS,
    Point,
    build_series,
    parse_iso_date,
    parse_mfapi_date,
    period_start,
    summarize_period,
)
from tools.mutual_fund_tools import SOURCE, MutualFundTools

PERIODS = list(PERIOD_DAYS)  # 1w, 1m, 3m, 6m, 1y, 3y, 5y


def _ok(data: dict) -> dict:
    return {"ok": True, "data": data}


def _error(error_type: str, message: str) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message}}


class ResearchTools:
    def __init__(self, settings: Settings, mf: MutualFundTools | None = None):
        self.mf = mf or MutualFundTools(settings)

    # ----- helpers -----

    def _load(self, scheme_code: int) -> tuple[dict, list[Point], dict | None]:
        """Fetch and parse a fund's history. Returns (meta, series, error)."""
        body, error = self.mf.fetch_nav_history(scheme_code)
        if error:
            return {}, [], error
        rows = [(r.get("date"), r.get("nav")) for r in body["data"] if isinstance(r, dict)]
        series = build_series(rows, parse_mfapi_date)
        if not series:
            return {}, [], _error("unexpected_response", f"MFapi.in returned no usable NAV values for {scheme_code}.")
        meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        return meta, series, None

    @staticmethod
    def _resolve_range(period: str | None, start_date: str | None, end_date: str | None,
                       latest: date) -> tuple[date | None, date | None, dict | None]:
        """Turn period / explicit dates into (start, end). End defaults to the latest NAV date."""
        if period and (start_date or end_date):
            return None, None, _error("invalid_arguments", "Use either 'period' or 'start_date'/'end_date', not both.")
        if end_date and not start_date:
            return None, None, _error("invalid_arguments", "'end_date' requires 'start_date'.")
        if period:
            return period_start(latest, period), latest, None
        if not start_date:
            return None, None, None
        try:
            start = parse_iso_date(start_date)
            end = parse_iso_date(end_date) if end_date else latest
        except ValueError:
            return None, None, _error("invalid_arguments", "Dates must use the format YYYY-MM-DD.")
        if start >= end:
            return None, None, _error("invalid_arguments", "'start_date' must be before 'end_date'.")
        return start, min(end, latest), None

    # ----- tools -----

    def get_mutual_fund_nav(self, scheme_code: int, period: str | None = None,
                            start_date: str | None = None, end_date: str | None = None) -> dict:
        meta, series, error = self._load(scheme_code)
        if error:
            return error
        latest = series[-1]
        start, end, error = self._resolve_range(period, start_date, end_date, latest.date)
        if error:
            return error

        data = {
            "scheme_code": scheme_code,
            "scheme_name": meta.get("scheme_name") or None,
            "fund_house": meta.get("fund_house") or None,
            "latest_nav": latest.raw,
            "latest_nav_date": latest.date.isoformat(),
            "history_available": {"first_date": series[0].date.isoformat(), "last_date": latest.date.isoformat()},
            "source": SOURCE,
        }
        if start is not None:
            try:
                stats = summarize_period(series, start, end)
            except ValueError as exc:
                return _error("insufficient_data", str(exc))
            data["period"] = {
                "requested": {"period": period, "start_date": start.isoformat(), "end_date": end.isoformat()},
                "start_date": stats["start_date"],
                "start_nav": stats["start_value"],
                "end_date": stats["end_date"],
                "end_nav": stats["end_value"],
                "days": stats["days"],
                "data_points": stats["data_points"],
                "return_pct": stats["return_pct"],
                "cagr_pct": stats["cagr_pct"],
                "highest_nav": stats["high"],
                "lowest_nav": stats["low"],
                "range_note": stats["range_note"],
                "calculation": "return_pct = (end_nav / start_nav - 1) * 100, computed in Python",
            }
        return _ok(data)

    def compare_mutual_funds(self, scheme_codes: list[int], period: str | None = None,
                             start_date: str | None = None, end_date: str | None = None) -> dict:
        codes = list(dict.fromkeys(scheme_codes))  # unique, order kept
        if not 2 <= len(codes) <= 4:
            return _error("invalid_arguments", "Provide 2 to 4 different scheme codes.")
        if not period and not start_date:
            return _error("invalid_arguments", "Provide 'period' or 'start_date'.")

        loaded = []
        for code in codes:
            meta, series, error = self._load(code)
            if error:
                error["error"]["message"] = f"Scheme {code}: {error['error']['message']}"
                return error
            loaded.append((code, meta, series))

        latest_common = min(s[-1].date for _, _, s in loaded)
        start, end, error = self._resolve_range(period, start_date, end_date, latest_common)
        if error:
            return error

        # Common range: every fund must have data for the whole compared period.
        effective_start = max([start] + [s[0].date for _, _, s in loaded])
        effective_end = min([end] + [s[-1].date for _, _, s in loaded])
        if effective_start >= effective_end:
            return _error("insufficient_data", "The funds have no overlapping NAV history in the requested range.")

        ranges_differ = effective_start != start or effective_end != end
        funds = []
        for code, meta, series in loaded:
            try:
                stats = summarize_period(series, effective_start, effective_end)
            except ValueError as exc:
                return _error("insufficient_data", f"Scheme {code}: {exc}")
            funds.append({
                "scheme_code": code,
                "scheme_name": meta.get("scheme_name") or None,
                "history_available": {"first_date": series[0].date.isoformat(), "last_date": series[-1].date.isoformat()},
                "start_date": stats["start_date"],
                "start_nav": stats["start_value"],
                "end_date": stats["end_date"],
                "end_nav": stats["end_value"],
                "return_pct": stats["return_pct"],
                "cagr_pct": stats["cagr_pct"],
            })

        ranked = sorted(funds, key=lambda f: f["return_pct"], reverse=True)
        note = None
        if ranges_differ:
            note = (f"Requested {start.isoformat()} to {end.isoformat()}, but not every fund has data for the "
                    f"whole period. All funds are compared on the common range {effective_start.isoformat()} to "
                    f"{effective_end.isoformat()}.")
        return _ok({
            "requested_range": {"period": period, "start_date": start.isoformat(), "end_date": end.isoformat()},
            "common_range": {"start_date": effective_start.isoformat(), "end_date": effective_end.isoformat()},
            "ranges_differ": ranges_differ,
            "note": note,
            "funds": funds,
            "ranking_by_return": [f["scheme_code"] for f in ranked],
            "return_spread_pct_points": round(ranked[0]["return_pct"] - ranked[-1]["return_pct"], 2),
            "calculation": "return_pct = (end_nav / start_nav - 1) * 100 on the common range, computed in Python",
            "source": SOURCE,
        })
