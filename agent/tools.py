"""Tools InboxGuard can call. Pure Python, deterministic, no network.

Safety: no tool ever opens, visits or clicks a link. check_link only inspects the text.
Background for the rules below: docs/SMS_ANALYSIS.md.
"""

import json
import re
from pathlib import Path
from urllib.parse import urlparse

DATA = Path(__file__).resolve().parent.parent / "data"
REMINDERS_FILE = DATA / "reminders.json"

KNOWN_SENDERS = json.loads((DATA / "known_senders.json").read_text(encoding="utf-8"))

# Domains that legitimately belong to the known senders.
OFFICIAL_DOMAINS = sorted({d for s in KNOWN_SENDERS.values() for d in s["domains"]})
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy", "cutt.ly", "is.gd", "shorturl.at", "tiny.cc"}
RISKY_TLDS = (".xyz", ".top", ".click", ".info", ".online", ".site", ".live", ".icu", ".buzz", ".shop", ".vip")
FREE_EMAIL = {"gmail.com", "yahoo.com", "yahoo.in", "outlook.com", "hotmail.com", "rediffmail.com", "proton.me"}
DLT_HEADER = re.compile(r"^([A-Z]{2})-([A-Z0-9]{6})(?:-([SPTG]))?$")
DLT_KINDS = {"S": "service", "T": "transactional", "P": "promotional", "G": "government"}
DIGIT_SWAPS = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b"})


def _brand_words() -> set[str]:
    """Brand keywords plus distinctive words from official domains ('sbi', 'hdfcbank', 'netflix')."""
    words = {k.lower() for org in KNOWN_SENDERS.values() for k in org.get("keywords", [])}
    for d in OFFICIAL_DOMAINS:
        for part in d.split("."):
            if len(part) >= 4 and part not in {"gov", "com", "net", "org"}:
                words.add(part)
    return words


BRAND_WORDS = _brand_words()


def _imitated_brand(name: str) -> str | None:
    """Return the brand a name imitates, including digit swaps like netfl1x -> netflix."""
    plain = name.lower().translate(DIGIT_SWAPS)
    return next((w for w in sorted(BRAND_WORDS) if w in plain), None)


def check_link(url: str) -> dict:
    """Inspect a URL's text (never visits it) and report risk signals."""
    raw = url.strip().rstrip(".,)")
    if re.fullmatch(r"[+\d\s\-()]{8,}", raw):
        return {"url": raw, "verdict": "not_a_link", "signals": [],
                "error": "this is a phone number, not a link. Judge phone numbers from the message: "
                         "toll-free 1800/1860 numbers are normal for banks; 'call this mobile number' is a red flag."}
    # Browsers treat '\' as '/', and %-encoding, control or non-ASCII characters can make the host
    # a browser opens differ from the one we parse. Any of these is suspicious on its own.
    authority = re.split(r"[/\\?#]", raw.split("://", 1)[-1], maxsplit=1)[0]
    tricks = "\\" in raw or any(c in authority for c in "%@")
    normalised = raw.replace("\\", "/")
    parsed = urlparse(normalised if "://" in normalised else "http://" + normalised)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    signals = []
    if tricks or not authority.isascii() or any(ord(ch) < 33 for ch in authority) \
            or not re.fullmatch(r"[a-z0-9.\-]+", host or "-"):
        signals.append("address contains characters used to disguise the real website")
    official = next((d for d in OFFICIAL_DOMAINS if host == d or host.endswith("." + d)), None)

    if host in SHORTENERS:
        signals.append("link shortener hides the real destination")
    if host.endswith(RISKY_TLDS):
        signals.append(f"unusual domain ending (.{host.rsplit('.', 1)[-1]})")
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        signals.append("raw IP address instead of a domain")
    if host.startswith("xn--") or ".xn--" in host:
        signals.append("punycode domain (can disguise lookalike letters)")
    if path.endswith(".apk"):
        signals.append("downloads an Android app (.apk) from outside the Play Store")
    if not official:
        brand = _imitated_brand(host)
        if brand:
            signals.append(f"uses the name '{brand}' but is not that company's official domain")

    if signals:
        official = None  # never vouch for a link that also shows a disguise signal
    if official and not signals:
        verdict = "official"
    elif signals:
        verdict = "suspicious"
    else:
        verdict = "unknown"
    return {"url": raw, "host": host, "verdict": verdict, "official_domain": official, "signals": signals}


def check_sender(sender: str) -> dict:
    """Identify an SMS header, phone number or email address and look it up in the known-sender list."""
    s = sender.strip()
    info = {"sender": s, "known": False, "organisation": None, "sender_kind": None,
            "message_kind": None, "signals": []}

    if "@" in s:
        info["sender_kind"] = "email"
        m = re.fullmatch(r"([a-z0-9._%+\-]+)@([a-z0-9\-]+(?:\.[a-z0-9\-]+)+)", s.lower())
        if not m:
            info["signals"].append("malformed email address (extra '@', spaces, display name or odd characters)")
            return info
        address, domain = m.group(0), m.group(2)
        for name, org in KNOWN_SENDERS.items():
            if address in [e.lower() for e in org.get("emails", [])] or \
               any(domain == d or domain.endswith("." + d) for d in org["domains"]):
                return {**info, "known": True, "organisation": name, "note": org.get("note", "")}
        if domain in FREE_EMAIL:
            info["signals"].append("free email provider; companies email from their own domain")
        brand = _imitated_brand(domain)
        if brand:
            info["signals"].append(f"email domain imitates '{brand}' but is not its official domain")
        return info

    digits = re.sub(r"[\s\-()]", "", s)
    if re.fullmatch(r"\+?\d{8,15}", digits):
        if re.fullmatch(r"(\+?91)?[6-9]\d{9}", digits):
            info["sender_kind"] = "personal mobile number"
            info["signals"].append("sent from a personal mobile number; companies use registered DLT headers")
        elif digits.startswith("1800") or digits.startswith("1860"):
            info["sender_kind"] = "toll-free number"
        else:
            info["sender_kind"] = "international or unregistered number"
            info["signals"].append("international/unregistered number; Indian companies use registered DLT headers")
        return info

    m = DLT_HEADER.match(s.upper())
    header_id = m.group(2) if m else s.upper().split("-")[-1]
    info["sender_kind"] = "registered SMS header (DLT)" if m else "unrecognised header format"
    info["message_kind"] = DLT_KINDS.get(m.group(3)) if m and m.group(3) else None
    info["header_id"] = header_id
    for name, org in KNOWN_SENDERS.items():
        if header_id in [i.upper() for i in org.get("sms_ids", [])]:
            return {**info, "known": True, "organisation": name, "note": org.get("note", "")}
    brand = _imitated_brand(header_id)
    if brand:
        info["signals"].append(f"header '{header_id}' looks like '{brand}' but is not one of its registered IDs")
    return info


def add_reminder(title: str, due_date: str, amount: float | None = None) -> dict:
    """Save a reminder (bill or deadline) to data/reminders.json."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_date or ""):
        return {"ok": False, "error": "due_date must be YYYY-MM-DD"}
    if amount is not None and not isinstance(amount, (int, float)):
        return {"ok": False, "error": "amount must be a number or null"}
    reminders = json.loads(REMINDERS_FILE.read_text(encoding="utf-8")) if REMINDERS_FILE.exists() else []
    item = {"title": title, "due_date": due_date, "amount": amount}
    if item not in reminders:
        reminders.append(item)
        REMINDERS_FILE.write_text(json.dumps(reminders, indent=2), encoding="utf-8")
    return {"ok": True, "saved": item, "total_reminders": len(reminders)}


TOOLS = {
    "check_sender": (check_sender, "check_sender(sender: str) - identify the sender (DLT header with its S/T/P/G kind, mobile, international, email) and whether it is a known organisation's registered ID; returns signals"),
    "check_link": (check_link, "check_link(url: str) - inspect a link or website WITHOUT opening it; returns verdict official/suspicious/unknown + signals (shortener, lookalike, .apk, odd ending)"),
    "add_reminder": (add_reminder, "add_reminder(title: str, due_date: 'YYYY-MM-DD', amount: number|null) - save a bill/deadline reminder. Only for BILL or DEADLINE, never for SCAM or IGNORE."),
}


def run_tool(name: str, args: dict) -> dict:
    """Validate and execute a tool call coming from the model."""
    if name not in TOOLS:
        return {"error": f"unknown tool '{name}'. Available: {list(TOOLS)}"}
    if not isinstance(args, dict):
        return {"error": "args must be a JSON object"}
    fn = TOOLS[name][0]
    try:
        return fn(**args)
    except TypeError as exc:
        return {"error": f"bad arguments for {name}: {exc}"}
