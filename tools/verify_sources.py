#!/usr/bin/env python3
"""Feedback sensor 2: every number, date and quote the agent extracted must be in the source it cites.

Checks
  plan     each milestone date, the UAT notice, the approval limits and the change rate are in the clause cited
  signals  each evidence quote is word for word in its source; due dates, cut-off dates, leave dates and the
           working days needed are in the sources the details cite
  asks     the ask and the reply are quoted word for word from the messages cited; a change request named is in them
  roi      a claim's value is in its source (a claim measured from a data file leaves the value to the code);
           its quote is word for word; its target is in the clause cited

Usage
  python tools/verify_sources.py runs/run-01

Problems fail the check (exit code 1). Warnings are printed but do not fail it.
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

from sources import date_forms, numbers_in, ref_text, squash


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)


def text_of(ref: str | None, label: str, problems: list) -> str | None:
    if not ref:
        return None
    text = ref_text(ref)
    if text is None:
        problems.append(f"{label}: {ref} does not resolve to a clause, standup line, report section, message, minutes or ticket")
    return text


def has_date(text: str, iso: str) -> bool:
    return any(form in text for form in date_forms(iso))


def has_quote(text: str, quote: str) -> bool:
    return squash(quote).lower() in squash(text).lower()


def check_plan(plan: dict, problems: list) -> None:
    for m in plan.get("milestones", []):
        text = text_of(m["src"], f"plan.json: {m['id']}", problems)
        if text is None:
            continue
        for field in ("date", "end_date"):
            if m.get(field) and not has_date(text, m[field]):
                problems.append(f"plan.json: {m['id']}.{field} = {m[field]}: date not in {m['src']}")
    for key, field in (("uat_notice_working_days", "value"), ("change_rate_usd_per_day", "value")):
        sec = plan.get(key) or {}
        text = text_of(sec.get("src"), f"plan.json: {key}", problems)
        if text is not None and Decimal(sec[field]) not in numbers_in(text):
            problems.append(f"plan.json: {key} = {sec[field]}: not in {sec['src']}")
    gov = plan.get("governance") or {}
    text = text_of(gov.get("src"), "plan.json: governance", problems)
    if text is not None:
        for field in ("delegate_limit_usd", "milestone_move_limit_working_days"):
            if Decimal(gov[field]) not in numbers_in(text):
                problems.append(f"plan.json: governance.{field} = {gov[field]}: not in {gov['src']}")
        for field in ("sponsor", "delegate"):
            if gov[field].lower() not in squash(text).lower():
                problems.append(f"plan.json: governance.{field} = {gov[field]}: name not in {gov['src']}")
    text_of((plan.get("change_control") or {}).get("src"), "plan.json: change_control", problems)


def check_signals(data: dict, problems: list, warnings: list) -> None:
    for s in data.get("signals", []):
        label = f"signals.json: {s['id']}"
        for ev in s.get("evidence", []):
            text = text_of(ev["src"], label, problems)
            if text is not None and not has_quote(text, ev["quote"]):
                problems.append(f"{label}: quote \"{ev['quote'][:60]}\" is not word for word in {ev['src']}")
        d = s.get("details") or {}
        pairs = [("due_date", "due_src"), ("cutoff_date", "cutoff_src"), ("from", "src"), ("to", "src")]
        for field, src_field in pairs:
            if d.get(field):
                text = text_of(d.get(src_field), f"{label}.details.{src_field}", problems)
                if text is not None and not has_date(text, d[field]):
                    problems.append(f"{label}: details.{field} = {d[field]}: date not in {d.get(src_field)}")
        if d.get("needs_working_days") is not None:
            text = text_of(d.get("needs_src"), f"{label}.details.needs_src", problems)
            if text is not None and Decimal(d["needs_working_days"]) not in numbers_in(text):
                problems.append(f"{label}: details.needs_working_days = {d['needs_working_days']}: not in {d.get('needs_src')}")
        if s["type"] in ("velocity_change", "technical_incident", "client_concern", "other") and s.get("is_risk"):
            warnings.append(f"{label}: marked as a risk; check the follow-up messages and reports before calling it one")


def check_asks(data: dict, problems: list) -> None:
    for a in data.get("asks", []):
        label = f"asks.json: {a['id']}"
        text = text_of(a["src"], label, problems)
        if text is not None and not has_quote(text, a["quote"]):
            problems.append(f"{label}: quote is not word for word in {a['src']}")
        reply = text_of(a.get("response_src"), f"{label}.response_src", problems)
        if reply is not None and a.get("response_quote") and not has_quote(reply, a["response_quote"]):
            problems.append(f"{label}: response_quote is not word for word in {a['response_src']}")
        cr = a.get("change_request")
        if cr and cr not in (text or "") + (reply or ""):
            problems.append(f"{label}: change request {cr} is not named in {a['src']} or its reply")


def check_roi(data: dict, problems: list) -> None:
    for c in data.get("claims", []):
        label = f"roi.json: {c['id']}"
        if c["src"].startswith("D:"):
            if text_of(c["src"], label, problems) is not None and c.get("value") is not None:
                problems.append(f"{label}: leave value null for a claim measured from a data file")
        else:
            text = text_of(c["src"], label, problems)
            if text is not None:
                if c.get("value") is not None and Decimal(c["value"]) not in numbers_in(text, k_suffix=True):
                    problems.append(f"{label}: value {c['value']} is not in {c['src']}")
                if c.get("quote") and not has_quote(text, c["quote"]):
                    problems.append(f"{label}: quote is not word for word in {c['src']}")
        if c.get("target") is not None:
            text = text_of(c.get("target_src"), f"{label}.target_src", problems)
            if text is not None and Decimal(c["target"]) not in numbers_in(text):
                problems.append(f"{label}: target {c['target']} is not in {c['target_src']}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder holding plan.json, signals.json, asks.json and roi.json")
    args = ap.parse_args()
    run = Path(args.run)
    problems, warnings = [], []
    checks = (("plan", lambda d: check_plan(d, problems)), ("signals", lambda d: check_signals(d, problems, warnings)),
              ("asks", lambda d: check_asks(d, problems)), ("roi", lambda d: check_roi(d, problems)))
    for name, check in checks:
        path = run / f"{name}.json"
        if not path.exists():
            problems.append(f"{name}.json: missing")
            continue
        try:
            check(load(path))
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            problems.append(f"{name}.json: could not check ({type(exc).__name__}: {exc}); run tools/validate.py first")
    for w in warnings:
        print(f"  warning: {w}")
    if problems:
        print(f"SOURCE CHECK FAILED: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("SOURCE CHECK PASSED: plan, signals, asks, roi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
