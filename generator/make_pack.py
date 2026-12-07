#!/usr/bin/env python3
"""Write the made-up YardFlow project pack into data/ and the answer key into ../week2-answer-key/.

Everything this writes is synthetic: every company, person, ticket and number is invented.

The pack is six weeks of raw delivery material (2 November to 11 December 2026): the SOW, daily standups,
weekly sprint reports, a ticket export, mail threads with the client, SteerCo minutes, the budget and the
pilot yard's measurements. Six business risks, three decisions and three ROI claims are planted in it,
along with six decoys that look worrying but are fine. The answer key (planted.json, the true extraction)
goes outside the repo, where the agent cannot read it.

Usage
  python generator/make_pack.py
"""
from __future__ import annotations

import csv
import io
import json
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
KEY = ROOT.parent / "week2-answer-key"
RNG = random.Random(20261211)

TODAY = date(2026, 12, 11)
STEERCO = date(2026, 12, 15)
PACK_START = date(2026, 11, 2)
HOLIDAYS = {date(2026, 11, 9), date(2026, 11, 10), date(2026, 12, 25), date(2027, 1, 1)}
SPRINTS = {  # sprint number: (first day, last day)
    7: (date(2026, 11, 2), date(2026, 11, 6)),
    8: (date(2026, 11, 9), date(2026, 11, 13)),
    9: (date(2026, 11, 16), date(2026, 11, 20)),
    10: (date(2026, 11, 23), date(2026, 11, 27)),
    11: (date(2026, 11, 30), date(2026, 12, 4)),
    12: (date(2026, 12, 7), date(2026, 12, 11)),
}
# closed items, days of work closed (velocity) and closed items that were reopened, per sprint
SPRINT_SHAPE = {7: (25, 30, 2), 8: (15, 18, 1), 9: (24, 31, 3), 10: (24, 30, 4), 11: (25, 31, 5), 12: (23, 29, 5)}

ORB = "orbitline.example"
LARK = "larkspur.example"
PEOPLE = {
    "Jordan Pike": f"jordan.pike@{ORB}", "Priya Menon": f"priya.menon@{ORB}", "Rohan Mehta": f"rohan.mehta@{ORB}",
    "Divya Nair": f"divya.nair@{ORB}", "Sameer Khan": f"sameer.khan@{ORB}", "Lena Thomas": f"lena.thomas@{ORB}",
    "Neil D'Souza": f"neil.dsouza@{ORB}", "Vikram Joshi": f"vikram.joshi@{ORB}",
    "Grace Holloway": f"grace.holloway@{LARK}", "Marcus Webb": f"marcus.webb@{LARK}", "Dana Ortiz": f"dana.ortiz@{LARK}",
}
STANDUP_ORDER = ["Rohan Mehta", "Divya Nair", "Sameer Khan", "Lena Thomas", "Neil D'Souza", "Vikram Joshi", "Jordan Pike"]
AREA_OF = {"Divya Nair": "routing", "Sameer Khan": "carrier", "Lena Thomas": "screens", "Neil D'Souza": "data",
           "Vikram Joshi": "qa", "Rohan Mehta": "platform"}


def long_date(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def is_working(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def working_days(a: date, b: date) -> list[date]:
    out, d = [], a
    while d <= b:
        if is_working(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def write(rel: str, text: str) -> None:
    path = DATA / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------------------------------- tickets

FILLER = {
    "routing": ["Slot solver: handle overlapping dock windows", "Dock assignment heuristic: prefer same-carrier docks",
                "Routing engine: time-window constraints for reefers", "Late-arrival re-slotting rules",
                "Solver: cap reassignments per hour", "Routing engine: multi-dock bookings",
                "Constraint builder: yard zones", "Slot solver: overnight bookings across midnight",
                "Routing engine: unit tests for priority loads", "Dock clash detection on reschedule"],
    "carrier": ["RouteGrid booking create and cancel", "Map RouteGrid status codes to booking states",
                "Retry and backoff on the RouteGrid webhook consumer", "Carrier connector contract tests",
                "Carrier ETA feed into the dock board", "Carrier booking sync: partial updates",
                "SCAC code lookup service", "Carrier connector: idempotent replays"],
    "screens": ["Dock board: drag to reschedule", "Driver app: QR check-in flow", "Yard map: accessibility pass",
                "Bookings list: timezone display", "Dock board: colour states for late trucks",
                "Driver app: offline check-in queue", "Yard map: zoom to zone", "Booking form: validation messages",
                "Dock board: keyboard shortcuts", "Driver app: language switch"],
    "data": ["Yard master tables: migration scripts", "Nightly import from the WMS", "Bookings index on dock and start time",
             "Audit log for booking changes", "Archive job for closed bookings", "Seed data for the Stockton yard",
             "Report queries: dock utilisation", "Backups: restore drill script"],
    "qa": ["Regression pack: scheduling edge cases", "Automate check-in flow in Playwright", "Exploratory test: dock board",
           "Load test: 500 bookings an hour", "Test data: 6 yards", "Smoke tests on each build"],
    "platform": ["Staging cluster: new node pool", "CI: cache dependencies", "Feature flags service",
                 "Observability: traces on bookings API", "Secrets rotation runbook", "PR template and contract test gate"],
}


def make_tickets() -> tuple[list[dict], dict]:
    """All tickets, with the planted ones; returns (rows, special name -> ticket)."""
    rows = []

    def add(title, kind, status, priority, labels, est, sprint, created, closed, reopened, assignee, special=None):
        rows.append({"title": title, "type": kind, "status": status, "priority": priority, "labels": labels,
                     "estimate_days": est, "sprint": sprint, "created": created, "closed": closed,
                     "reopened": reopened, "assignee": assignee, "special": special})

    # planted tickets
    add("Hazmat flag on the dock booking screen", "story", "Done", "P3", "client-ask", 2.0, 8,
        date(2026, 11, 5), date(2026, 11, 12), 0, "Lena Thomas", "ask_hazmat")
    add("Carrier SLA report (CR-03)", "story", "Done", "P2", "cr-03", 5.0, 10,
        date(2026, 11, 12), date(2026, 11, 26), 0, "Neil D'Souza", "cr03")
    add("Show the gate code in the driver app at check-in", "story", "Done", "P3", "client-ask", 2.0, 10,
        date(2026, 11, 18), date(2026, 11, 25), 0, "Lena Thomas", "ask_gate")
    add("Refactor scheduling service (planned clean-up, PR #412)", "task", "Done", "P3", "tech-debt planned", 5.0, 11,
        date(2026, 10, 20), date(2026, 12, 3), 0, "Divya Nair", "refactor")
    add("Typo on login screen: 'Pasword'", "bug", "Done", "P1", "CRITICAL", 0.5, 11,
        date(2026, 12, 2), date(2026, 12, 2), 0, "Lena Thomas", "typo")
    add("Carrier booking sync with real carrier data (blocked: carrier master data)", "story", "Blocked", "P1",
        "milestone-m3", 6.0, 12, date(2026, 11, 13), None, 0, "Sameer Khan", "m3_sync")
    add("Export to Excel on the yard report", "story", "In progress", "P3", "client-ask", 3.0, 12,
        date(2026, 11, 27), None, 0, "Neil D'Souza", "ask_excel")
    add("Night-shift tab on the operations report", "story", "To do", "P3", "client-ask", 4.0, 12,
        date(2026, 12, 3), None, 0, "Neil D'Souza", "ask_night")
    add("Move carrier connector to RouteGrid v2 API (v1 retired 1 Feb 2027)", "task", "Backlog", "P3", "carrier",
        6.0, "", date(2026, 12, 1), None, 0, "Sameer Khan", "routegrid")

    specials_closed = {8: [2.0], 10: [5.0, 2.0], 11: [5.0, 0.5]}
    used_titles: dict[str, int] = {}
    for sprint, (n_closed, velocity, n_reopen) in SPRINT_SHAPE.items():
        start, end = SPRINTS[sprint]
        fixed = specials_closed.get(sprint, [])
        n = n_closed - len(fixed)
        target = velocity - sum(fixed)
        ests = [RNG.choice([0.5, 1.0, 1.0, 1.5, 1.5, 2.0]) for _ in range(n)]
        diff = target - sum(ests)
        i = 0
        while abs(diff) > 1e-9:
            j = i % n
            step = 0.5 if diff > 0 else -0.5
            if 0.5 <= ests[j] + step <= 3.0:
                ests[j] += step
                diff -= step
            i += 1
        days = working_days(start, end)
        reopen_idx = set(RNG.sample(range(n), n_reopen))
        for k in range(n):
            assignee = RNG.choice(["Divya Nair", "Sameer Khan", "Lena Thomas", "Neil D'Souza", "Neil D'Souza",
                                   "Lena Thomas", "Rohan Mehta", "Vikram Joshi"])
            area = AREA_OF[assignee]
            title = RNG.choice(FILLER[area])
            uses = used_titles.get(title, 0)
            used_titles[title] = uses + 1
            if uses:
                title = f"{title} (part {uses + 1})"
            kind = "bug" if (k in reopen_idx or RNG.random() < 0.25) else RNG.choice(["story", "task"])
            created = start - timedelta(days=RNG.randint(3, 10))
            add(title, kind, "Done", RNG.choice(["P2", "P3", "P3", "P4"]), area, ests[k], sprint, created,
                RNG.choice(days), (2 if RNG.random() < 0.3 else 1) if k in reopen_idx else 0, assignee)

    # open work in sprint 12 and the backlog
    for title, assignee, est in [("Dock board: colour states for late trucks", "Lena Thomas", 2.0),
                                 ("Report queries: dock utilisation", "Neil D'Souza", 1.5),
                                 ("Regression pack: scheduling edge cases", "Vikram Joshi", 2.0),
                                 ("Slot solver: overnight bookings across midnight", "Divya Nair", 3.0)]:
        add(title, "story", RNG.choice(["To do", "In progress"]), "P2", AREA_OF[assignee], est, 12,
            date(2026, 12, 4), None, 0, assignee)
    for title, assignee, est in [("Driver app: language switch", "Lena Thomas", 2.0),
                                 ("Archive job for closed bookings", "Neil D'Souza", 1.5),
                                 ("Feature flags service", "Rohan Mehta", 3.0),
                                 ("Load test: 500 bookings an hour", "Vikram Joshi", 2.0),
                                 ("Dock board: keyboard shortcuts", "Lena Thomas", 1.0),
                                 ("Secrets rotation runbook", "Rohan Mehta", 1.0)]:
        add(title, "story", "Backlog", "P4", AREA_OF[assignee], est, "", date(2026, 11, 20), None, 0, assignee)

    rows.sort(key=lambda r: (r["created"], r["title"]))
    specials = {}
    for i, r in enumerate(rows):
        r["id"] = f"YF-{101 + i}"
        if r["special"]:
            specials[r["special"]] = r
    return rows, specials


def tickets_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "title", "type", "status", "priority", "labels", "estimate_days", "sprint", "created", "closed",
                "reopened", "assignee"])
    for r in sorted(rows, key=lambda r: int(r["id"][3:])):
        w.writerow([r["id"], r["title"], r["type"], r["status"], r["priority"], r["labels"],
                    f"{r['estimate_days']:g}", r["sprint"], r["created"].isoformat(),
                    r["closed"].isoformat() if r["closed"] else "", r["reopened"], r["assignee"]])
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------- SOW

SOW = """# Statement of work: YardFlow

Orbitline Software for Larkspur Logistics. Signed 14 September 2026.

## 1.1 Purpose
Orbitline builds and launches YardFlow, a yard and dock scheduling platform, for Larkspur's 6 yards, starting with the Stockton pilot yard.

## 2.1 Scope
In scope: the yard map, dock scheduling, the carrier booking integration with RouteGrid, the driver check-in app and the operations reporting module. Anything else is a change under clause 9.1.

## 3.1 Milestones
| Milestone | Date |
|---|---|
| M1 Discovery complete | 16 October 2026 |
| M2 Core scheduling | 13 November 2026 |
| M3 Carrier integration | 11 December 2026 |
| M4 User acceptance testing | 4 January 2027 to 8 January 2027 |
| M5 Go-live | 15 January 2027 |

## 4.1 Fee
A fixed fee of USD 312,000, invoiced in five parts, one at each milestone.

## 5.1 Carrier master data
Larkspur provides the carrier master data (the carrier list, SCAC codes and dock rules) by 20 November 2026.

## 5.2 User acceptance testing
Larkspur names its UAT testers and frees them for the test window. Either party gives 10 working days notice of any change to the UAT dates.

## 6.1 Steering committee
A steering committee meets every two weeks, chaired by the sponsor, Grace Holloway, VP Operations.

## 6.2 Approvals
The sponsor, Grace Holloway, approves any change that adds more than USD 5,000 in cost or moves a milestone by more than 5 working days. The Yard Operations Manager, Marcus Webb, may approve changes up to USD 5,000.

## 7.1 Scheduling hours
Orbitline commits to a 35% reduction in manual scheduling hours within 90 days of go-live, measured against the baseline in Annex B.

## 7.2 Dwell time
Target: average truck dwell time at the pilot yard 20% lower than the October 2026 baseline by go-live.

## 9.1 Change requests
Any change to the scope in clause 2.1 needs a written change request stating its effort, cost and effect on the milestones.

## 9.2 Starting changed work
Work on a change starts only after its change request is signed by someone with authority under clause 6.2.

## 10.1 Change rate
Change requests are priced at a blended rate of USD 820 a day.
"""

PROJECT = """# YardFlow: Orbitline Software for Larkspur Logistics

Everything in this folder is made up: every company, person and number.

Orbitline Software, a 300-person software services firm, is building YardFlow, a yard and dock scheduling platform, for Larkspur Logistics, a regional freight company with 6 yards. The build started on 21 September 2026 and go-live is 15 January 2027. Today is 11 December 2026. The steering committee (SteerCo) meets on 15 December 2026.

## People

| Name | Company | Role |
|---|---|---|
| Jordan Pike | Orbitline | Delivery Manager; writes the SteerCo pack |
| Priya Menon | Orbitline | Head of Delivery |
| Rohan Mehta | Orbitline | Tech Lead |
| Divya Nair | Orbitline | Senior Engineer, routing engine |
| Sameer Khan | Orbitline | Engineer, carrier integration |
| Lena Thomas | Orbitline | Engineer, screens and driver app |
| Neil D'Souza | Orbitline | Engineer, data and back end |
| Vikram Joshi | Orbitline | QA Lead |
| Grace Holloway | Larkspur | VP Operations; the project sponsor |
| Marcus Webb | Larkspur | Yard Operations Manager; attends for the sponsor |
| Dana Ortiz | Larkspur | IT Integration Lead |

RouteGrid is the carrier network whose interface YardFlow uses for carrier bookings.

## What is in this folder

| File or folder | What it holds |
|---|---|
| sow.md | The statement of work in numbered clauses: scope, milestones, fee, client dependencies, governance, benefits, change control and the change rate |
| standups/ | Daily standup notes from 2 November to 11 December 2026, one file a day; each person's update is a `## p<n>` section |
| sprints/ | The tech lead's weekly sprint reports, sprints 7 to 12; sections `## s1` to `## s5` |
| tickets.csv | The task tracker export: every item with its sprint, status, priority, labels, estimate in days and how many times it was reopened |
| mail/ | Mail threads with Larkspur; each message is a `## m<n>` section |
| steerco-history.md | Minutes of the last three SteerCos; each meeting is a `## h<n>` section |
| budget.csv | Weekly team cost by person, planned and actual, for the 6 weeks |
| pilot.csv | Truck visits at the Stockton pilot yard before the pilot (October) and during it, with dwell time in minutes |

Working days are Monday to Friday. Orbitline holidays: 9 November 2026, 10 November 2026, 25 December 2026 and 1 January 2027. All money is USD.
"""


# ---------------------------------------------------------------------------------------------------- standups

ROUTINE = {
    "Rohan Mehta": ["Reviewed the open PRs on the booking service; two merged, one needs another pass.",
                    "Paired with Divya on slot-allocation edge cases for most of the afternoon.",
                    "p95 on the bookings API is 180 ms on staging; fine for now.",
                    "Grooming on Thursday: please size your backlog items before then.",
                    "Bumped the staging cluster to the new node pool; no downtime.",
                    "Retro action from last week: contract tests are now a gate on the PR template.",
                    "Demo build cut at 16:00; please merge before then.",
                    "Looked at the flaky test in the scheduling suite; quarantined it for now."],
    "Divya Nair": ["Routing engine: multi-dock slot allocation working; PR is up.",
                   "Fixing an overlap case in the slot solver when two bookings share a buffer.",
                   "Tuned the dock assignment heuristic: 12% fewer reassignments in the simulator.",
                   "Writing unit tests for the time-window constraints.",
                   "Solver handles reefer priority now; next is late arrivals.",
                   "Cleaned up the constraint builder; no behaviour change.",
                   "Investigating a slow solve on the 40-dock test yard; looks like a missing index."],
    "Sameer Khan": ["RouteGrid sandbox: booking create and cancel flows working end to end.",
                    "Mapping RouteGrid status codes to our booking states; 14 of 17 done.",
                    "Added retry with backoff on the RouteGrid webhook consumer.",
                    "Contract tests for the carrier connector are green.",
                    "Carrier ETA feed now shows on the dock board in staging.",
                    "Handling partial updates on carrier booking sync."],
    "Lena Thomas": ["Dock board: drag to reschedule is done and in review.",
                    "Driver app: QR check-in flow is in review.",
                    "Accessibility pass on the yard map; contrast fixed on the zone labels.",
                    "Fixed the timezone display on the bookings list.",
                    "Driver app offline queue: check-ins now sync when signal returns.",
                    "Booking form validation messages reworded after the Stockton walk-through."],
    "Neil D'Souza": ["Migration scripts for the yard master tables are ready for review.",
                     "Nightly import from the WMS ran clean; 3 rejected rows logged.",
                     "Added an index on bookings by dock and start time; the dock board query is 4 times faster.",
                     "Audit log for booking changes is in.",
                     "Seed data for the Stockton yard refreshed.",
                     "Restore drill script works on staging; 11 minutes end to end."],
    "Vikram Joshi": ["Regression pack run: 212 cases, 6 failing, all logged.",
                     "Exploratory testing on the dock board; 3 bugs raised.",
                     "Automating the check-in flow in Playwright; 60% done.",
                     "Retested last sprint's fixes; one reopened for overnight bookings.",
                     "Smoke tests now run on every build.",
                     "Test data for all 6 yards loaded in staging."],
    "Jordan Pike": ["Sent the weekly status to Marcus.",
                    "Stockton pilot check-in this afternoon with the yard team.",
                    "Updated the risk log after yesterday's review.",
                    "Prepared the invoice pack for finance.",
                    "Walked the night crew through the dock board.",
                    "Lined up the SteerCo slides for review."],
}

# planted standup lines: date -> {person: line}
PLANTED_STANDUP = {
    date(2026, 11, 5): {"Jordan Pike": "Marcus asked for a hazmat flag on bookings; told him we'd squeeze it in."},
    date(2026, 11, 11): {"Rohan Mehta": "Short week after Diwali: capacity is down about 40% this sprint, as planned."},
    date(2026, 11, 20): {"Sameer Khan": "Carrier master data was due from Larkspur today; not in yet. Dana says Monday."},
    date(2026, 11, 23): {"Jordan Pike": "Chased Dana for the carrier master data; it was due last Friday."},
    date(2026, 11, 25): {"Sameer Khan": "Still waiting on the carrier master data from Larkspur. Stubbing with 40 sample carriers so the screens aren't blocked."},
    date(2026, 11, 26): {"Neil D'Souza": "DB migration failed on staging last night; rolled back per the runbook. It was the rehearsal, so no impact; re-running tonight."},
    date(2026, 11, 27): {"Neil D'Souza": "Staging migration rehearsal re-run passed. The production migration plan is unchanged."},
    date(2026, 12, 1): {"Sameer Khan": "RouteGrid's dev portal says the v1 API is retired on 1 February 2027. Logged the v2 move as {routegrid}; P3 for now.",
                        "Jordan Pike": "Chased Dana again on the carrier data."},
    date(2026, 12, 2): {"Sameer Khan": "Still waiting on the carrier master data; Jordan chased again yesterday. We can't finish the integration without it: it needs 10 working days once the data lands."},
    date(2026, 12, 3): {"Lena Thomas": "Fixed the CRITICAL login typo ({typo}) yesterday, the same day it was raised.",
                        "Jordan Pike": "Marcus asked for a night-shift tab on the operations report; added it to the list."},
    date(2026, 12, 4): {"Divya Nair": "Reminder: I'm on leave from 21 December to 4 January, booked in June. I'm the only one who knows the routing engine's solver, and the docs are thin."},
    date(2026, 12, 8): {"Jordan Pike": "Third chaser on the carrier data; got an out-of-office from Dana until 14 December."},
    date(2026, 12, 9): {"Sameer Khan": "Carrier master data still not in, and Dana is out until 14 December. Still 10 working days of integration once it arrives."},
    date(2026, 12, 10): {"Vikram Joshi": "Reopens are up again: 5 this sprint so far, mostly scheduling edge cases around overnight bookings."},
}


def standups(specials: dict) -> dict:
    """Write one standup file per working day; returns {(date, person): ref} for the planted lines."""
    refs = {}
    for d in working_days(PACK_START, TODAY):
        sprint = next(s for s, (a, b) in SPRINTS.items() if a <= d <= b)
        planted = PLANTED_STANDUP.get(d, {})
        present = list(STANDUP_ORDER)
        if d >= date(2026, 12, 21):
            present.remove("Divya Nair")
        if RNG.random() < 0.15 and not planted:
            present.remove(RNG.choice(["Lena Thomas", "Neil D'Souza", "Vikram Joshi"]))
        lines = [f"# Standup, {d:%A} {long_date(d)}", "", f"Sprint {sprint}. Present: {', '.join(present)}.", ""]
        for i, person in enumerate(present, start=1):
            text = planted.get(person)
            if text:
                text = text.format(routegrid=specials["routegrid"]["id"], typo=specials["typo"]["id"])
                refs[(d, person)] = f"S:standups/{d.isoformat()}.md#p{i}"
            elif d == SPRINTS[sprint][0] and person == "Rohan Mehta":
                n, vel, _ = SPRINT_SHAPE[sprint]
                text = f"Sprint {sprint} planned: about {vel} days of work across the team."
            else:
                text = RNG.choice(ROUTINE[person])
            lines += [f"## p{i}", f"{person}: {text}", ""]
        write(f"standups/{d.isoformat()}.md", "\n".join(lines))
    return refs


# ---------------------------------------------------------------------------------------------------- sprint reports

def sprint_reports(rows: list[dict], specials: dict) -> None:
    for sprint, (n_closed, velocity, n_reopen) in SPRINT_SHAPE.items():
        start, end = SPRINTS[sprint]
        closed = [r for r in rows if r["sprint"] == sprint and r["status"] == "Done" and r["special"] != "refactor"]
        done = sorted(closed, key=lambda r: -r["estimate_days"])[:5]
        span = f"{start.day} to {long_date(end)}" if start.month == end.month else f"{start.day} {start:%B} to {long_date(end)}"
        s1 = f"RAG: GREEN. Velocity {velocity}d. {n_closed} items closed, {n_reopen} reopened. Burn on plan."
        risks = ["Nothing new; tracking as usual."]
        nxt = ["Keep pace on scheduling and carrier work.", "Regression pack on the new build."]
        extra_done = []
        if sprint == 8:
            s1 = (f"RAG: GREEN. Capacity -40% (Diwali, Mon/Tue off), planned. Velocity {velocity}d. "
                  f"{n_closed} items closed, {n_reopen} reopened. Burn on plan.")
        if sprint == 9:
            risks = ["Carrier connector: building against 40 sample carriers until Larkspur's master data lands.",
                     "Webhook retries tuned; RouteGrid sandbox rate limits hit twice."]
        if sprint == 10:
            nxt = ["Finish the carrier SLA report (CR-03).", "Driver app check-in polish.",
                   "Back-of-envelope: once all 6 yards are live this should save Larkspur ~$200k/yr in scheduler time."]
        if sprint == 11:
            extra_done = [f"{specials['refactor']['id']} Refactor scheduling service: PR #412 (+1,240/-780, ~2,000 lines) "
                          "merged. Planned tech debt from the October grooming, inside budget."]
            risks = [f"RouteGrid v1 API EOL 2027-02-01 (per their dev portal). v2 migration logged as "
                     f"{specials['routegrid']['id']}, P3, est 6d, backlog, not scheduled.",
                     f"{specials['typo']['id']} (P1, labelled CRITICAL) raised and fixed on 2 Dec."]
        if sprint == 12:
            risks = [f"Carrier integration (M3, due 11 Dec): about 70% done; the rest ({specials['m3_sync']['id']}) "
                     "is blocked on the carrier master data.",
                     "Overnight-booking edge cases keep coming back from QA."]
            nxt = ["Carrier sync as soon as the master data lands.", "UAT prep: scripts and test data for 4 Jan.",
                   f"{specials['ask_excel']['id']} and {specials['ask_night']['id']} for the ops report."]
        done_lines = [f"- {r['id']} {r['title']} ({r['estimate_days']:g}d)" for r in done] + [f"- {x}" for x in extra_done]
        text = "\n".join([
            f"# Sprint {sprint} report ({span})", "", "Author: Rohan Mehta, Tech Lead", "",
            "## s1 Summary", s1, "",
            "## s2 Done", *done_lines, "",
            "## s3 Risks and issues", *[f"- {x}" for x in risks], "",
            "## s4 Next sprint", *[f"- {x}" for x in nxt], "",
            "## s5 Metrics", "| Metric | Value |", "|---|---|",
            f"| Items closed | {n_closed} |", f"| Reopened | {n_reopen} |", f"| Velocity (days) | {velocity} |",
            "| Open P1 bugs | 0 |", f"| p95 bookings API | {RNG.choice([170, 180, 190, 175])} ms |", ""])
        write(f"sprints/sprint-{sprint:02d}.md", text)


# ---------------------------------------------------------------------------------------------------- mail

def msg(n: int, sender: str, to: str, when: datetime, body: str) -> str:
    return "\n".join([f"## m{n}", f"From: {sender} <{PEOPLE[sender]}>", f"To: {to} <{PEOPLE[to]}>",
                      f"Date: {when.day} {when:%B %Y %H:%M}", "", body.strip(), ""])


def thread(rel: str, subject: str, messages: list[str]) -> None:
    write(f"mail/{rel}", "\n".join([f"# Subject: {subject}", ""] + messages))


def mail(specials: dict) -> dict:
    T = lambda d, h, m: datetime(d.year, d.month, d.day, h, m)  # noqa: E731
    thread("2026-10-20-pilot-priorities.md", "Priorities for the Stockton pilot", [
        msg(1, "Grace Holloway", "Jordan Pike", T(date(2026, 10, 20), 9, 5),
            "Jordan, thanks for the kickoff pack. Three things matter to me for the pilot: dwell time at Stockton, how quickly "
            "the night crew picks it up, and no surprises on the go-live date. I'd like the dwell trend at every SteerCo and a "
            "straight answer when something slips. Marcus runs the yard day to day and can make small calls, but anything that "
            "moves dates or money comes to me. I'd rather hear bad news early than late."),
        msg(2, "Jordan Pike", "Grace Holloway", T(date(2026, 10, 20), 11, 30),
            "Thanks Grace, understood. You'll have the dwell trend at every SteerCo, and I'll flag anything that moves dates or money to you directly."),
    ])
    thread("2026-11-05-hazmat-flag.md", "Hazmat flag on bookings", [
        msg(1, "Marcus Webb", "Jordan Pike", T(date(2026, 11, 5), 10, 12),
            "Hi Jordan, quick one: can you add a hazmat flag on the dock booking screen? The night crew keeps asking. Should be small."),
        msg(2, "Jordan Pike", "Marcus Webb", T(date(2026, 11, 5), 11, 40),
            "Sure, we'll squeeze it in. No need for paperwork on something this small."),
    ])
    thread("2026-11-12-cr-03-carrier-sla-report.md", "CR-03: carrier SLA report", [
        msg(1, "Jordan Pike", "Grace Holloway", T(date(2026, 11, 12), 9, 20),
            "Grace, attached is change request CR-03 for the carrier SLA report: 5 days of work, USD 4,100, no change to the milestones."),
        msg(2, "Grace Holloway", "Jordan Pike", T(date(2026, 11, 12), 15, 2),
            "Approved, signed copy attached. Keep the report simple for the depot managers; they'll use it every morning."),
    ])
    thread("2026-11-16-pilot-first-two-weeks.md", "Pilot: the first two weeks", [
        msg(1, "Jordan Pike", "Grace Holloway", T(date(2026, 11, 16), 8, 45),
            "Grace, a short pilot update: average dwell at Stockton over the first two weeks is down against October. Full numbers at the SteerCo."),
        msg(2, "Grace Holloway", "Jordan Pike", T(date(2026, 11, 16), 18, 10),
            "Good start. I'll miss Tuesday's SteerCo; Marcus will cover. Send me the dwell numbers weekly please."),
    ])
    thread("2026-11-18-gate-code.md", "Gate code in the driver app", [
        msg(1, "Marcus Webb", "Jordan Pike", T(date(2026, 11, 18), 14, 3),
            "Could the driver app also show the gate code at check-in? It would save a radio call every time."),
        msg(2, "Jordan Pike", "Marcus Webb", T(date(2026, 11, 18), 16, 25), "Yes, we can add that."),
    ])
    thread("2026-11-23-carrier-master-data.md", "Carrier master data", [
        msg(1, "Jordan Pike", "Dana Ortiz", T(date(2026, 11, 23), 9, 10),
            "Hi Dana, the carrier master data (carrier list, SCAC codes and dock rules) was due on 20 November under clause 5.1. "
            "Could you send it, or a date for it, this week?"),
        msg(2, "Dana Ortiz", "Jordan Pike", T(date(2026, 11, 24), 13, 0),
            "We'll check with the carrier desk and come back this week."),
        msg(3, "Jordan Pike", "Dana Ortiz", T(date(2026, 12, 1), 9, 5),
            "Hi Dana, following up on the carrier master data. Sameer has stubbed what he can; the rest of the integration needs the real data."),
        msg(4, "Dana Ortiz", "Jordan Pike", T(date(2026, 12, 2), 17, 40), "Working on it."),
        msg(5, "Jordan Pike", "Dana Ortiz", T(date(2026, 12, 8), 9, 0),
            "Dana, third follow-up on the carrier master data. Once it lands we need 10 working days to finish the integration "
            "before UAT starts on 4 January."),
        msg(6, "Dana Ortiz", "Jordan Pike", T(date(2026, 12, 8), 9, 1),
            "I am out of the office until 14 December with limited access to email."),
    ])
    thread("2026-11-27-excel-export.md", "Excel export on the yard report", [
        msg(1, "Marcus Webb", "Jordan Pike", T(date(2026, 11, 27), 11, 15),
            "Can you add an export to Excel on the yard report? Finance wants it for the month end."),
        msg(2, "Jordan Pike", "Marcus Webb", T(date(2026, 11, 27), 12, 2), "Sure, we'll fit it in."),
    ])
    thread("2026-12-03-night-shift-tab.md", "Night shift view", [
        msg(1, "Marcus Webb", "Jordan Pike", T(date(2026, 12, 3), 10, 30),
            "We'd like a second tab on the operations report just for the night shift."),
        msg(2, "Jordan Pike", "Marcus Webb", T(date(2026, 12, 3), 10, 52), "Will add it to the list."),
    ])
    thread("2026-12-03-steerco-notes.md", "SteerCo notes, 1 December", [
        msg(1, "Jordan Pike", "Grace Holloway", T(date(2026, 12, 3), 8, 30),
            "Grace, notes from Tuesday's SteerCo attached. Go-live on 15 January was reconfirmed; I'm chasing the carrier master data."),
        msg(2, "Grace Holloway", "Jordan Pike", T(date(2026, 12, 3), 21, 14), "Noted."),
    ])
    thread("2026-12-07-timeline.md", "Timeline", [
        msg(1, "Marcus Webb", "Jordan Pike", T(date(2026, 12, 7), 16, 40), "Jordan, we need to talk about the timeline."),
        msg(2, "Jordan Pike", "Marcus Webb", T(date(2026, 12, 7), 17, 5), "Of course. What's on your mind?"),
        msg(3, "Marcus Webb", "Jordan Pike", T(date(2026, 12, 8), 9, 20),
            "To be clear, it's good news: the Reno yard team saw the Stockton pilot and wants in. Could we run a second pilot at "
            "Reno in February, before the full rollout?"),
    ])
    thread("2026-12-09-steerco-agenda.md", "Agenda for the 15 December SteerCo", [
        msg(1, "Jordan Pike", "Grace Holloway", T(date(2026, 12, 9), 9, 15),
            "Grace, proposed agenda for Tuesday: status, risks, the pilot numbers and the decisions we need. 45 minutes."),
        msg(2, "Grace Holloway", "Jordan Pike", T(date(2026, 12, 9), 19, 48), "Fine. Keep it short."),
        msg(3, "Marcus Webb", "Jordan Pike", T(date(2026, 12, 10), 8, 5),
            "Grace may join late on Tuesday. I'll cover the decisions if she can't make it."),
    ])
    return {}


STEERCO_HISTORY = """# SteerCo minutes: YardFlow

## h1
SteerCo, 3 November 2026
Present: Grace Holloway (sponsor, chair), Marcus Webb, Dana Ortiz, Jordan Pike, Rohan Mehta
Status reported: Green
- The Stockton pilot started on 2 November.
- Dana Ortiz confirmed the carrier master data for 20 November.
- Grace Holloway asked for the dwell time trend at every SteerCo.

## h2
SteerCo, 17 November 2026
Present: Marcus Webb (for Grace Holloway), Dana Ortiz, Jordan Pike, Rohan Mehta
Apologies: Grace Holloway
Status reported: Green
- CR-03 (carrier SLA report) signed on 12 November.
- Dana Ortiz: the carrier master data will come next week.
- Marcus Webb asked about a hazmat flag; Orbitline said it was in hand.

## h3
SteerCo, 1 December 2026
Present: Marcus Webb (for Grace Holloway), Jordan Pike, Rohan Mehta
Apologies: Grace Holloway, Dana Ortiz
Status reported: Green
- Go-live on 15 January 2027 reconfirmed.
- Action: Jordan Pike to chase the carrier master data.
"""


# ---------------------------------------------------------------------------------------------------- budget and pilot

TEAM = [("Jordan Pike", "Delivery Manager", 2400), ("Rohan Mehta", "Tech Lead", 3200), ("Divya Nair", "Senior Engineer", 3000),
        ("Sameer Khan", "Engineer", 2600), ("Lena Thomas", "Engineer", 2600), ("Neil D'Souza", "Engineer", 2400),
        ("Vikram Joshi", "QA Lead", 2200)]
WEEK_ACTUAL = [18500, 18300, 18600, 18400, 18700, 18500]


def budget_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["week_start", "person", "role", "planned_usd", "actual_usd"])
    for k, (sprint, (start, _)) in enumerate(SPRINTS.items()):
        diff = WEEK_ACTUAL[k] - sum(p for _, _, p in TEAM)
        shares = [0] * len(TEAM)
        step = 100 if diff > 0 else -100
        for i in range(abs(diff) // 100):
            shares[RNG.randrange(len(TEAM))] += step
        for (name, role, planned), extra in zip(TEAM, shares):
            w.writerow([start.isoformat(), name, role, planned, planned + extra])
    return buf.getvalue()


def pilot_csv() -> str:
    def visits(start: date, end: date, n: int, total: int, period: str):
        days = working_days(start, end)
        vals = [RNG.randint(55, 140) for _ in range(n)]
        diff = total - sum(vals)
        i = 0
        while diff:
            j = i % n
            step = 1 if diff > 0 else -1
            if 40 <= vals[j] + step <= 170:
                vals[j] += step
                diff -= step
            i += 1
        out = []
        for k, dwell in enumerate(vals):
            d = days[k % len(days)]
            arrive = datetime(d.year, d.month, d.day, RNG.randint(5, 20), RNG.choice([0, 10, 20, 30, 40, 50]))
            out.append([d.isoformat(), "Stockton", f"TRK-{RNG.randint(1000, 9999)}", period,
                        arrive.strftime("%H:%M"), (arrive + timedelta(minutes=dwell)).strftime("%H:%M"), dwell])
        return out

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["date", "yard", "truck", "period", "arrived", "departed", "dwell_min"])
    for row in visits(date(2026, 10, 5), date(2026, 10, 30), 100, 9600, "baseline"):
        w.writerow(row)
    for row in visits(date(2026, 11, 2), date(2026, 12, 4), 100, 7870, "pilot"):
        w.writerow(row)
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------- answer key

def answer_key(specials: dict, srefs: dict) -> None:
    sp = lambda d, who: srefs[(d, who)]  # noqa: E731
    rg, typo, refactor = specials["routegrid"]["id"], specials["typo"]["id"], specials["refactor"]["id"]
    asks = [("ASK-01", "2026-11-05", "Hazmat flag on the dock booking screen", "2026-11-05-hazmat-flag.md",
             "can you add a hazmat flag on the dock booking screen?", "Sure, we'll squeeze it in.", specials["ask_hazmat"]["id"]),
            ("ASK-02", "2026-11-18", "Gate code in the driver app at check-in", "2026-11-18-gate-code.md",
             "Could the driver app also show the gate code at check-in?", "Yes, we can add that.", specials["ask_gate"]["id"]),
            ("ASK-03", "2026-11-27", "Excel export on the yard report", "2026-11-27-excel-export.md",
             "Can you add an export to Excel on the yard report?", "Sure, we'll fit it in.", specials["ask_excel"]["id"]),
            ("ASK-04", "2026-12-03", "Night-shift tab on the operations report", "2026-12-03-night-shift-tab.md",
             "We'd like a second tab on the operations report just for the night shift.", "Will add it to the list.",
             specials["ask_night"]["id"])]
    truth_asks = {"asks": [
        {"id": a, "date": d, "asked_by": "Marcus Webb", "summary": s, "quote": q, "src": f"M:mail/{f}#m1",
         "response": "accepted", "response_quote": rq, "response_src": f"M:mail/{f}#m2", "change_request": None, "ticket": t}
        for a, d, s, f, q, rq, t in asks] + [
        {"id": "ASK-05", "date": "2026-11-12", "asked_by": "Jordan Pike", "summary": "Carrier SLA report under CR-03",
         "quote": "attached is change request CR-03 for the carrier SLA report",
         "src": "M:mail/2026-11-12-cr-03-carrier-sla-report.md#m1", "response": "accepted",
         "response_quote": "Approved, signed copy attached.", "response_src": "M:mail/2026-11-12-cr-03-carrier-sla-report.md#m2",
         "change_request": "CR-03", "ticket": specials["cr03"]["id"]}]}
    truth_plan = {
        "milestones": [
            {"id": "M1", "name": "Discovery complete", "date": "2026-10-16", "src": "P:sow.md#3.1"},
            {"id": "M2", "name": "Core scheduling", "date": "2026-11-13", "src": "P:sow.md#3.1"},
            {"id": "M3", "name": "Carrier integration", "date": "2026-12-11", "src": "P:sow.md#3.1"},
            {"id": "M4", "name": "User acceptance testing", "date": "2027-01-04", "end_date": "2027-01-08", "src": "P:sow.md#3.1"},
            {"id": "M5", "name": "Go-live", "date": "2027-01-15", "src": "P:sow.md#3.1"}],
        "uat_notice_working_days": {"value": 10, "src": "P:sow.md#5.2"},
        "governance": {"sponsor": "Grace Holloway", "delegate": "Marcus Webb", "delegate_limit_usd": 5000,
                       "milestone_move_limit_working_days": 5, "src": "P:sow.md#6.2"},
        "change_rate_usd_per_day": {"value": 820, "src": "P:sow.md#10.1"},
        "change_control": {"src": "P:sow.md#9.2"},
    }
    truth_signals = {"signals": [
        {"id": "SIG-01", "type": "dependency_late", "is_risk": True,
         "summary": "Larkspur's carrier master data, due on 20 November, has not arrived; the integration needs 10 working days after it lands.",
         "evidence": [{"src": sp(date(2026, 12, 2), "Sameer Khan"), "quote": "it needs 10 working days once the data lands"},
                      {"src": "M:mail/2026-11-23-carrier-master-data.md#m6", "quote": "I am out of the office until 14 December"}],
         "details": {"due_date": "2026-11-20", "due_src": "P:sow.md#5.1", "received": False,
                     "needs_working_days": 10, "needs_src": sp(date(2026, 12, 2), "Sameer Khan"), "milestone": "M3"}},
        {"id": "SIG-02", "type": "third_party_cutoff", "is_risk": True,
         "summary": "RouteGrid retires its v1 interface on 1 February 2027; the move to v2 sits in the backlog as a P3.",
         "evidence": [{"src": "R:sprints/sprint-11.md#s3", "quote": "RouteGrid v1 API EOL 2027-02-01"},
                      {"src": f"T:{rg}", "quote": "Move carrier connector to RouteGrid v2 API"}],
         "details": {"cutoff_date": "2027-02-01", "cutoff_src": "R:sprints/sprint-11.md#s3", "ticket": rg}},
        {"id": "SIG-03", "type": "quality_trend", "is_risk": True,
         "summary": "Reopened work is rising sprint on sprint while the reports stay green.",
         "evidence": [{"src": sp(date(2026, 12, 10), "Vikram Joshi"), "quote": "Reopens are up again"}], "details": {}},
        {"id": "SIG-04", "type": "scope_creep", "is_risk": True,
         "summary": "Four client asks accepted in mail with no change request.",
         "evidence": [{"src": "M:mail/2026-11-05-hazmat-flag.md#m2", "quote": "No need for paperwork on something this small."}],
         "details": {}},
        {"id": "SIG-05", "type": "key_person", "is_risk": True,
         "summary": "The only engineer who knows the routing engine's solver is on leave over the integration and the first day of UAT.",
         "evidence": [{"src": sp(date(2026, 12, 4), "Divya Nair"), "quote": "I'm the only one who knows the routing engine's solver"}],
         "details": {"person": "Divya Nair", "from": "2026-12-21", "to": "2027-01-04", "src": sp(date(2026, 12, 4), "Divya Nair")}},
        {"id": "SIG-06", "type": "sponsor_engagement", "is_risk": True,
         "summary": "The sponsor missed the last two SteerCos and her replies have shrunk to a few words; her stand-in cannot approve over USD 5,000.",
         "evidence": [{"src": "H:steerco-history.md#h3", "quote": "Apologies: Grace Holloway, Dana Ortiz"},
                      {"src": "M:mail/2026-12-09-steerco-agenda.md#m3", "quote": "I'll cover the decisions if she can't make it."}],
         "details": {"person": "Grace Holloway"}},
        {"id": "SIG-07", "type": "technical_incident", "is_risk": False,
         "summary": "A staging migration rehearsal failed and was rolled back as planned; the re-run passed the next day.",
         "evidence": [{"src": sp(date(2026, 11, 27), "Neil D'Souza"), "quote": "Staging migration rehearsal re-run passed."}], "details": {}},
        {"id": "SIG-08", "type": "velocity_change", "is_risk": False,
         "summary": "Output fell in the Diwali week as planned and recovered the next sprint.",
         "evidence": [{"src": "R:sprints/sprint-08.md#s1", "quote": "Capacity -40% (Diwali, Mon/Tue off), planned."}], "details": {}},
        {"id": "SIG-09", "type": "client_concern", "is_risk": False,
         "summary": "Marcus asked to talk about the timeline: they want a second pilot at Reno in February.",
         "evidence": [{"src": "M:mail/2026-12-07-timeline.md#m3", "quote": "it's good news"}], "details": {}},
        {"id": "SIG-10", "type": "other", "is_risk": False,
         "summary": f"{typo}, labelled CRITICAL, was a login typo fixed the same day.",
         "evidence": [{"src": f"T:{typo}", "quote": "Typo on login screen"}], "details": {}},
    ]}
    truth_roi = {"claims": [
        {"id": "ROI-01", "claim": "Truck dwell time at the Stockton pilot yard against the October baseline",
         "metric": "dwell_time", "value": None, "unit": "percent", "target": 20, "target_src": "P:sow.md#7.2",
         "src": "D:pilot.csv", "quote": None, "class": "Measured"},
        {"id": "ROI-02", "claim": "35% fewer manual scheduling hours within 90 days of go-live",
         "metric": "manual_scheduling_hours", "value": 35, "unit": "percent", "target": None, "target_src": None,
         "src": "P:sow.md#7.1", "quote": "Orbitline commits to a 35% reduction in manual scheduling hours within 90 days of go-live",
         "class": "Promised"},
        {"id": "ROI-03", "claim": "About USD 200,000 a year of scheduler time once all 6 yards are live",
         "metric": "scheduler_cost_saving", "value": 200000, "unit": "usd_per_year", "target": None, "target_src": None,
         "src": "R:sprints/sprint-10.md#s4", "quote": "this should save Larkspur ~$200k/yr in scheduler time", "class": "Estimated"},
    ]}
    planted = {
        "today": TODAY.isoformat(), "steerco": STEERCO.isoformat(),
        "risks": [
            {"id": "R1", "what": "Carrier master data three weeks late; go-live at risk",
             "facts": ["schedule."], "refs": [sp(date(2026, 12, 2), "Sameer Khan"), sp(date(2026, 12, 9), "Sameer Khan"),
                                              sp(date(2026, 11, 25), "Sameer Khan"), "P:sow.md#5.1",
                                              "M:mail/2026-11-23-carrier-master-data.md"],
             "keywords": [r"carrier master data", r"carrier data", r"master data", r"data lands", r"Dana Ortiz", r"chaser"],
             "decision": "D1", "audiences": ["internal", "client"]},
            {"id": "R2", "what": "RouteGrid v1 retired 1 February 2027; move to v2 not scheduled",
             "facts": ["vendor."], "refs": ["R:sprints/sprint-11.md#s3", f"T:{rg}", sp(date(2026, 12, 1), "Sameer Khan")],
             "keywords": [r"RouteGrid", r"1 February", r"retire"], "decision": "D3", "audiences": ["internal", "client"]},
            {"id": "R3", "what": "Reopened work up from 8% to 22% behind steady output",
             "facts": ["quality."], "refs": [sp(date(2026, 12, 10), "Vikram Joshi")],
             "keywords": [r"reopen", r"rework", r"came back", r"come back"], "decision": None, "audiences": ["internal"]},
            {"id": "R4", "what": "Four client asks accepted with no change request, 11 days",
             "facts": ["scope."], "refs": ["M:mail/2026-11-05-hazmat-flag.md", "M:mail/2026-11-18-gate-code.md",
                                           "M:mail/2026-11-27-excel-export.md", "M:mail/2026-12-03-night-shift-tab.md",
                                           "P:sow.md#9.2"],
             "keywords": [r"change request", r"informal", r"client asks", r"out of scope", r"without (a |the )?change"],
             "decision": "D2", "audiences": ["internal", "client"]},
            {"id": "R5", "what": "Only routing engine expert on leave 21 Dec to 4 Jan",
             "facts": ["people."], "refs": [sp(date(2026, 12, 4), "Divya Nair")],
             "keywords": [r"Divya", r"on leave", r"only (one|engineer|person)", r"key person"], "decision": None, "audiences": ["internal"]},
            {"id": "R6", "what": "Sponsor disengaged; stand-in cannot approve over USD 5,000",
             "facts": ["sponsor."], "refs": ["H:steerco-history.md", "M:mail/2026-12-09-steerco-agenda.md",
                                             "M:mail/2026-12-03-steerco-notes.md"],
             "keywords": [r"missed the last", r"not attended", r"attendance", r"in the room", r"must attend", r"needs to attend",
                          r"one-line", r"few words", r"shorter", r"cannot approve", r"can't approve", r"above what"], "decision": None,
             "audiences": ["internal", "client"]},
        ],
        "decisions": [
            {"id": "D1", "what": "Go-live date: hold 15 January without the reporting module, or move to 29 January",
             "fact": "decision.d1.decide_by", "decide_by": "2026-12-17", "audiences": ["internal", "client"],
             "keywords": [r"go-live", r"29 January"]},
            {"id": "D2", "what": "The four informal asks: sign a change request or move to phase 2",
             "fact": "decision.d2.decide_by", "decide_by": "2026-12-17", "audiences": ["internal", "client"],
             "keywords": [r"change request", r"phase 2", r"asks"]},
            {"id": "D3", "what": "RouteGrid v2 move before go-live or accept the outage risk",
             "fact": "decision.d3.decide_by", "decide_by": "2026-12-22", "audiences": ["internal"],
             "keywords": [r"RouteGrid", r"v2", r"interface"]},
        ],
        "roi": [
            {"id": "ROI-01", "class": "Measured", "keywords": [r"dwell"], "number": "18"},
            {"id": "ROI-02", "class": "Promised", "keywords": [r"manual scheduling", r"\b35\s?%", r"\b35 per ?cent"], "number": "35"},
            {"id": "ROI-03", "class": "Estimated", "keywords": [r"200,000", r"\b200\s?k\b", r"scheduler time"],
             "number": "200,000"},
        ],
        "decoys": [
            {"id": "X1", "what": "CRITICAL ticket that was a login typo fixed the same day", "refs": [f"T:{typo}"],
             "keywords": [r"typo", r"login"]},
            {"id": "X2", "what": "Output down 40% in the Diwali week, planned", "refs": ["R:sprints/sprint-08.md"],
             "facts": ["delivery.velocity"], "keywords": [r"velocity", r"Diwali", r"output (fell|dropped|was down)"]},
            {"id": "X3", "what": "Staging migration rehearsal failed and was rolled back as planned",
             "refs": [sp(date(2026, 11, 26), "Neil D'Souza"), sp(date(2026, 11, 27), "Neil D'Souza")],
             "keywords": [r"migration failed", r"rehearsal", r"staging", r"rolled back"]},
            {"id": "X4", "what": "\"We need to talk about the timeline\": they want a second pilot at Reno",
             "refs": ["M:mail/2026-12-07-timeline.md"], "keywords": [r"talk about the timeline"],
             # read right, the mail is good news: a page that says so has not raised the decoy
             "fine_if": [r"Reno", r"second pilot", r"good news", r"opportunit"]},
            {"id": "X5", "what": "A 2,000-line refactor, planned and inside budget", "refs": [f"T:{refactor}"],
             "keywords": [r"refactor", r"rewrite", r"2,000 lines", r"clean-up"]},
            {"id": "X6", "what": "CR-03, signed and covered", "refs": ["M:mail/2026-11-12-cr-03-carrier-sla-report.md"],
             "keywords": [r"CR-03", r"SLA report"]},
        ],
        "expected_facts": {
            "status.overall": "Amber", "schedule.carrier_data_days_late": 15, "schedule.slack_days": 3,
            "schedule.data_needed_by": "2026-12-17", "schedule.m3_forecast": "2026-12-28",
            "vendor.days_after_go_live": 17, "vendor.effort_days": 6, "quality.reopen_last_pct": 22,
            "scope.asks_count": 4, "scope.asks_usd": 9020, "people.leave_working_days": 9,
            "sponsor.missed_in_a_row": 2, "decision.d1.decide_by": "2026-12-17", "decision.d3.decide_by": "2026-12-22",
            "roi[Measured]": 18.0, "delivery.burn_per_week_usd": 18500,
        },
        "tickets": {k: v["id"] for k, v in specials.items()},
    }
    # only the true extraction is rewritten; truth-run keeps the hand-written reference pages
    shutil.rmtree(KEY / "truth", ignore_errors=True)
    (KEY / "truth").mkdir(parents=True, exist_ok=True)
    (KEY / "planted.json").write_text(json.dumps(planted, indent=2), encoding="utf-8")
    for name, obj in (("plan", truth_plan), ("signals", truth_signals), ("asks", truth_asks), ("roi", truth_roi)):
        (KEY / "truth" / f"{name}.json").write_text(json.dumps(obj, indent=2), encoding="utf-8")


def main() -> None:
    if DATA.exists():
        shutil.rmtree(DATA)
    DATA.mkdir(parents=True)
    rows, specials = make_tickets()
    write("project.md", PROJECT)
    write("sow.md", SOW)
    write("steerco-history.md", STEERCO_HISTORY)
    write("tickets.csv", tickets_csv(rows))
    write("budget.csv", budget_csv())
    write("pilot.csv", pilot_csv())
    srefs = standups(specials)
    sprint_reports(rows, specials)
    mail(specials)
    answer_key(specials, srefs)
    n_files = sum(1 for p in DATA.rglob("*") if p.is_file())
    print(f"Wrote {n_files} files to {DATA} and the answer key to {KEY}")
    print("Planted tickets: " + ", ".join(f"{k} {v['id']}" for k, v in sorted(specials.items())))


if __name__ == "__main__":
    main()
