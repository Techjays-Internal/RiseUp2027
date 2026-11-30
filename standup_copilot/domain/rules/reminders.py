"""Pure reminder rules: whose item, what is due, what is stuck, and the email text."""
from collections.abc import Collection
from datetime import date, datetime, timedelta

from standup_copilot.domain.entities.reminder import Digest, DigestEntry
from standup_copilot.domain.entities.tracker_item import TrackerItem

STUCK_AFTER = 5  # standups held since the item was last mentioned
NO_OWNER_WORDS = {"", "unknown", "none", "n/a"}


def is_mine(owner: str, my_names: Collection[str]) -> bool:
    """The owner text names me (case-insensitive substring of any of my names)."""
    names = [n.strip().casefold() for n in my_names if n.strip()]
    return any(n in owner.casefold() for n in names)


def parse_due(due_date: str | None) -> date | None:
    try:
        return date.fromisoformat((due_date or "")[:10])
    except ValueError:
        return None


def next_workday(day: date) -> date:
    nxt = day + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt


def meeting_title(slug: str) -> str:
    return slug.replace("-", " ").title()


def is_stuck(item: TrackerItem, meeting_dates: Collection[date],
             threshold: int = STUCK_AFTER) -> bool:
    """Open, and the project has met ``threshold``+ times since it last came up."""
    return item.state == "open" and sum(
        1 for d in set(meeting_dates) if d > item.last_seen) >= threshold


def build_digest(
    items_by_project: dict[str, list[TrackerItem]],
    my_names: Collection[str],
    today: date,
    since: date,
    meeting_dates: dict[str, list[date]],
    threshold: int = STUCK_AFTER,
) -> Digest:
    """My open items that need attention. ``since``: the last digest's day; items
    first seen after it are new. Due by the next working day is the day-before nudge."""
    soon = next_workday(today)
    overdue, due_today, due_soon, stuck, new = [], [], [], [], []
    for project in sorted(items_by_project):
        for item in sorted(items_by_project[project],
                           key=lambda i: (i.due_date or "", i.id or 0)):
            if item.state != "open" or not is_mine(item.owner, my_names):
                continue
            entry, due = DigestEntry(project, item), parse_due(item.due_date)
            if due is not None and due < today:
                overdue.append(entry)
            elif due == today:
                due_today.append(entry)
            elif due is not None and due <= soon:
                due_soon.append(entry)
            if is_stuck(item, meeting_dates.get(project, []), threshold):
                stuck.append(entry)
            if item.first_seen > since:
                new.append(entry)
    return Digest(overdue, due_today, due_soon, stuck, new)


def _day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def _line(entry: DigestEntry, with_due: bool) -> str:
    item = entry.item
    text = f"  - {item.summary}"
    if item.owner.strip().casefold() not in NO_OWNER_WORDS:
        text += f" — {item.owner}"
    if with_due and parse_due(item.due_date):
        text += f" (due {item.due_date})"
    return text


def _section(title: str, entries: list[DigestEntry], with_due: bool) -> list[str]:
    if not entries:
        return []
    lines = [f"{title} ({len(entries)})"]
    for project in sorted({e.project for e in entries}):
        lines.append(f" {meeting_title(project)}")
        lines += [_line(e, with_due) for e in entries if e.project == project]
    return lines + [""]


def render_digest(digest: Digest, today: date, page_url: str) -> tuple[str, str]:
    """(subject, plain-text body); empty sections are left out."""
    if digest.is_empty:
        return (f"Standup Copilot — all clear ({_day(today)})",
                f"Nothing overdue, due soon, stuck or new for you.\n\n{page_url}\n")
    subject = (f"Standup Copilot — {len(digest.overdue)} overdue · "
               f"{len(digest.due_today)} due today · {len(digest.new)} new ({_day(today)})")
    lines = (_section("Overdue", digest.overdue, True)
             + _section("Due today", digest.due_today, False)
             + _section(f"Due by {_day(next_workday(today))}", digest.due_soon, True)
             + _section(f"Stuck (no update in {STUCK_AFTER}+ standups)", digest.stuck, True)
             + _section("New since last digest", digest.new, True))
    return subject, "\n".join(lines) + f"Open the tracker: {page_url}\n"


def render_brief(project: str, items: list[TrackerItem], my_names: Collection[str],
                 start: datetime) -> tuple[str, str]:
    """Open items grouped by owner: mine first, then A-Z, unowned last."""
    open_items = [i for i in items if i.state == "open"]
    subject = f"Before {meeting_title(project)} at {start:%H:%M} — {len(open_items)} open items"
    if not open_items:
        return subject, "No open items.\n"
    groups: dict[str, list[TrackerItem]] = {}
    for item in sorted(open_items, key=lambda i: i.id or 0):
        owner = item.owner.strip()
        if owner.casefold() in NO_OWNER_WORDS:
            key = "No owner"
        elif is_mine(owner, my_names):
            key = f"{owner} (you)"
        else:
            key = owner
        groups.setdefault(key, []).append(item)
    order = sorted(groups, key=lambda k: (not k.endswith("(you)"), k == "No owner", k.casefold()))
    lines = []
    for key in order:
        lines.append(key)
        for item in groups[key]:
            due = f" (due {item.due_date})" if parse_due(item.due_date) else ""
            lines.append(f"- {item.summary}{due}")
        lines.append("")
    return subject, "\n".join(lines)
