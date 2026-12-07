#!/usr/bin/env python3
"""Compute every number a SteerCo page may use, from the agent's extraction and the raw data. No AI in here.

Reads   runs/<run>/plan.json, signals.json, asks.json, roi.json (the agent's extraction)
        data/project.md (today, the SteerCo date, holidays), tickets.csv, budget.csv, pilot.csv,
        steerco-history.md and the mail threads
Writes  runs/<run>/facts.json and facts.md

Each fact has an id the narrative cites as [K:<id>], a value, a display string, a label, the numbers it holds
and the sources it was worked out from. The status comes from fixed rules, never from the model:
  Red    the carrier data can no longer land in time for UAT, or a milestone forecast passes go-live
  Amber  slack before UAT is under 5 working days, or a decision that blocks the critical path is open
  Green  otherwise

Usage
  python engine/compute.py runs/run-01
  python engine/compute.py ../week2-answer-key/truth --out ../week2-answer-key/truth-run
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "tools"))
from sources import numbers_in, section_text  # noqa: E402

MONTHS = "January February March April May June July August September October November December".split()
DATE_RE = re.compile(r"(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})")


def parse_long(text: str) -> date:
    m = DATE_RE.search(text)
    return date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))


def long_date(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def usd(x) -> str:
    x = Decimal(str(x))
    return f"USD {x:,.0f}" if x == x.to_integral_value() else f"USD {x:,.2f}"


def num(x) -> str:
    """A number without trailing zeros: 30.0 -> 30, 21.7 -> 21.7."""
    x = Decimal(str(x))
    return f"{x:f}".rstrip("0").rstrip(".") if "." in f"{x:f}" else f"{x:f}"


def rnd(x, places=0) -> Decimal:
    q = Decimal(1) if places == 0 else Decimal(1).scaleb(-places)
    return Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP)


class Calendar:
    def __init__(self, holidays: set[date]):
        self.holidays = holidays

    def working(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def between(self, a: date, b: date) -> list[date]:
        out, d = [], a
        while d <= b:
            if self.working(d):
                out.append(d)
            d += timedelta(days=1)
        return out

    def next_after(self, d: date) -> date:
        d += timedelta(days=1)
        while not self.working(d):
            d += timedelta(days=1)
        return d

    def prev_before(self, d: date) -> date:
        d -= timedelta(days=1)
        while not self.working(d):
            d -= timedelta(days=1)
        return d

    def nth_from(self, start: date, n: int) -> date:
        """The n-th working day counting start itself (when it is a working day)."""
        d, k = start, 0
        while True:
            if self.working(d):
                k += 1
                if k == n:
                    return d
            d += timedelta(days=1)

    def nth_back(self, end: date, n: int) -> date:
        """Counting back from end (included when a working day), the n-th working day."""
        d, k = end, 0
        while True:
            if self.working(d):
                k += 1
                if k == n:
                    return d
            d -= timedelta(days=1)


class Facts:
    def __init__(self):
        self.items: dict[str, dict] = {}
        self.missing: list[str] = []

    def add(self, fid: str, value, display: str, label: str, sources=(), extra_numbers=()):
        nums = numbers_in(display) | numbers_in(label)
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            nums.add(Decimal(str(value)))
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            nums |= numbers_in(value)
        nums |= {Decimal(str(n)) for n in extra_numbers}
        if isinstance(value, Decimal):
            value = float(value) if value != value.to_integral_value() else int(value)
        self.items[fid] = {"value": value, "display": display, "label": label,
                           "numbers": sorted(float(n) if n != n.to_integral_value() else int(n) for n in nums),
                           "sources": list(sources)}


def load(run: Path, name: str):
    path = run / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def read_csv(name: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO((DATA / name).read_text(encoding="utf-8"))))


def project_dates() -> tuple[date, date, set[date], dict]:
    text = (DATA / "project.md").read_text(encoding="utf-8")
    today = parse_long(re.search(r"Today is ([^.]+)\.", text).group(1))
    steerco = parse_long(re.search(r"meets on ([^.]+)\.", text).group(1))
    line = next(ln for ln in text.splitlines() if ln.startswith("Working days"))
    holidays = {date(int(y), MONTHS.index(m) + 1, int(d)) for d, m, y in DATE_RE.findall(line)}
    roles = {}
    for ln in text.splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[1] in ("Orbitline", "Larkspur"):
            roles[cells[2].split(";")[0].strip()] = cells[0]
    return today, steerco, holidays, roles


def sponsor_stats(person: str) -> dict:
    hist = (DATA / "steerco-history.md").read_text(encoding="utf-8")
    meetings = []
    for block in re.split(r"^## h\d+\s*$", hist, flags=re.M)[1:]:
        present = next((ln for ln in block.splitlines() if ln.startswith("Present:")), "")
        present = re.sub(r"\s*\([^)]*\)", "", present[len("Present:"):])
        names = [n.strip() for n in present.split(",")]
        meetings.append(person in names)
    in_a_row = 0
    for attended in reversed(meetings):
        if attended:
            break
        in_a_row += 1
    words = defaultdict(list)
    for path in sorted((DATA / "mail").glob("*.md")):
        for block in re.split(r"^## m\d+\s*$", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            lines = block.strip().splitlines()
            if not lines or not lines[0].startswith(f"From: {person}"):
                continue
            when = next(ln for ln in lines if ln.startswith("Date:"))
            d = parse_long(when)
            body = [ln for ln in lines if not re.match(r"^(From|To|Date):", ln)]
            words[(d.year, d.month)].append(len(re.findall(r"[A-Za-z0-9']+", " ".join(body))))
    by_month = {f"{MONTHS[m - 1]} {y}": rnd(sum(v) / len(v), 1) for (y, m), v in sorted(words.items())}
    return {"attended": sum(meetings), "total": len(meetings), "in_a_row": in_a_row, "words": by_month}


def compute(run: Path) -> dict:
    today, steerco, holidays, roles = project_dates()
    cal = Calendar(holidays)
    F = Facts()
    plan, signals, asks, roi = (load(run, n) for n in ("plan", "signals", "asks", "roi"))
    if plan is None:
        raise SystemExit(f"No plan.json in {run}: run the extraction first")
    signals = (signals or {}).get("signals", [])
    asks = (asks or {}).get("asks", [])
    claims = (roi or {}).get("claims", [])
    tix = {r["id"]: r for r in read_csv("tickets.csv")}

    ms = {m["id"]: m for m in plan["milestones"]}
    go_live = date.fromisoformat(ms["M5"]["date"])
    uat_start = date.fromisoformat(ms["M4"]["date"])
    uat_end = date.fromisoformat(ms["M4"].get("end_date") or ms["M4"]["date"])
    m3_due = date.fromisoformat(ms["M3"]["date"])
    msrc = ms["M5"]["src"]
    notice = int(plan["uat_notice_working_days"]["value"])
    gov = plan["governance"]
    limit = Decimal(str(gov["delegate_limit_usd"]))
    rate = Decimal(str(plan["change_rate_usd_per_day"]["value"]))
    last_before_uat = cal.prev_before(uat_start)
    next_wd = cal.next_after(today)

    F.add("plan.go_live", go_live.isoformat(), long_date(go_live), "Go-live date in the SOW", [msrc])
    F.add("plan.uat", uat_start.isoformat(), f"{long_date(uat_start)} to {long_date(uat_end)}",
          "User acceptance testing window in the SOW", [ms["M4"]["src"]], numbers_in(uat_end.isoformat()))
    F.add("plan.m3_due", m3_due.isoformat(), long_date(m3_due), "Carrier integration milestone (M3) due date", [ms["M3"]["src"]])
    F.add("plan.uat_notice_days", notice, f"{notice} working days",
          "Notice either party must give to change the UAT dates", [plan["uat_notice_working_days"]["src"]])
    F.add("plan.delegate_limit_usd", limit, usd(limit),
          f"Most that {gov['delegate']} may approve; above it the sponsor, {gov['sponsor']}, must approve", [gov["src"]])
    F.add("plan.milestone_move_limit_days", gov["milestone_move_limit_working_days"],
          f"{gov['milestone_move_limit_working_days']} working days",
          f"Largest milestone move {gov['delegate']} may approve; above it the sponsor must approve", [gov["src"]])
    F.add("plan.change_rate_usd", rate, f"{usd(rate)} a day", "Blended day rate for change requests",
          [plan["change_rate_usd_per_day"]["src"]])
    F.add("plan.sponsor", gov["sponsor"], gov["sponsor"], "The project sponsor, who approves changes above the limits", [gov["src"]])

    # ---- budget: team cost per week
    budget = read_csv("budget.csv")
    weeks_actual, planned = defaultdict(Decimal), Decimal(0)
    for r in budget:
        weeks_actual[r["week_start"]] += Decimal(r["actual_usd"])
        planned += Decimal(r["planned_usd"])
    spent = sum(weeks_actual.values())
    burn = rnd(spent / len(weeks_actual))
    variance = rnd((spent - planned) / planned * 100, 1)
    F.add("delivery.burn_per_week_usd", burn, usd(burn),
          f"Average team cost a week over the last {len(weeks_actual)} weeks", ["D:budget.csv"])
    F.add("delivery.budget_variance_pct", variance, f"{variance}% {'over' if variance >= 0 else 'under'} plan",
          f"Team cost against plan over the last {len(weeks_actual)} weeks ({usd(spent)} against {usd(planned)})",
          ["D:budget.csv"])

    # ---- delivery pace and quality from the ticket export
    closed = defaultdict(list)
    for t in tix.values():
        if t["status"] == "Done" and t["sprint"]:
            closed[int(t["sprint"])].append(t)
    sprints = sorted(closed)
    vel = {s: rnd(sum(Decimal(t["estimate_days"]) for t in closed[s]), 1) for s in sprints}
    reopen = {s: rnd(Decimal(sum(int(t["reopened"]) > 0 for t in closed[s])) * 100 / len(closed[s]), 1) for s in sprints}
    vel_text = ", ".join(f"sprint {s}: {num(vel[s])} days" for s in sprints)
    F.add("delivery.velocity_by_sprint", {str(s): float(vel[s]) for s in sprints}, vel_text,
          "Work closed per sprint, in days", ["D:tickets.csv"])
    dips = [(s, rnd((vel[p] - vel[s]) / vel[p] * 100)) for p, s in zip(sprints, sprints[1:]) if vel[s] < vel[p]]
    if dips:
        s, pct = max(dips, key=lambda x: x[1])
        after = vel.get(s + 1)
        F.add("delivery.velocity_dip", int(pct), f"sprint {s} closed {pct}% less than sprint {s - 1}"
              + (f"; sprint {s + 1} closed {num(after)} days" if after is not None else ""),
              "Largest drop in work closed from one sprint to the next", ["D:tickets.csv"])
    first, last = sprints[0], sprints[-1]
    n_last = len(closed[last])
    r_last = sum(int(t["reopened"]) > 0 for t in closed[last])
    F.add("quality.reopen_by_sprint", {str(s): float(reopen[s]) for s in sprints},
          ", ".join(f"sprint {s}: {reopen[s]}%" for s in sprints), "Share of closed work that was reopened, by sprint",
          ["D:tickets.csv"])
    F.add("quality.reopen_first_pct", int(rnd(reopen[first])), f"{rnd(reopen[first])}% in sprint {first}",
          "Share of closed work reopened in the first sprint of the period", ["D:tickets.csv"])
    F.add("quality.reopen_last_pct", int(rnd(reopen[last])), f"{rnd(reopen[last])}% in sprint {last} ({r_last} of {n_last} items)",
          "Share of closed work reopened in the latest sprint", ["D:tickets.csv"])

    # ---- the late client dependency
    dep = next((s for s in signals if s["type"] == "dependency_late"), None)
    slack = None
    if dep:
        d = dep["details"]
        due = date.fromisoformat(d["due_date"])
        needs = int(d["needs_working_days"])
        srcs = [d["due_src"], d["needs_src"]]
        F.add("schedule.carrier_data_due", due.isoformat(), long_date(due), "Date the client owed the carrier master data", srcs[:1])
        F.add("schedule.integration_days_needed", needs, f"{needs} working days",
              "Work left on the carrier integration once the data arrives", srcs[1:])
        if not d.get("received"):
            late = len(cal.between(due + timedelta(days=1), today))
            needed_by = cal.nth_back(last_before_uat, needs)
            slack = len(cal.between(next_wd, needed_by)) - 1
            forecast = cal.nth_from(next_wd, needs)
            slip = len(cal.between(m3_due + timedelta(days=1), forecast))
            F.add("schedule.carrier_data_days_late", late, f"{late} working days late as of {long_date(today)}",
                  "How late the carrier master data is", srcs[:1])
            F.add("schedule.data_needed_by", needed_by.isoformat(), long_date(needed_by),
                  f"Last day the carrier data can arrive and still leave {needs} working days before UAT on {long_date(uat_start)}",
                  srcs + [ms["M4"]["src"]])
            F.add("schedule.slack_days", slack, f"{slack} working days",
                  f"Spare working days before the data is too late for UAT, counting from {long_date(next_wd)}",
                  srcs + [ms["M4"]["src"]])
            F.add("schedule.m3_forecast", forecast.isoformat(), long_date(forecast),
                  f"Earliest the carrier integration can finish if the data arrives on {long_date(next_wd)}", srcs)
            F.add("schedule.m3_slip_days", slip, f"{slip} working days after the {long_date(m3_due)} due date",
                  "Carrier integration milestone slip at the earliest", srcs + [ms["M3"]["src"]])
    else:
        F.missing.append("no dependency_late signal: schedule facts not computed")

    # ---- the third-party cut-off
    cut = next((s for s in signals if s["type"] == "third_party_cutoff"), None)
    effort = None
    if cut:
        d = cut["details"]
        cutoff = date.fromisoformat(d["cutoff_date"])
        t = tix.get(d["ticket"], {})
        effort = Decimal(t.get("estimate_days") or "0")
        gap = (cutoff - go_live).days
        F.add("vendor.cutoff_date", cutoff.isoformat(), long_date(cutoff), "Date the carrier network retires the interface YardFlow uses",
              [d["cutoff_src"]])
        F.add("vendor.days_after_go_live", gap, f"{gap} days after go-live", "Time between go-live and the interface cut-off",
              [d["cutoff_src"], msrc])
        F.add("vendor.effort_days", effort, f"{effort:g} days of work", "Effort to move to the new interface",
              [f"T:{d['ticket']}"])
        F.add("vendor.ticket_status", f"{t.get('status')} {t.get('priority')}", f"{t.get('status')}, priority {t.get('priority')}",
              "Where the move to the new interface sits in the plan", [f"T:{d['ticket']}"])
    else:
        F.missing.append("no third_party_cutoff signal: vendor facts not computed")

    # ---- informal client asks
    informal = [a for a in asks if a["response"] == "accepted" and not a.get("change_request")]
    covered = [a for a in asks if a.get("change_request")]
    if informal:
        days = sum((Decimal(tix[a["ticket"]]["estimate_days"]) for a in informal if a.get("ticket") in tix), Decimal(0))
        done = sum((Decimal(tix[a["ticket"]]["estimate_days"]) for a in informal
                    if a.get("ticket") in tix and tix[a["ticket"]]["status"] == "Done"), Decimal(0))
        no_ticket = [a["id"] for a in informal if a.get("ticket") not in tix]
        srcs = [a["src"] for a in informal] + [plan["change_control"]["src"]]
        F.add("scope.asks_count", len(informal), f"{len(informal)} asks", "Client asks accepted in mail with no change request", srcs)
        F.add("scope.asks_days", days, f"{days:g} days of work", "Effort of the informal asks, from their ticket estimates",
              [f"T:{a['ticket']}" for a in informal if a.get("ticket")])
        F.add("scope.asks_usd", rnd(days * rate), usd(days * rate),
              f"Informal asks priced at the change rate ({days:g} days at {usd(rate)} a day)", srcs)
        n_done = sum(1 for a in informal if a.get("ticket") in tix and tix[a["ticket"]]["status"] == "Done")
        F.add("scope.asks_done_count", n_done, f"{n_done} asks already built", "Informal asks whose work is finished",
              [f"T:{a['ticket']}" for a in informal if a.get("ticket")])
        F.add("scope.asks_left_count", len(informal) - n_done, f"{len(informal) - n_done} asks not yet built",
              "Informal asks whose work is not finished", [f"T:{a['ticket']}" for a in informal if a.get("ticket")])
        F.add("scope.asks_done_usd", rnd(done * rate), f"{usd(done * rate)} ({done:g} days already built)",
              "Informal asks already built, at the change rate", srcs)
        F.add("scope.asks_left_usd", rnd((days - done) * rate), f"{usd((days - done) * rate)} ({days - done:g} days not yet built)",
              "Informal asks not yet built, at the change rate", srcs)
        F.add("scope.over_delegate_limit", days * rate > limit,
              f"{usd(days * rate)} against the {usd(limit)} limit {gov['delegate']} may approve",
              "Whether the informal asks need the sponsor's signature", [gov["src"]])
        if no_ticket:
            F.missing.append("asks with no ticket, not costed: " + ", ".join(no_ticket))
    if covered:
        F.add("scope.covered_asks", len(covered), f"{len(covered)} ask(s) covered by a signed change request",
              "Client asks with a change request", [a["src"] for a in covered])

    # ---- key person leave
    kp = next((s for s in signals if s["type"] == "key_person"), None)
    if kp:
        d = kp["details"]
        a, b = date.fromisoformat(d["from"]), date.fromisoformat(d["to"])
        leave = cal.between(a, b)
        uat_overlap = [x for x in leave if uat_start <= x <= uat_end]
        build_overlap = [x for x in leave if next_wd <= x <= last_before_uat]
        F.add("people.leave", f"{d['person']}: {a.isoformat()} to {b.isoformat()}",
              f"{d['person']}, {long_date(a)} to {long_date(b)}", "Planned leave of a person the plan depends on", [d["src"]])
        F.add("people.leave_working_days", len(leave), f"{len(leave)} working days", f"Working days {d['person']} is away", [d["src"]])
        F.add("people.leave_uat_overlap_days", len(uat_overlap), f"{len(uat_overlap)} working day(s) of UAT",
              f"Working days {d['person']} is away during UAT ({long_date(uat_start)} to {long_date(uat_end)})",
              [d["src"], ms["M4"]["src"]])
        F.add("people.leave_build_overlap_days", len(build_overlap), f"{len(build_overlap)} working days",
              f"Working days {d['person']} is away between {long_date(next_wd)} and the start of UAT", [d["src"]])

    # ---- sponsor engagement
    sp = next((s for s in signals if s["type"] == "sponsor_engagement"), None)
    if sp:
        person = sp["details"]["person"]
        st = sponsor_stats(person)
        months = list(st["words"].items())
        F.add("sponsor.steercos_attended", st["attended"], f"{st['attended']} of the last {st['total']} SteerCos",
              f"SteerCos {person} attended", ["H:steerco-history.md#h1", "H:steerco-history.md#h2", "H:steerco-history.md#h3"])
        F.add("sponsor.missed_in_a_row", st["in_a_row"], f"the last {st['in_a_row']} SteerCos in a row",
              f"SteerCos {person} has missed in a row", ["H:steerco-history.md#h2", "H:steerco-history.md#h3"])
        if months:
            F.add("sponsor.reply_words", {k: float(v) for k, v in months},
                  "; ".join(f"{k}: {v:g} words" for k, v in months),
                  f"Average length of {person}'s mail replies, by month", [e["src"] for e in sp["evidence"]])
            F.add("sponsor.reply_words_first", float(months[0][1]), f"{months[0][1]:g} words in {months[0][0]}",
                  f"Average length of {person}'s replies in the first month", [])
            F.add("sponsor.reply_words_last", float(months[-1][1]), f"{months[-1][1]:g} words in {months[-1][0]}",
                  f"Average length of {person}'s replies in the latest month", [])

    # ---- decisions leadership must make
    open_decisions = 0
    head_of_delivery = roles.get("Head of Delivery", "the Head of Delivery")
    if slack is not None:
        decide = cal.nth_back(cal.prev_before(uat_start), notice)
        moved = go_live + timedelta(days=14)
        F.add("decision.d1.decide_by", decide.isoformat(), long_date(decide),
              f"Last day to move the UAT dates with the {notice} working days notice the SOW requires",
              [plan["uat_notice_working_days"]["src"], ms["M4"]["src"]])
        F.add("decision.d1.option_b_go_live", moved.isoformat(), long_date(moved), "Go-live if it moves by two weeks", [msrc])
        F.add("decision.d1.cost_per_week_usd", burn, f"{usd(burn)} of team time for each week go-live moves",
              "Cost of each week the project runs longer, at the current team cost", ["D:budget.csv"])
        F.add("decision.d1.who", gov["sponsor"], f"{gov['sponsor']} (moving go-live by more than "
              f"{gov['milestone_move_limit_working_days']} working days needs the sponsor)",
              "Who can decide the go-live date", [gov["src"]])
        open_decisions += 1
    if informal:
        decide = cal.nth_back(cal.prev_before(uat_start), notice)
        total = rnd(days * rate)
        F.add("decision.d2.decide_by", decide.isoformat(), long_date(decide),
              "Last day to settle the informal asks so the re-plan before UAT can include them",
              [plan["uat_notice_working_days"]["src"], ms["M4"]["src"]])
        who = gov["sponsor"] if total > limit else gov["delegate"]
        F.add("decision.d2.who", who, f"{who} ({usd(total)} is {'above' if total > limit else 'within'} the {usd(limit)} "
              f"{gov['delegate']} may approve)", "Who can sign the change request for the informal asks", [gov["src"]])
        open_decisions += 1
    if cut and effort:
        latest_start = cal.nth_back(last_before_uat, int(effort))
        decide = cal.prev_before(latest_start)
        F.add("decision.d3.decide_by", decide.isoformat(), long_date(decide),
              f"Last day to commit the {effort:g} days of interface work so it finishes before UAT on {long_date(uat_start)}",
              [f"T:{cut['details']['ticket']}", ms["M4"]["src"]])
        F.add("decision.d3.who", head_of_delivery, f"{head_of_delivery}, Orbitline", "Who decides Orbitline's own priorities",
              [])
        open_decisions += 1

    # ---- ROI claims, classed by where they come from
    for c in claims:
        cid = c["id"]
        kind = c["src"].split(":")[0]
        cls = "Measured" if kind == "D" else "Promised" if kind == "P" else "Estimated"
        target_note = f", against a {c['target']:g}% target" if c.get("target") is not None else ""
        if cls == "Measured" and c["src"] == "D:pilot.csv":
            rows = read_csv("pilot.csv")
            per = {p: [r for r in rows if r["period"] == p] for p in ("baseline", "pilot")}
            avg = {p: rnd(sum(Decimal(r["dwell_min"]) for r in v) / len(v), 1) for p, v in per.items()}
            span = {p: (min(r["date"] for r in v), max(r["date"] for r in v)) for p, v in per.items()}
            pct = rnd((avg["baseline"] - avg["pilot"]) / avg["baseline"] * 100, 1)
            a, b = (date.fromisoformat(x) for x in span["pilot"])
            display = (f"truck dwell time at the Stockton pilot yard down {pct}% ({avg['baseline']} to {avg['pilot']} "
                       f"minutes on average, {a.day} {a:%B} to {long_date(b)}){target_note}; measured")
            F.add(f"roi.{cid}", pct, display, f"{c['claim']} (Measured from pilot.csv)",
                  ["D:pilot.csv"] + ([c["target_src"]] if c.get("target_src") else []),
                  [avg["baseline"], avg["pilot"]] + ([Decimal(str(c["target"]))] if c.get("target") is not None else []))
        elif cls == "Measured":
            F.add(f"roi.{cid}", None, f"{c['claim']}; measured from {c['src']} (no rule to compute it)", c["claim"], [c["src"]])
        else:
            val = c.get("value")
            amount = (usd(val) + " a year") if c["unit"] == "usd_per_year" and val is not None else (
                f"{num(val)}%" if c["unit"] == "percent" and val is not None else "")
            note = "a commitment in the SOW, not yet measured" if cls == "Promised" else "an estimate, with no measurement behind it"
            F.add(f"roi.{cid}", val, f"{c['claim']} ({amount}); {note}" if amount else f"{c['claim']}; {note}",
                  f"{c['claim']} ({cls})", [c["src"]])
        F.items[f"roi.{cid}"]["class"] = cls

    # ---- status, by rule
    reasons = []
    if slack is not None and slack < 0:
        status = "Red"
        reasons.append("the carrier data can no longer arrive in time for UAT")
    elif "schedule.m3_forecast" in F.items and date.fromisoformat(F.items["schedule.m3_forecast"]["value"]) > go_live:
        status = "Red"
        reasons.append("the carrier integration forecast passes go-live")
    else:
        status = "Green"
        if slack is not None and slack < 5:
            status = "Amber"
            reasons.append(f"only {slack} working days of slack before the carrier data is too late for UAT")
        if open_decisions:
            status = "Amber"
            reasons.append(f"{open_decisions} decisions that affect the critical path are open")
    reported = re.findall(r"Status reported: (\w+)", (DATA / "steerco-history.md").read_text(encoding="utf-8"))
    F.add("status.overall", status, status, "Overall status by the fixed rules: " + ("; ".join(reasons) or "no rule triggered"),
          ["K:schedule.slack_days"] if slack is not None else [], [len(reasons)])
    F.add("status.last_reported", reported[-1] if reported else None,
          f"{reported[-1]} at the last SteerCo" if reported else "not reported",
          f"Status reported at the last {len(reported)} SteerCos: " + ", ".join(reported), ["H:steerco-history.md#h3"])

    return {"project": "YardFlow", "today": today.isoformat(), "steerco": steerco.isoformat(),
            "facts": F.items, "missing": F.missing}


def facts_md(out: dict) -> str:
    lines = [f"# Facts for the SteerCo of {out['steerco']}", "",
             f"Computed from the extraction and the raw data; today is {out['today']}. Cite a fact as [K:<id>].", "",
             "| Fact | Value | What it is | Worked out from |", "|---|---|---|---|"]
    for fid, f in out["facts"].items():
        cls = f" ({f['class']})" if f.get("class") else ""
        lines.append(f"| {fid} | {f['display']}{cls} | {f['label']} | {', '.join(f['sources'])} |")
    if out["missing"]:
        lines += ["", "Not computed:", *[f"- {m}" for m in out["missing"]]]
    return "\n".join(lines) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder holding plan.json, signals.json, asks.json and roi.json")
    ap.add_argument("--out", help="folder to write facts.json and facts.md (default: the run folder)")
    args = ap.parse_args()
    run = Path(args.run)
    out_dir = Path(args.out) if args.out else run
    out_dir.mkdir(parents=True, exist_ok=True)
    out = compute(run)
    (out_dir / "facts.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    (out_dir / "facts.md").write_text(facts_md(out), encoding="utf-8")
    f = out["facts"]
    print(f"Wrote {len(f)} facts to {out_dir / 'facts.json'} | status {f['status.overall']['value']}"
          + (f" | slack {f['schedule.slack_days']['value']} working days" if "schedule.slack_days" in f else ""))
    for m in out["missing"]:
        print(f"  not computed: {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
