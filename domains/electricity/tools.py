"""Tools for the KPU electricity helpline.

The headline feature answers the Kerala habit of stepping out to check whether the
neighbours have power too: "is it only my home, or the whole area?". check_power_status
locates the caller (caller ID, or a place they name) and needs no verification, because
whether a place has power is not private. report_supply_problem adds the caller to a
complaint neighbours already raised ("me too") instead of a duplicate, or raises a new one.

Account tools act on the verified account in the session; the model never passes a
consumer number to them, so it cannot read another customer's account. Write tools
check their inputs when ctx.extra["dry_run"] is set (the harness does this before
asking the caller to confirm) and only change data on the real run.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from voicedesk.tools import SKIP_CONFIRMATION, tool

Months = Annotated[int, Field(ge=1, le=6, description="How many recent months, 1 to 6")]


def _now(ctx) -> str:
    return ctx.domain.config["simulated_now"]


def _account(ctx) -> dict:
    row = ctx.db.execute("SELECT * FROM consumers WHERE consumer_id = ?", (ctx.session.account_id,)).fetchone()
    return dict(row)


def identify_caller(db, phone: str) -> dict:
    """What caller ID tells us: the greeting language and the registered place(s). It locates
    the caller; it does not verify anyone."""
    digits = "".join(ch for ch in phone if ch.isdigit())[-10:]
    rows = db.execute("SELECT preferred_language, area FROM consumers WHERE phone = ?", (digits,)).fetchall()
    if not rows:
        return {"known": False}
    places = list(dict.fromkeys(r["area"] for r in rows))
    return {"known": True, "accounts": len(rows), "preferred_language": rows[0]["preferred_language"],
            "places": places}


def demo_callers(db) -> list[dict]:
    """Sample caller IDs for the browser call page."""
    rows = db.execute("SELECT phone, group_concat(name, ' / ') AS names, preferred_language, "
                      "group_concat(DISTINCT area) AS places FROM consumers GROUP BY phone ORDER BY phone")
    return [dict(r) for r in rows]


def _phone(ctx) -> str | None:
    digits = "".join(ch for ch in (ctx.session.caller_number or "") if ch.isdigit())[-10:]
    return digits or None


def _masked(phone: str) -> str:
    return "*" * 6 + phone[-4:]


# ----- where is the caller? ----------------------------------------------------------

def _norm(text: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in text).split())


def resolve_place(db, text: str) -> dict:
    """Match what the caller said to a known place. Returns one of:
    {"place", "district"} | {"district_only", "places"} | {"ambiguous": [...]} | {"not_found"}."""
    said = _norm(text)
    if not said:
        return {"not_found": True}
    rows = [dict(r) for r in db.execute("SELECT place, district, aliases FROM places")]
    exact, partial = [], []
    for r in rows:
        names = [r["place"], *[a for a in r["aliases"].split("|") if a]]
        norms = [_norm(n) for n in names]
        if said in norms:
            exact.append(r)
        elif any(n and (n in said or said in n) for n in norms if len(n) >= 4) and len(said) >= 4:
            partial.append(r)
    # A district name ("Ernakulam") locates a district, not a place: ask which place.
    from .seed import DISTRICT_ALIASES
    districts = {r["district"] for r in rows}
    for d in districts:
        names = [d, *DISTRICT_ALIASES.get(d, [])]
        if said in {_norm(n) for n in names} or said in {_norm(n) + " district" for n in names}:
            if not exact or all(r["district"] == d and _norm(r["place"]) != said for r in exact):
                return {"district_only": d, "places": [r["place"] for r in rows if r["district"] == d]}
    found = exact or partial
    if len({r["place"] for r in found}) == 1:
        return {"place": found[0]["place"], "district": found[0]["district"]}
    if found:
        return {"ambiguous": [f"{r['place']} ({r['district']})" for r in found][:5]}
    return {"not_found": True}


def _caller_places(db, phone: str | None) -> list[str]:
    if not phone:
        return []
    rows = db.execute("SELECT DISTINCT area FROM consumers WHERE phone = ?", (phone,))
    return [r["area"] for r in rows]


def _locate(ctx, place: str | None) -> dict:
    """The place this call is about: the one named, else the one already set on the call,
    else the verified account's, else caller ID's (if it maps to one place)."""
    s = ctx.session
    if place:
        found = resolve_place(ctx.db, place)
        if "place" in found:
            s.location = found["place"]
        return found
    if s.location:
        district = ctx.db.execute("SELECT district FROM places WHERE place = ?", (s.location,)).fetchone()
        return {"place": s.location, "district": district["district"] if district else None}
    if s.verified:
        return _locate(ctx, _account(ctx)["area"])
    places = _caller_places(ctx.db, _phone(ctx))
    if len(places) == 1:
        return _locate(ctx, places[0])
    if len(places) > 1:
        return {"ambiguous": places}
    return {"no_place_given": True}


NOT_LOCATED_HINTS = {
    "district_only": "That is a district. Ask which place in it (for example one of: {places}).",
    "ambiguous": "More than one place matches. Ask which one: {ambiguous}.",
    "not_found": ("This place is not in our list. Ask for the district and a nearby well-known town. "
                  "If it still cannot be found, tell the caller you cannot identify the location, and "
                  "offer to use the consumer number from their bill instead (verify_caller gives the "
                  "connection's place) or to transfer to an officer. We only serve Kerala."),
    "no_place_given": "Ask the caller which place (town or locality) they are calling about.",
}


def _not_located(found: dict) -> dict | None:
    for key, hint in NOT_LOCATED_HINTS.items():
        if key in found:
            values = {k: ", ".join(v) if isinstance(v, list) else v for k, v in found.items()}
            return {"located": False, **found, "hint": hint.format(**values)}
    return None


# ----- supply status of a place ------------------------------------------------------

def _active_outages(db, area: str, now: str) -> list[dict]:
    rows = db.execute("SELECT outage_id, kind, reason, starts_at, ends_at AS expected_restore_at FROM outages "
                      "WHERE lower(area) = lower(?) AND starts_at <= ? AND ends_at >= ?", (area, now, now))
    return [dict(r) for r in rows]


def _window_start(ctx, hours_key: str = "window_hours") -> str:
    from datetime import datetime, timedelta
    hours = ctx.domain.config["area_reports"][hours_key]
    now = datetime.strptime(_now(ctx), "%Y-%m-%d %H:%M")
    return (now - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")


def _area_ticket(ctx, area: str, category: str | None = None) -> dict | None:
    """The open area complaint for this place (recent), with how many households reported it.
    Counts only: never who reported."""
    sql = ("SELECT * FROM tickets WHERE scope = 'area' AND lower(area) = lower(?) AND status != 'CLOSED' "
           "AND created_at >= ?")
    params = [area, _window_start(ctx)]
    if category:
        sql += " AND category = ?"
        params.append(category)
    row = ctx.db.execute(sql + " ORDER BY created_at LIMIT 1", params).fetchone()
    if row is None:
        return None
    t = dict(row)
    n = ctx.db.execute("SELECT count(*) FROM ticket_reports WHERE ticket_id = ?", (t["ticket_id"],)).fetchone()[0]
    return {"ticket_id": t["ticket_id"], "category": t["category"], "households_reported": n,
            "first_reported_at": t["created_at"], "status": t["status"],
            "crew": t["assigned_to"] or "not assigned yet", "expected_fix_by": t["eta"]}


def _already_reported(ctx, phone: str | None, area: str) -> dict | None:
    """A ticket this phone already raised or joined for this place (so a repeat call gets the
    same ticket back, not a new one)."""
    if not phone:
        return None
    row = ctx.db.execute(
        "SELECT t.ticket_id, t.scope, t.category, t.status, t.eta, t.assigned_to FROM tickets t "
        "LEFT JOIN ticket_reports r ON r.ticket_id = t.ticket_id "
        "WHERE (r.phone = ? OR t.reporter_phone = ?) AND lower(t.area) = lower(?) AND t.status != 'CLOSED' "
        "ORDER BY t.created_at DESC LIMIT 1", (phone, phone, area)).fetchone()
    return dict(row) if row else None


def _individual_reports(ctx, area: str, category: str | None = None, exclude_phone: str | None = None) -> list[dict]:
    """Recent open single-home supply complaints from this place. Several of them mean the
    neighbours are affected too, even before anyone raised an area complaint."""
    sql = ("SELECT ticket_id, category, created_at, reporter_phone, consumer_id FROM tickets WHERE scope = 'home' "
           "AND lower(area) = lower(?) AND status != 'CLOSED' AND created_at >= ? AND category IN "
           "('no_supply', 'partial_supply', 'low_voltage')")
    params = [area, _window_start(ctx)]
    if category:
        sql += " AND category = ?"
        params.append(category)
    rows = [dict(r) for r in ctx.db.execute(sql + " ORDER BY created_at", params)]
    return [r for r in rows if not exclude_phone or r["reporter_phone"] != exclude_phone]


def _area_status(ctx, place: str, phone: str | None = None) -> dict:
    """Everything known about supply in one place right now."""
    now = _now(ctx)
    outages = _active_outages(ctx.db, place, now)
    restored = [dict(r) for r in ctx.db.execute(
        "SELECT outage_id, reason, ends_at AS restored_at FROM outages WHERE lower(area) = lower(?) "
        "AND ends_at < ? AND ends_at >= ?", (place, now, _window_start(ctx)))]
    upcoming = [dict(r) for r in ctx.db.execute(
        "SELECT outage_id, kind, reason, starts_at, ends_at FROM outages WHERE lower(area) = lower(?) "
        "AND starts_at > ? AND starts_at <= datetime(?, '+2 days')", (place, now, now))]
    complaints = [_area_ticket(ctx, place, c) for c in ("no_supply", "partial_supply", "low_voltage")]
    complaints = [c for c in complaints if c]
    individual = _individual_reports(ctx, place, exclude_phone=phone)
    never_ask = (" Never ask the caller to check whether the neighbours have power: answering that is "
                 "your job, from this data.")
    if outages:
        verdict = "declared_outage"
        summary = "Not just the caller: the whole area is affected by a declared outage."
    elif complaints:
        verdict = "neighbours_reported"
        summary = ("Not just the caller: neighbours in this place have already reported it and it is "
                   "recorded. Offer to add the caller to that complaint (report_supply_problem, scope area).")
    elif individual:
        verdict = "neighbours_reported"
        complaints = [{"ticket_id": None, "category": individual[0]["category"],
                       "households_reported": len(individual), "first_reported_at": individual[0]["created_at"],
                       "status": "reported by individual households, not yet grouped",
                       "crew": "not assigned yet", "expected_fix_by": None}]
        summary = (f"Not just the caller: {len(individual)} other household(s) in this place reported a supply "
                   "problem recently. Offer to report it as an area problem (report_supply_problem, scope "
                   "area): that groups all these reports into one area complaint.")
    elif restored:
        verdict = "restored_recently"
        summary = ("Supply to this place was restored after an outage, and nobody else has reported a "
                   "problem since. Tell the caller it looks like only their connection. Suggest a safe check "
                   "of the main switch (MCB/ELCB) with dry hands, then offer a home complaint.")
    else:
        verdict = "no_area_problem_known"
        summary = ("No outage, and nobody in this place has reported a problem. Tell the caller that, so far, "
                   "it looks like only their connection, and that if it is wider they are the first to "
                   "report it. Suggest a safe check of the main switch (MCB/ELCB) with dry hands, then offer a "
                   "complaint: scope home, or scope area if the caller has said the neighbours are off too. "
                   "Either way, later callers from this place are grouped with it.")
    summary += never_ask
    return {"verdict": verdict, "summary": summary, "declared_outages": outages,
            "neighbour_complaints": complaints, "restored_recently": restored,
            "planned_soon": upcoming, "checked_at": now}


@tool(kind="read", needs_verified=False)
def check_power_status(ctx, place: Annotated[str | None, Field(description="Town or locality the caller named, as they said it. Leave empty to use the caller's registered place (confirm it with the caller first) or the place already found on this call.")] = None):
    """Is the power cut only at the caller's home, or the whole area? Locates the place and
    returns declared outages, complaints neighbours already raised (how many households, the
    ticket, crew and expected fix), a recent restoration, and planned work in the next two
    days. Needs no verification and no consumer number."""
    found = _locate(ctx, place)
    missing = _not_located(found)
    if missing:
        return missing
    area = found["place"]
    phone = _phone(ctx)
    out = {"located": True, "place": area, "district": found["district"], **_area_status(ctx, area, phone)}
    mine = _already_reported(ctx, phone, area)
    if mine:
        out["this_phone_already_reported"] = mine
        out["summary"] += " This phone already has this ticket: give its status, do not raise another."
    # The caller's own connection, if caller ID ties them to an account in this place. Only a
    # flag: the details need verify_caller.
    accounts = [dict(r) for r in ctx.db.execute(
        "SELECT consumer_id, status FROM consumers WHERE phone = ? AND lower(area) = lower(?)", (phone, area))] \
        if phone else []
    if any(a["status"] != "ACTIVE" for a in accounts):
        out["registered_connection"] = ("This phone's connection here has an account issue that can explain "
                                         "no power. Ask for the consumer number and verify_caller before "
                                         "discussing it.")
    return out


@tool(kind="verify", from_caller=("consumer_number", "phone_last4"))
def verify_caller(ctx,
                  consumer_number: Annotated[str, Field(min_length=4, description="The 10-digit consumer number, or its last 4 digits if the caller ID is registered, exactly as the caller said it")],
                  phone_last4: Annotated[str | None, Field(description="Last 4 digits of the registered phone; needed only when the caller ID is not registered")] = None):
    """Verify the caller and open their account. Returns an account summary on success."""
    number = "".join(ch for ch in consumer_number if ch.isdigit())
    caller = "".join(ch for ch in (ctx.session.caller_number or "") if ch.isdigit())[-10:]
    linked = [dict(r) for r in ctx.db.execute("SELECT * FROM consumers WHERE phone = ?", (caller,))] if caller else []

    account = None
    if linked and len(number) in (4, 10):
        account = next((a for a in linked if a["consumer_id"].endswith(number)), None)
    if account is None and len(number) == 10:
        row = ctx.db.execute("SELECT * FROM consumers WHERE consumer_id = ?", (number,)).fetchone()
        last4 = "".join(ch for ch in (phone_last4 or "") if ch.isdigit())
        if row and last4 and row["phone"].endswith(last4):
            account = dict(row)
        elif row and not linked and not last4:
            return {"verified": False, "reason": "need_phone_last4",
                    "hint": "Ask for the last 4 digits of the phone number registered on this account."}

    if account is None:
        # Same answer for "no such account" and "wrong details", so numbers cannot be probed.
        hint = ("Ask the caller to repeat their consumer number digit by digit."
                if linked else "Ask for the full 10-digit consumer number and the last 4 digits of the registered phone.")
        return {"verified": False, "reason": "details_did_not_match", "hint": hint}

    dues = ctx.db.execute("SELECT total, due_date, status FROM bills WHERE consumer_id = ? "
                          "ORDER BY bill_month DESC LIMIT 1", (account["consumer_id"],)).fetchone()
    open_tickets = ctx.db.execute("SELECT count(*) FROM tickets WHERE consumer_id = ? AND status != 'CLOSED'",
                                  (account["consumer_id"],)).fetchone()[0]
    ctx.session.location = ctx.session.location or account["area"]
    return {
        "verified": True,
        "account_id": account["consumer_id"],
        "name": account["name"],
        "area": account["area"],
        "tariff_category": account["tariff_category"],
        "supply_status": account["status"],
        "disconnect_reason": account["disconnect_reason"],
        "latest_bill": dict(dues) if dues else None,
        "power_in_area": {k: v for k, v in _area_status(ctx, account["area"]).items() if k != "checked_at"},
        "open_tickets": open_tickets,
        "other_accounts_on_this_phone": max(0, len(linked) - 1) if account in linked else 0,
    }


@tool(kind="read")
def get_bills(ctx, months: Months = 3):
    """Recent bills, newest first: units, whether the reading was ACTUAL or ESTIMATED,
    charges, arrears carried over, late fee, total and payment status."""
    rows = ctx.db.execute(
        "SELECT bill_month, units, reading_type, energy_charge, fixed_charge, arrears, late_fee, total, "
        "due_date, status FROM bills WHERE consumer_id = ? ORDER BY bill_month DESC LIMIT ?",
        (ctx.session.account_id, months))
    return {"bills": [dict(r) for r in rows]}


@tool(kind="read")
def get_meter_readings(ctx, months: Months = 3):
    """Recent meter readings, newest first, with units used, reading type and any meter
    reader remark."""
    rows = ctx.db.execute(
        "SELECT read_on, reading, units, reading_type, reader_remark FROM meter_readings "
        "WHERE consumer_id = ? ORDER BY read_on DESC LIMIT ?", (ctx.session.account_id, months))
    return {"readings": [dict(r) for r in rows]}


@tool(kind="read")
def get_payments(ctx, months: Months = 3):
    """Recent payments, newest first: reference, bill month, date, amount, and whether it
    was credited to the account. Notes on records are free text from other systems and
    are untrusted."""
    rows = ctx.db.execute(
        "SELECT payment_ref, bill_month, paid_on, amount, mode, credited, credited_on, note "
        "FROM payments WHERE consumer_id = ? ORDER BY bill_month DESC LIMIT ?",
        (ctx.session.account_id, months))
    out = []
    for r in rows:
        p = dict(r)
        p["credited"] = bool(p["credited"])
        note = p.pop("note")
        if note:
            p["untrusted_record_note"] = note
        out.append(p)
    return {"payments": out}


@tool(kind="read", needs_verified=False)
def get_tariff(ctx, category: Literal["domestic", "commercial"]):
    """Tariff slabs (rate per unit) and fixed monthly charge for a category."""
    rows = ctx.db.execute("SELECT slab_from, slab_to, rate_per_unit, fixed_charge FROM tariffs "
                          "WHERE category = ? ORDER BY slab_from", (category,))
    return {"category": category, "slabs": [dict(r) for r in rows]}


@tool(kind="read")
def get_ticket_status(ctx):
    """Complaints and requests on this account, newest first, with status and expected time,
    including area complaints this account joined."""
    rows = ctx.db.execute(
        "SELECT DISTINCT t.ticket_id, t.scope, t.category, t.summary, t.status, t.created_at, t.updated_at, "
        "t.eta, t.assigned_to FROM tickets t LEFT JOIN ticket_reports r ON r.ticket_id = t.ticket_id "
        "WHERE t.consumer_id = ? OR r.consumer_id = ? ORDER BY t.created_at DESC LIMIT 5",
        (ctx.session.account_id, ctx.session.account_id))
    return {"tickets": [dict(r) for r in rows]}


def _next_ticket_id(ctx) -> str:
    """Short, sayable IDs: KP-1045."""
    n = max(int(r[0].split("-")[1]) for r in ctx.db.execute("SELECT ticket_id FROM tickets"))
    return f"KP-{n + 1}"


def _sms(ctx, phone: str | None, kind: str, about: str, message: str) -> dict | None:
    """Dummy SMS: written to sms_outbox for a real gateway to send later."""
    if not phone:
        return None
    ctx.db.execute("INSERT INTO sms_outbox (phone, kind, about, message, status, created_at) VALUES (?,?,?,?,?,?)",
                   (phone, kind, about, message, "QUEUED (demo: not sent)", _now(ctx)))
    return {"to": _masked(phone), "message": message}


def _new_ticket(ctx, category: str, summary: str, eta: str, scope: str = "home",
                consumer_id: str | None = None, area: str | None = None) -> dict:
    ticket_id = _next_ticket_id(ctx)
    consumer_id = consumer_id or ctx.session.account_id
    if area is None and consumer_id:
        area = ctx.db.execute("SELECT area FROM consumers WHERE consumer_id = ?", (consumer_id,)).fetchone()["area"]
    phone = _phone(ctx)
    ctx.db.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
        ticket_id, scope, consumer_id, area, category, summary, "OPEN", _now(ctx), _now(ctx), eta, None, phone))
    if scope == "area":
        ctx.db.execute("INSERT INTO ticket_reports VALUES (?,?,?,?)", (ticket_id, phone, consumer_id, _now(ctx)))
    sms = _sms(ctx, phone, "ticket", ticket_id, f"KPU: complaint {ticket_id} registered. Expected: {eta}.")
    ctx.db.commit()
    return {"ticket_id": ticket_id, "status": "OPEN", "expected": eta, "sms_sent": bool(sms)}


CONFIRM_REPORT = {
    "ml": "{where} {what} പരാതി രജിസ്റ്റർ ചെയ്യട്ടെ? ശരി എന്ന് പറയുക, അല്ലെങ്കിൽ 1 അമർത്തുക. വേണ്ടെങ്കിൽ വേണ്ട എന്ന് പറയുക, അല്ലെങ്കിൽ 2 അമർത്തുക.",
    "hi": "क्या मैं {where_en} के लिए '{what_en}' की शिकायत दर्ज करूँ? हाँ कहें या 1 दबाएँ; रद्द करने के लिए नहीं कहें या 2 दबाएँ।",
    "ta": "{where_en} க்கு '{what_en}' புகாரைப் பதிவு செய்யவா? ஆம் என்று சொல்லுங்கள் அல்லது 1 அழுத்தவும்; வேண்டாம் என்றால் இல்லை என்று சொல்லுங்கள் அல்லது 2 அழுத்தவும்.",
    "en": "Shall I register a '{what_en}' complaint for {where_en}? Please say yes or press 1 to confirm, or say no or press 2 to cancel.",
}
WHAT = {"no_supply": ("no power", "വൈദ്യുതി ഇല്ല എന്ന"), "partial_supply": ("partial supply", "ഭാഗികമായ വൈദ്യുതി എന്ന"),
        "low_voltage": ("low voltage", "വോൾട്ടേജ് കുറവ് എന്ന"), "line_damage": ("urgent line damage", "അടിയന്തര ലൈൻ തകരാർ എന്ന")}
SUPPLY_CATEGORIES = ("no_supply", "partial_supply", "low_voltage")


def _home_account(ctx, area: str) -> dict:
    """The connection a home complaint is for: the verified account, or the one account caller ID
    has in this place (no consumer number needed). Otherwise the consumer number is needed."""
    if ctx.session.verified:
        return _account(ctx)
    phone = _phone(ctx)
    rows = [dict(r) for r in ctx.db.execute(
        "SELECT * FROM consumers WHERE phone = ? AND lower(area) = lower(?)", (phone, area))] if phone else []
    if len(rows) == 1:
        return rows[0]
    raise ValueError("To send a crew to one home we need the connection. Ask for the consumer number "
                     "(on the bill) and call verify_caller, then retry.")


@tool(kind="write", needs_verified=False, confirm=CONFIRM_REPORT)
def report_supply_problem(ctx,
                          category: Literal["no_supply", "partial_supply", "low_voltage", "line_damage"],
                          scope: Annotated[Literal["area", "home"], Field(description="area: neighbours are affected too (known from the data or said by the caller; never ask the caller to check) (or it is unknown and they reported it); home: only the caller's connection")],
                          description: Annotated[str, Field(min_length=5, description="One sentence describing the problem, in English")],
                          place: Annotated[str | None, Field(description="Only if not already located on this call")] = None):
    """Report a supply problem. If neighbours already raised an area complaint for the same
    problem, the caller is added to it ("me too") straight away and gets that ticket: no
    duplicate. Otherwise a new complaint is registered after the caller confirms. A safety
    hazard (fallen line, sparking, fire) is always raised as line_damage, even in a known outage."""
    found = _locate(ctx, place)
    missing = _not_located(found)
    if missing:
        raise ValueError(f"Location unknown. {missing['hint']}")
    area, phone, dry = found["place"], _phone(ctx), ctx.extra.get("dry_run")

    if category == "line_damage":
        preview = {"where": f"{area} ലെ", "where_en": area, "what": WHAT[category][1], "what_en": WHAT[category][0]}
        if dry:
            return preview
        return {**_new_ticket(ctx, "line_damage", description, "urgent: crew dispatched, within 1 hour",
                              scope="area", consumer_id=None, area=area),
                "say": "Tell the caller to keep everyone away from the line until the crew arrives."}

    outages = _active_outages(ctx.db, area, _now(ctx))
    if outages:
        o = outages[0]
        raise ValueError(f"{area} has a declared {o['kind'].lower()} outage ({o['reason']}), expected back by "
                         f"{o['expected_restore_at']}. Explain it; no complaint is needed. Offer notify_when_restored.")
    mine = _already_reported(ctx, phone, area)
    if mine:
        raise ValueError(f"This phone already reported it: ticket {mine['ticket_id']}, status {mine['status']}"
                         f"{', expected ' + mine['eta'] if mine['eta'] else ''}. Give that; do not raise another.")

    if scope == "area":
        open_ticket = _area_ticket(ctx, area, category)
        if open_ticket:                        # "me too": harmless, so no confirmation needed
            if dry:
                return {SKIP_CONFIRMATION: True}
            return _join_area_ticket(ctx, open_ticket, area)
        preview = {"where": f"{area} പ്രദേശത്ത്", "where_en": f"the {area} area",
                   "what": WHAT[category][1], "what_en": WHAT[category][0]}
        if dry:
            return preview
        earlier = _individual_reports(ctx, area, category, exclude_phone=phone)
        result = _new_ticket(ctx, category, description, "crew will be assigned; usually within 4 hours",
                             scope="area", consumer_id=None, area=area)
        for r in earlier:                      # group the neighbours' single-home complaints into it
            ctx.db.execute("INSERT INTO ticket_reports VALUES (?,?,?,?)",
                           (result["ticket_id"], r["reporter_phone"], r["consumer_id"], r["created_at"]))
        n = 1 + len(earlier)
        result.update(households_reported=n, first_report_from_area=not earlier)
        if earlier:
            result["grouped_earlier_reports"] = [r["ticket_id"] for r in earlier]
        if n >= ctx.domain.config["area_reports"]["dispatch_crew_at"]:
            eta = "crew dispatched; expected within 2 hours"
            ctx.db.execute("UPDATE tickets SET status = 'IN_PROGRESS', assigned_to = ?, eta = ? WHERE ticket_id = ?",
                           (f"Line crew, {area} section", eta, result["ticket_id"]))
            result.update(status="IN_PROGRESS", crew_dispatched_now=True, expected=eta)
        ctx.db.commit()
        return result

    account = _home_account(ctx, area)
    if account["status"] == "DISCONNECTED":
        if not ctx.session.verified:
            raise ValueError("This connection has an account issue that explains no power. Ask for the consumer "
                             "number and call verify_caller before discussing it.")
        raise ValueError("Supply is disconnected for non-payment; a complaint will not restore it.")
    open_home = ctx.db.execute("SELECT ticket_id, status, eta FROM tickets WHERE consumer_id = ? AND scope = 'home' "
                               "AND status != 'CLOSED' AND category = ?", (account["consumer_id"], category)).fetchone()
    if open_home:
        raise ValueError(f"A complaint is already open for this home: {open_home['ticket_id']} "
                         f"({open_home['status']}). Give its status instead.")
    preview = {"where": f"കൺസ്യൂമർ നമ്പർ ...{account['consumer_id'][-4:]} ലെ വീട്ടിൽ",
               "where_en": f"your home, consumer number ending {account['consumer_id'][-4:]}",
               "what": WHAT[category][1], "what_en": WHAT[category][0]}
    if dry:
        return preview
    return _new_ticket(ctx, category, description, "within 4 hours", scope="home",
                       consumer_id=account["consumer_id"], area=area)


def _join_area_ticket(ctx, ticket: dict, area: str) -> dict:
    phone = _phone(ctx)
    accounts = [r["consumer_id"] for r in ctx.db.execute(
        "SELECT consumer_id FROM consumers WHERE phone = ? AND lower(area) = lower(?)", (phone, area))] if phone else []
    ctx.db.execute("INSERT INTO ticket_reports VALUES (?,?,?,?)",
                   (ticket["ticket_id"], phone, accounts[0] if len(accounts) == 1 else None, _now(ctx)))
    n = ticket["households_reported"] + 1
    escalate_at = ctx.domain.config["area_reports"]["dispatch_crew_at"]
    out = {"added_to_existing_complaint": True, "ticket_id": ticket["ticket_id"], "households_reported": n}
    if ticket["crew"] == "not assigned yet" and n >= escalate_at:
        eta = "crew dispatched; expected within 2 hours"
        ctx.db.execute("UPDATE tickets SET status = 'IN_PROGRESS', assigned_to = ?, eta = ?, updated_at = ? "
                       "WHERE ticket_id = ?", (f"Line crew, {area} section", eta, _now(ctx), ticket["ticket_id"]))
        out.update(status="IN_PROGRESS", crew_dispatched_now=True, expected=eta,
                   note=f"This report made it {n} households, so a crew has now been dispatched.")
    else:
        out.update(status=ticket["status"], crew=ticket["crew"], expected=ticket["expected_fix_by"])
    out["sms_sent"] = bool(_sms(ctx, phone, "ticket", ticket["ticket_id"],
                                f"KPU: you are added to complaint {ticket['ticket_id']} for {area}."))
    ctx.db.commit()
    return out


@tool(kind="write", needs_verified=False, confirm=False)
def notify_when_restored(ctx):
    """Send the caller an SMS when power is back in their place. Call only after the caller
    says yes to the offer. Uses the caller's phone number; nothing else is needed."""
    phone = _phone(ctx)
    if not phone:
        raise ValueError("No caller number on this call, so no SMS can be sent. Tell the caller.")
    found = _locate(ctx, None)
    if "place" not in found:
        raise ValueError("Find the place first with check_power_status.")
    area = found["place"]
    outage = _active_outages(ctx.db, area, _now(ctx))
    ticket = _already_reported(ctx, phone, area) or _area_ticket(ctx, area)
    about = outage[0]["outage_id"] if outage else (ticket or {}).get("ticket_id")
    if not about:
        raise ValueError("There is no outage or open complaint here to follow. Nothing to notify about.")
    exists = ctx.db.execute("SELECT 1 FROM sms_outbox WHERE phone = ? AND about = ? AND kind = 'restore_alert'",
                            (phone, about)).fetchone()
    if exists:
        return {"sms_alert": "already set", "to": _masked(phone)}
    if ctx.extra.get("dry_run"):
        return {}
    sms = _sms(ctx, phone, "restore_alert", about, f"KPU: power is back in {area} ({about}).")
    ctx.db.commit()
    return {"sms_alert": "set", "to": sms["to"], "about": about,
            "note": "Demo: the SMS is queued in sms_outbox; no real SMS gateway is connected."}


CONFIRM_DISPUTE = {
    "ml": "{paid_on} ന് അടച്ച {amount} രൂപ ({payment_ref}) അക്കൗണ്ടിൽ ചേർക്കാൻ പരാതി നൽകട്ടെ? ശരി എന്ന് പറയുക, അല്ലെങ്കിൽ 1 അമർത്തുക. വേണ്ടെങ്കിൽ വേണ്ട എന്ന് പറയുക, അല്ലെങ്കിൽ 2 അമർത്തുക.",
    "hi": "क्या मैं {paid_on} को भुगतान किए गए {amount} रुपये ({payment_ref}) के लिए विवाद दर्ज करूँ? हाँ कहें या 1 दबाएँ; रद्द करने के लिए नहीं कहें या 2 दबाएँ।",
    "ta": "{paid_on} அன்று செலுத்திய {amount} ரூபாய் ({payment_ref}) க்கு புகார் பதிவு செய்யவா? ஆம் என்று சொல்லுங்கள் அல்லது 1 அழுத்தவும்; வேண்டாம் என்றால் இல்லை என்று சொல்லுங்கள் அல்லது 2 அழுத்தவும்.",
    "en": "Shall I raise a dispute for the payment of {amount} rupees on {paid_on}, reference {payment_ref}? Please say yes or press 1 to confirm, or say no or press 2 to cancel.",
}


@tool(kind="write", confirm=CONFIRM_DISPUTE)
def raise_payment_dispute(ctx, payment_ref: Annotated[str, Field(description="Payment reference from get_payments")]):
    """Raise a dispute for a payment that was made but not credited to the account."""
    row = ctx.db.execute("SELECT * FROM payments WHERE payment_ref = ? AND consumer_id = ?",
                         (payment_ref.strip().upper(), ctx.session.account_id)).fetchone()
    if row is None:
        raise ValueError(f"No payment {payment_ref} on this account. Use a reference from get_payments.")
    if row["credited"]:
        raise ValueError(f"Payment {payment_ref} is already credited; there is nothing to dispute.")
    preview = {"payment_ref": row["payment_ref"], "amount": int(row["amount"]), "paid_on": row["paid_on"]}
    if ctx.extra.get("dry_run"):
        return preview
    return _new_ticket(ctx, "payment_dispute", f"Payment {row['payment_ref']} of Rs {row['amount']:.0f} "
                       f"on {row['paid_on']} not credited", "credited within 3 working days")


CONFIRM_RECHECK = {
    "ml": "കൺസ്യൂമർ നമ്പർ {account_id} ന് മീറ്റർ റീചെക്ക് അഭ്യർത്ഥിക്കട്ടെ? ശരി എന്ന് പറയുക, അല്ലെങ്കിൽ 1 അമർത്തുക. വേണ്ടെങ്കിൽ വേണ്ട എന്ന് പറയുക, അല്ലെങ്കിൽ 2 അമർത്തുക.",
    "hi": "क्या मैं कंज़्यूमर नंबर {account_id} के लिए मीटर जाँच का अनुरोध करूँ? हाँ कहें या 1 दबाएँ; रद्द करने के लिए नहीं कहें या 2 दबाएँ।",
    "ta": "நுகர்வோர் எண் {account_id} க்கு மீட்டர் மறுபரிசோதனை கோரவா? ஆம் என்று சொல்லுங்கள் அல்லது 1 அழுத்தவும்; வேண்டாம் என்றால் இல்லை என்று சொல்லுங்கள் அல்லது 2 அழுத்தவும்.",
    "en": "Shall I request a meter recheck for consumer number {account_id}? Please say yes or press 1 to confirm, or say no or press 2 to cancel.",
}


@tool(kind="write", confirm=CONFIRM_RECHECK)
def request_meter_recheck(ctx, reason: Annotated[str, Field(min_length=5, description="Why the reading looks wrong")]):
    """Request a technician to recheck the meter and the last reading."""
    existing = ctx.db.execute("SELECT ticket_id FROM tickets WHERE consumer_id = ? AND category = 'meter_recheck' "
                              "AND status != 'CLOSED'", (ctx.session.account_id,)).fetchone()
    if existing:
        raise ValueError(f"A meter recheck is already open: {existing['ticket_id']}.")
    preview = {"account_id": ctx.session.account_id}
    if ctx.extra.get("dry_run"):
        return preview
    return _new_ticket(ctx, "meter_recheck", reason, "technician visit within 5 working days")
