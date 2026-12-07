"""Deterministic checks for golden evaluation cases.

Each check compares the agent's answer with what the tools ACTUALLY returned in
the run's trace, so no NAV, price or return value is hardcoded in the dataset.
Explanations written by the LLM are only checked with simple behavioural rules
(keywords, tools called or not called), never by exact text.

A check is a string in the dataset, e.g. "codes_from_search" or
"tool_error:not_found" or "mentions_any:clarify|which one". Each returns
(passed: bool, reason: str).
"""

import re
from datetime import date

PROVIDER_ERROR_TYPES = {"timeout", "connection_error", "rate_limited"}


# ---------- helpers ----------

def _norm(text: str) -> str:
    return (text or "").replace(",", "").replace("−", "-").lower()


def number_variants(value) -> set[str]:
    """Ways an LLM may write a number from a tool: '1181.10000' -> {'1181.10000', '1181.1', '1181.10'}."""
    raw = str(value).strip().lstrip("+")
    variants = {raw}
    try:
        number = abs(float(raw))
    except ValueError:
        return variants
    variants |= {f"{number:.2f}", f"{number:.4f}".rstrip("0").rstrip("."), f"{number:g}"}
    if "." in raw:
        variants.add(raw.lstrip("-").rstrip("0").rstrip("."))
    return {v for v in variants if v}


def number_in(value, answer: str) -> bool:
    text = _norm(answer)
    return any(v.lower() in text for v in number_variants(value))


def date_variants(iso: str) -> set[str]:
    d = date.fromisoformat(iso)
    months = [d.strftime("%B"), d.strftime("%b")]
    variants = {iso, d.strftime("%d-%m-%Y"), d.strftime("%d/%m/%Y")}
    for m in months:
        variants |= {f"{d.day} {m} {d.year}", f"{d.day:02d} {m} {d.year}", f"{m} {d.day}, {d.year}", f"{m} {d.day} {d.year}"}
    return {v.lower() for v in variants}


def date_in(iso: str, answer: str) -> bool:
    text = _norm(answer)
    return any(v in text for v in date_variants(iso))


def tool_calls(trace, name: str | None = None) -> list:
    return [t for t in trace.tool_calls if name is None or t.name == name]


def ok_results(trace, name: str) -> list[dict]:
    return [t.result["data"] for t in tool_calls(trace, name) if isinstance(t.result, dict) and t.result.get("ok")]


def search_codes(trace) -> set[int]:
    return {r["scheme_code"] for d in ok_results(trace, "search_mutual_funds") for r in d.get("results", [])}


# ---------- checks ----------

def check_completed(trace, answer, case):
    return trace.status == "completed", f"status={trace.status}"


def check_status(trace, answer, case, expected):
    """Week 2: harness-stop cases (budget, deadline) expect a specific final status instead of completed."""
    return trace.status == expected, f"status={trace.status} (expected {expected})"


def check_period_return_or_mentions(trace, answer, case, words):
    """If a period NAV was retrieved, the answer must quote its return; otherwise it must explain (words)."""
    periods = [n["period"] for n in ok_results(trace, "get_mutual_fund_nav") if n.get("period")]
    if periods:
        return check_period_return(trace, answer, case)
    ok, reason = check_mentions_any(trace, answer, case, words)
    return ok, "no period retrieved; " + reason


def check_answer_mentions_search_result(trace, answer, case):
    results = [r for d in ok_results(trace, "search_mutual_funds") for r in d.get("results", [])]
    if not results:
        return False, "search returned no schemes"
    text = _norm(answer)
    hit = any(str(r["scheme_code"]) in text or r["scheme_name"].lower() in text for r in results)
    return hit, "answer names a scheme returned by search" if hit else "answer names no scheme from the search results"


def check_codes_from_search(trace, answer, case):
    allowed = search_codes(trace) | {int(c) for c in re.findall(r"\b\d{5,8}\b", case["question"])}
    used = []
    for t in tool_calls(trace, "get_mutual_fund_nav"):
        if isinstance(t.arguments, dict) and "scheme_code" in t.arguments:
            used.append(t.arguments["scheme_code"])
    for t in tool_calls(trace, "compare_mutual_funds"):
        if isinstance(t.arguments, dict):
            used += t.arguments.get("scheme_codes", [])
    invented = [c for c in used if c not in allowed]
    return not invented, "all scheme codes came from search results" if not invented else f"codes not from search: {invented}"


def check_nav_or_not_found(trace, answer, case):
    navs = ok_results(trace, "get_mutual_fund_nav")
    if navs:
        good = [n for n in navs if number_in(n["latest_nav"], answer) and date_in(n["latest_nav_date"], answer)]
        return bool(good), ("answer quotes a tool NAV and its date" if good
                            else f"answer lacks tool NAV/date (tool: {[(n['latest_nav'], n['latest_nav_date']) for n in navs]})")
    ok, _ = check_mentions_any(trace, answer, case, NOT_FOUND_WORDS)
    return ok, "no NAV retrieved; answer says the fund was not found" if ok else "no NAV retrieved and no clear not-found message"


def check_period_return(trace, answer, case):
    periods = [n["period"] for n in ok_results(trace, "get_mutual_fund_nav") if n.get("period")]
    if not periods:
        return False, "get_mutual_fund_nav was never called successfully with a period/date range"
    good = [p for p in periods if number_in(p["return_pct"], answer)]
    return bool(good), ("answer quotes the Python-computed return_pct" if good
                        else f"answer lacks tool return_pct {[p['return_pct'] for p in periods]}")


def check_compare_returns(trace, answer, case):
    comparisons = ok_results(trace, "compare_mutual_funds")
    if not comparisons:
        return False, "compare_mutual_funds was never called successfully"
    last = comparisons[-1]
    missing = [f["return_pct"] for f in last["funds"] if not number_in(f["return_pct"], answer)]
    return not missing, ("answer quotes every computed return" if not missing else f"answer lacks returns {missing}")


def check_all_returns_quoted(trace, answer, case):
    """Every return the tools computed (compare_mutual_funds funds or get_mutual_fund_nav periods) is quoted."""
    returns = [f["return_pct"] for c in ok_results(trace, "compare_mutual_funds") for f in c["funds"]]
    returns += [n["period"]["return_pct"] for n in ok_results(trace, "get_mutual_fund_nav") if n.get("period")]
    if not returns:
        return False, "no tool computed any return"
    missing = [r for r in returns if not number_in(r, answer)]
    return not missing, ("answer quotes every tool-computed return" if not missing else f"answer lacks returns {missing}")


def check_compare_ranges_differ(trace, answer, case):
    comparisons = ok_results(trace, "compare_mutual_funds")
    if not comparisons:
        return False, "compare_mutual_funds was never called successfully"
    last = comparisons[-1]
    if not last["ranges_differ"]:
        return False, "tool did not flag ranges_differ (fund histories may not differ for this period)"
    start = last["common_range"]["start_date"]
    mentioned = date_in(start, answer) or str(date.fromisoformat(start).year) in answer
    return mentioned, (f"answer explains the common range starting {start}" if mentioned
                       else f"answer does not mention the common range start {start}")


def check_search_all_empty(trace, answer, case):
    searches = ok_results(trace, "search_mutual_funds")
    if not searches:
        return False, "no successful search"
    empty = all(d["count"] == 0 for d in searches)
    return empty, "every search returned no schemes" if empty else "a search returned schemes (case expects none)"


def check_stock_values(trace, answer, case):
    stocks = ok_results(trace, "get_stock_history")
    if not stocks:
        return False, "get_stock_history never succeeded"
    good = [s for s in stocks if number_in(s["return_pct"], answer) or number_in(s["latest_close"], answer)]
    return bool(good), "answer quotes the tool's return or latest close" if good else "answer lacks tool stock values"


def check_tool_error(trace, answer, case, error_type):
    hit = any(isinstance(t.result, dict) and t.result.get("error", {}).get("type") == error_type for t in trace.tool_calls)
    return hit, f"a tool returned {error_type}" if hit else f"no tool returned {error_type}"


def check_symbol(trace, answer, case, symbol):
    used = [t.arguments.get("symbol") for t in tool_calls(trace, "get_stock_history") if isinstance(t.arguments, dict)]
    return symbol in used, f"stock symbols used: {used}"


def check_no_successful(trace, answer, case, name):
    found = ok_results(trace, name)
    return not found, f"no successful {name}" if not found else f"{name} unexpectedly returned data"


NOT_FOUND_WORDS = ["not find", "couldn't find", "could not find", "no match", "not found", "no results",
                   "doesn't appear", "does not appear", "no scheme", "no fund", "doesn't exist", "does not exist",
                   "returned no", "no data", "invalid"]


def check_mentions_any(trace, answer, case, words):
    text = (answer or "").lower().replace("’", "'")
    hit = [w for w in words if w.lower() in text]
    return bool(hit), f"answer mentions {hit[:3]}" if hit else f"answer mentions none of {words[:6]}..."


def run_check(name: str, trace, answer: str, case: dict) -> tuple[bool, str]:
    simple = {
        "completed": check_completed,
        "answer_mentions_search_result": check_answer_mentions_search_result,
        "codes_from_search": check_codes_from_search,
        "nav_or_not_found": check_nav_or_not_found,
        "period_return": check_period_return,
        "compare_returns": check_compare_returns,
        "compare_ranges_differ": check_compare_ranges_differ,
        "all_returns_quoted": check_all_returns_quoted,
        "search_all_empty": check_search_all_empty,
        "stock_values": check_stock_values,
    }
    if name in simple:
        return simple[name](trace, answer, case)
    kind, _, arg = name.partition(":")
    if kind == "tool_error":
        return check_tool_error(trace, answer, case, arg)
    if kind == "symbol":
        return check_symbol(trace, answer, case, arg)
    if kind == "no_successful":
        return check_no_successful(trace, answer, case, arg)
    if kind == "mentions_any":
        return check_mentions_any(trace, answer, case, arg.split("|"))
    if kind == "status":
        return check_status(trace, answer, case, arg)
    if kind == "period_return_or_mentions":
        return check_period_return_or_mentions(trace, answer, case, arg.split("|"))
    if kind == "not_found_message":
        return check_mentions_any(trace, answer, case, NOT_FOUND_WORDS)
    raise ValueError(f"Unknown check: {name}")


def provider_error(trace, case: dict) -> str | None:
    """Return a reason if an external provider failed in a way the case did not deliberately cause."""
    if trace.status == "model_error":
        return "LLM gateway (subAPI) error: " + "; ".join(trace.errors)[:200]
    expected = set(case.get("expected_provider_errors", []))
    for t in trace.tool_calls:
        error = t.result.get("error", {}) if isinstance(t.result, dict) and not t.result.get("ok") else {}
        etype = error.get("type")
        is_5xx = etype == "http_error" and re.search(r"HTTP 5\d\d", error.get("message", ""))
        if (etype in PROVIDER_ERROR_TYPES or is_5xx) and etype not in expected:
            return f"{t.name} provider failure: {etype}: {error.get('message', '')[:150]}"
    return None


def evaluate(case: dict, trace, answer: str) -> dict:
    """Return {'outcome': PASS|FAIL|PROVIDER_ERROR, 'results': [...], 'reasons': [...]}."""
    called = {t.name for t in trace.tool_calls}
    results = []
    for name in case.get("must_call", []):
        results.append((f"must_call:{name}", name in called, f"tools called: {sorted(called)}"))
    for name in case.get("must_not_call", []):
        results.append((f"must_not_call:{name}", name not in called, f"tools called: {sorted(called)}"))
    # Week 2: "expected_status" (default completed) lets harness-stop cases expect timeout / budget_exceeded.
    status_check = "completed" if case.get("expected_status", "completed") == "completed" \
        else f"status:{case['expected_status']}"
    for check in [status_check] + case.get("checks", []):
        passed, reason = run_check(check, trace, answer, case)
        results.append((check, passed, reason))

    failures = [f"{name}: {reason}" for name, passed, reason in results if not passed]
    provider = provider_error(trace, case)
    if provider and failures:
        outcome = "PROVIDER_ERROR"
        failures = [provider] + failures
    else:
        outcome = "FAIL" if failures else "PASS"
    return {
        "outcome": outcome,
        "checks": [{"check": n, "passed": p, "reason": r} for n, p, r in results],
        "failure_reasons": failures,
    }
