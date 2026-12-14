"""The three tools and their argument checks. Several cases are regressions from the security reviews
(see DECISIONS.md): each disguised link below once came back 'unknown' or 'official'."""

import json

import pytest

from agent import tools
from agent.tools import add_reminder, check_link, check_sender, run_tool, validate_args


# ---- check_link -----------------------------------------------------------------------------------

@pytest.mark.parametrize("url", ["airtel.in/pay", "https://www.hdfcbank.com/login", "sbi.co.in"])
def test_official_links(url):
    assert check_link(url)["verdict"] == "official"


@pytest.mark.parametrize("url, signal", [
    ("bit.ly/sbi-kyc9", "shortener"),
    ("sbi-rewardz.top/claim", "unusual domain ending"),
    ("http://192.168.4.20/login", "raw IP"),
    ("hdfc-secure-login.com", "uses the name"),
    ("netfl1x-billing.com", "uses the name"),
    ("xn--sbi-xyz.com", "punycode"),
    ("example.com/update.apk", ".apk"),
    ("wa.me/919876543210", "WhatsApp"),
])
def test_suspicious_links(url, signal):
    result = check_link(url)
    assert result["verdict"] == "suspicious"
    assert any(signal in s for s in result["signals"]), result["signals"]


@pytest.mark.parametrize("url", [
    "airtel。in/pay",                          # U+3002 look-alike dot: browsers read it as '.'
    "https://airtel.in@evil.top/pay",          # '@' trick: the real host is evil.top
    "https://airtel.in\\@evil.top",            # backslash trick
    "evil.top/?go=https://airtel.in",          # '://' inside the query is not the scheme
    "https://hdfcbank.com.evil.top/login",     # brand as a subdomain of another site
])
def test_disguised_links_are_never_safe(url):
    assert check_link(url)["verdict"] == "suspicious"


def test_official_host_with_embedded_redirect_is_not_vouched_for():
    result = check_link("https://airtel.in/redirect?to=https://evil.top")
    assert result["verdict"] == "suspicious"
    assert result["official_domain"] is None


def test_www_in_host_is_not_a_redirect_signal():  # regression: false alarm from the first fix
    assert check_link("www.hdfcbank.com")["verdict"] == "official"


@pytest.mark.parametrize("text", ["1800 266 2233", "+91 98765 43210", "Rs.899", "15.12.2026", "hello"])
def test_non_links(text):
    assert check_link(text)["verdict"] == "not_a_link"


# ---- check_sender ---------------------------------------------------------------------------------

def test_known_dlt_header():
    result = check_sender("VM-AIRBIL-S")
    assert result["known"] and result["organisation"] == "Airtel"
    assert result["message_kind"] == "service"


def test_brand_imitating_header():
    result = check_sender("VM-SBIKYC")
    assert not result["known"]
    assert any("looks like 'sbi'" in s for s in result["signals"])


def test_display_name_imitating_brand_on_free_email():
    result = check_sender('"SBI" <sbi.alerts2026@gmail.com>')
    assert not result["known"]
    assert any("display name" in s for s in result["signals"])
    assert any("free email" in s for s in result["signals"])


def test_known_email_with_display_name():
    assert check_sender("State Bank of India <alerts@sbi.co.in>")["organisation"] == "SBI"


def test_personal_mobile_sender():
    assert check_sender("+91 98765 43210")["sender_kind"] == "personal mobile number"


# ---- add_reminder ---------------------------------------------------------------------------------

def test_add_reminder_saves_and_dedupes():
    first = add_reminder("Airtel bill", "2026-12-15", 899)
    second = add_reminder("Airtel bill", "2026-12-15", 899)
    assert first["ok"] and second["ok"]
    assert second["total_reminders"] == 1
    assert tools.REMINDERS_FILE.exists()


def test_add_reminder_rejects_day_first_date():
    result = add_reminder("Airtel bill", "15-12-2026", 899)
    assert not result["ok"] and "YYYY-MM-DD" in result["error"]


def test_add_reminder_without_date():
    assert "pay soon" in add_reminder("Pay electricity bill")["note"]


# ---- argument schemas and run_tool ----------------------------------------------------------------

@pytest.mark.parametrize("name, args, expected", [
    ("check_link", {}, "missing required"),
    ("check_link", {"url": ""}, "empty"),
    ("check_link", {"url": 5}, "must be a string"),
    ("check_link", {"url": "a.com", "x": 1}, "unknown argument"),
    ("check_link", {"url": "a" * 2049}, "too long"),
    ("add_reminder", {"title": "t", "amount": True}, "must be a number"),
    ("check_sender", "VM-AIRBIL", "JSON object"),
])
def test_validate_args(name, args, expected):
    assert expected in validate_args(name, args)


def test_run_tool_unknown_tool():
    assert "unknown tool" in run_tool("send_money", {})["error"]


def test_run_tool_bad_args_are_not_unavailable():
    result = run_tool("check_link", {"url": 5})
    assert not result["ok"] and "hint" in result and not result.get("unavailable")


@pytest.mark.parametrize("fault", ["crash", "empty", "malformed"])
def test_broken_tool_is_marked_unavailable(monkeypatch, fault):
    monkeypatch.setenv("INBOXGUARD_FAULT", f"check_link={fault}")
    result = run_tool("check_link", {"url": "airtel.in"})
    assert result["unavailable"] is True and not result["ok"]


def test_strange_values_are_turned_into_text(monkeypatch):
    # The tool answered, but with values JSON can't hold (a date, bytes, a set): keep the answer,
    # turn the odd values into text, so the rest of the agent never sees them.
    monkeypatch.setenv("INBOXGUARD_FAULT", "check_link=nonjson")
    result = run_tool("check_link", {"url": "airtel.in/pay"})
    json.dumps(result)  # must not raise
    assert result["verdict"] == "official" and not result.get("unavailable")
    assert isinstance(result["checked_at"], str) and isinstance(result["raw"], str)


def _circular() -> dict:
    result: dict = {"verdict": "official"}
    result["self"] = result
    return result


@pytest.mark.parametrize("make_bad", [lambda: {("a", "b"): 1}, _circular])
def test_unreadable_result_is_marked_unavailable(monkeypatch, make_bad):
    bad = make_bad()
    monkeypatch.setitem(tools.TOOLS, "check_link", (lambda **_: bad, tools.TOOLS["check_link"][1]))
    result = run_tool("check_link", {"url": "airtel.in"})
    assert result["unavailable"] is True and "could not be read" in result["error"]


def test_slow_tool_times_out(monkeypatch):
    monkeypatch.setattr(tools, "TOOL_TIME_LIMIT_S", 0.2)
    monkeypatch.setenv("INBOXGUARD_FAULT", "check_link=slow")
    result = run_tool("check_link", {"url": "airtel.in"})
    assert result["unavailable"] and "timed out" in result["error"]


def test_disabled_tool_is_unknown(monkeypatch):
    monkeypatch.setenv("INBOXGUARD_DISABLE", "check_link")
    assert "unknown tool" in run_tool("check_link", {"url": "airtel.in"})["error"]
