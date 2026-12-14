"""Pure helpers for the standups page: turn domain results into table rows.

No Streamlit import here, so everything is unit-testable without a page."""
import re
from collections.abc import Collection
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.ingest_report import IngestLine, IngestReport
from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules.accounts import split_source_id
from standup_copilot.domain.rules.meetings import is_valid_slug
from standup_copilot.domain.rules.projects import group_series
from standup_copilot.domain.rules.reminders import STUCK_AFTER, is_mine


UNASSIGNED = "(no owner)"


STATE_LABELS = {"open": "open", "resolved": "done", "ignored": "ignored"}
STATE_FROM_LABEL = {label: state for state, label in STATE_LABELS.items()}
EDITABLE = ("owners", "due", "state")
CLOSED_BY = {"agent": "agent", "you": "you"}


def _as_date(value) -> date | None:
    """A date from a stored due date or an edited cell; None for unknown/blank/NaT."""
    if value is None or value != value:  # NaN / NaT compare unequal to themselves
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def item_rows(items_by_meeting: dict[str, list[TrackerItem]]) -> list[dict]:
    """One row per tracker item across meetings. ``date`` is the last meeting the
    item was mentioned in, so a still-open old item shows up as recent. ``owner`` is
    the raw text (for filtering); ``owners`` the individuals (for editing)."""
    return [
        {"date": i.last_seen, "meeting": slug, "type": i.type, "owners": owner_people(i.owner),
         "item": i.summary, "due": _as_date(i.due_date), "state": STATE_LABELS[i.state],
         "first seen": i.first_seen, "id": i.id, "owner": i.owner,
         "closed": i.closed_on, "closed by": CLOSED_BY.get(i.closed_by or "", ""),
         "said": i.closed_quote,
         "agent says done": i.proposed_close if i.awaiting_ok else ""}
        for slug, items in items_by_meeting.items() for i in items
    ]


def mark_stuck(rows: list[dict], meeting_dates: dict[str, list[date]],
               threshold: int = STUCK_AFTER) -> list[dict]:
    """Set ``stuck``: open, and its project met ``threshold``+ times since it last
    came up (the digest's rule)."""
    for r in rows:
        held_since = {d for d in meeting_dates.get(r["meeting"], []) if d > r["date"]}
        r["stuck"] = r["state"] == "open" and len(held_since) >= threshold
    return rows


def _owners_list(value) -> list[str]:
    if value is None or isinstance(value, float):  # empty cell (None / NaN)
        return []
    if isinstance(value, str):
        return owner_people(value)
    return [str(v).strip() for v in value if str(v).strip()]


def pending_edits(before: list[dict], after) -> list[dict]:
    """Rows whose owners, due date or state the owner changed in the table editor.

    ``after`` is what the editor returned (list of dicts or a DataFrame), in the same
    row order as ``before``. Each edit carries what ``di.edit_item`` needs."""
    if hasattr(after, "to_dict"):
        after = after.to_dict("records")
    edits = []
    for old, new in zip(before, after):
        owners, due = _owners_list(new.get("owners")), _as_date(new.get("due"))
        state = STATE_FROM_LABEL.get(new.get("state") or "", None)
        if state is None:
            state = STATE_FROM_LABEL[old["state"]]
        if (owners != old["owners"] or due != old["due"]
                or state != STATE_FROM_LABEL[old["state"]]):
            edits.append({"meeting": old["meeting"], "id": old["id"], "owners": owners,
                          "due": due, "state": state, "item": old["item"]})
    return edits


NO_OWNER_WORDS = {"", "unknown", "none", "n/a"}  # what the extractor writes for "nobody"


_PAREN = re.compile(r"\([^)]*\)")
_OWNER_SPLIT = re.compile(r"\s*(?:,|;|/|&|\band\b)\s*", re.IGNORECASE)


def owner_people(owner: str) -> list[str]:
    """The individuals in an owner field ("Hari, Sam and Lee" -> 3 people);
    [] when nobody is named."""
    people, keys = [], set()
    for part in _OWNER_SPLIT.split(owner):
        name = " ".join(_PAREN.sub(" ", part).split()).strip(" .")  # "X (Y)" -> "X"
        if name and name.casefold() not in NO_OWNER_WORDS and person_key(name) not in keys:
            people.append(name)
            keys.add(person_key(name))
    return people


def person_key(name: str) -> str:
    """Identity of a person across spellings: "Mathumithaa V P" == "mathumithaa VP"."""
    return re.sub(r"[^0-9a-z]", "", _PAREN.sub("", name).casefold())


def _owner_keys(owner: str) -> set[str]:
    return {person_key(p) for p in owner_people(owner)} or {person_key(UNASSIGNED)}


def filter_item_rows(
    rows: list[dict],
    *,
    owners: Collection[str] = (),
    meetings: Collection[str] = (),
    start: date | None = None,
    end: date | None = None,
    open_only: bool = False,
    newest_first: bool = True,
    mine: Collection[str] = (),
    stuck_only: bool = False,
) -> list[dict]:
    """Empty ``owners``/``meetings`` mean all; ``start``/``end`` are inclusive.
    ``mine``: keep items whose owner text contains one of these names."""
    wanted = {person_key(o) for o in owners}
    my_names = [n.strip().casefold() for n in mine if n.strip()]
    kept = [r for r in rows
            if (not wanted or _owner_keys(r["owner"]) & wanted)
            and (not my_names or any(n in r["owner"].casefold() for n in my_names))
            and (not meetings or r["meeting"] in meetings)
            and (start is None or r["date"] >= start)
            and (end is None or r["date"] <= end)
            and (not open_only or r["state"] == "open")
            and (not stuck_only or r.get("stuck", False))]
    kept.sort(key=lambda r: (r["meeting"], r["item"]))  # stable tie-break
    return sorted(kept, key=lambda r: r["date"], reverse=newest_first)


def projects_by_latest(rows: list[dict]) -> list[str]:
    """Meeting slugs, most recently active first (ties A-Z)."""
    latest: dict[str, date] = {}
    for r in rows:
        latest[r["meeting"]] = max(latest.get(r["meeting"], r["date"]), r["date"])
    return sorted(latest, key=lambda m: (-latest[m].toordinal(), m))


def project_title(slug: str) -> str:
    return slug.replace("-", " ").title()


def names_from_emails(emails: Collection[str]) -> list[str]:
    """A best guess at the owner's name from their addresses ("sharon.joseph@" ->
    "Sharon Joseph"), used when no name is saved in Settings."""
    names = []
    for email in emails:
        local = email.split("@")[0]
        name = " ".join(p for p in re.split(r"[._\-+]+", local) if p).title()
        if name and name not in names:
            names.append(name)
    return names


def item_owners(rows: list[dict]) -> list[str]:
    """Distinct individuals across all owner fields (shared items are split into
    people; case-insensitive, first spelling wins), A-Z; UNASSIGNED last."""
    seen: dict[str, str] = {}
    for r in sorted(rows, key=lambda r: r["owner"]):
        for person in owner_people(r["owner"]):
            seen.setdefault(person_key(person), person)
    names = sorted(seen.values(), key=str.casefold)
    return names + [UNASSIGNED] if any(not owner_people(r["owner"]) for r in rows) else names


def writes_text(writes: dict) -> str:
    return " ".join(f"{sym}{len(writes.get(key, []))}" for sym, key in
                    (("+", "inserted"), ("~", "updated"), ("✓", "resolved"),
                     ("?", "proposed")))


def ingest_summary(report: IngestReport) -> str:
    return (f"processed {report.processed} · failed {report.failed} · "
            f"pending {report.pending} · skipped {report.skipped} · "
            f"filtered {report.filtered}")


GMAIL_URL = "https://mail.google.com/mail/?authuser={email}#all/{id}"
GMAIL_URL_NO_ACCOUNT = "https://mail.google.com/mail/#all/{id}"
SHORT_ID = 8


def meeting_label(line: IngestLine) -> str:
    """Slug, else title; with a short Gmail id when the title is unknown, so an
    unreadable email can still be told apart (Gmail ids are time-prefixed, so
    the *last* characters are the distinctive ones)."""
    label = line.meeting_slug or line.meeting_title
    if line.meeting_title or not line.source_id:
        return label
    _, gmail_id = split_source_id(line.source_id)
    tag = f"email …{gmail_id[-SHORT_ID:]}"
    return f"{label} ({tag})" if label else tag


def gmail_link(line: IngestLine, emails: dict[str, str]) -> str:
    """Link to the email in the mailbox it came from ("" without a source id).

    ``emails`` maps account key -> address; an unknown key (disconnected account,
    legacy bare id) falls back to a link without an account hint."""
    if not line.source_id:
        return ""
    key, gmail_id = split_source_id(line.source_id)
    email = emails.get(key)
    if not email:
        return GMAIL_URL_NO_ACCOUNT.format(id=gmail_id)
    return GMAIL_URL.format(email=quote(email, safe=""), id=gmail_id)


def ingest_rows(report: IngestReport, emails: dict[str, str]) -> list[dict]:
    """One row per ingested email; never any transcript text."""
    return [
        {"date": line.meeting_date.isoformat() if line.meeting_date else "",
         "meeting": meeting_label(line),
         "account": emails.get(split_source_id(line.source_id)[0], "") if line.source_id else "",
         "outcome": line.outcome,
         "writes": writes_text(line.writes) if line.writes else "",
         "error": line.error or "",
         "email": gmail_link(line, emails)}
        for line in report.lines
    ]


def problem_rows(report: IngestReport, emails: dict[str, str]) -> list[dict]:
    """The emails that need attention (failed / pending), with Gmail links."""
    return [r for r in ingest_rows(report, emails) if r["outcome"] in ("failed", "pending")]


def account_rows(accounts: list[Account]) -> list[dict]:
    """One row per connected account, for display."""
    return [
        {"key": a.key, "email": a.email,
         "status": "ok" if a.status == "ok" else "needs sign-in",
         "last fetched": _fetched(a.last_fetched), "error": a.last_error}
        for a in accounts
    ]


def _fetched(moment: datetime | None) -> str:
    return moment.strftime("%Y-%m-%d %H:%M UTC") if moment else "never"


def list_meetings(meetings_dir: Path) -> list[str]:
    """Slugs of the per-meeting trackers (``*.db``); invalid slugs are not listed."""
    return sorted(p.stem for p in Path(meetings_dir).glob("*.db")
                  if p.is_file() and is_valid_slug(p.stem))


# ---------- projects ----------

OTHER_MEETINGS = "other"
PROJECT_PREFIX = "project:"


def project_choices(rows: list[dict],
                    assignments: dict[str, ProjectAssignment]) -> list[tuple[str, str, tuple]]:
    """(key, label, series) for the project picker, most recently active first.
    A project groups its series; a series nobody placed yet stands alone (key: its
    slug); 1:1s and general meetings are one "Other meetings" entry."""
    latest: dict[str, date] = {}
    for r in rows:
        latest[r["meeting"]] = max(latest.get(r["meeting"], r["date"]), r["date"])
    groups = group_series(latest, assignments)
    choices = [(PROJECT_PREFIX + name, name, series) for name, series in groups.projects.items()]
    choices += [(s, project_title(s), (s,)) for s in groups.unsorted]
    if groups.other:
        choices.append((OTHER_MEETINGS, "Other meetings (1:1s, general)", groups.other))
    return sorted(choices, key=lambda c: (-max(latest[s] for s in c[2]).toordinal(),
                                          c[0] == OTHER_MEETINGS, c[1].casefold()))


def mark_mine(rows: list[dict], my_names: Collection[str]) -> list[dict]:
    for r in rows:
        r["yours"] = is_mine(r["owner"], my_names) if my_names else False
    return rows


def mine_first_rows(rows: list[dict]) -> list[dict]:
    """Stable: my rows first, the existing order kept inside each group."""
    return sorted(rows, key=lambda r: not r.get("yours", False))


PROJECT_STATUS = {True: "confirmed", False: "suggested"}


def project_rows(series: Collection[str],
                 assignments: dict[str, ProjectAssignment]) -> list[dict]:
    """One editable row per meeting series for the Settings › Projects table."""
    rows = []
    for s in sorted(series):
        a = assignments.get(s)
        rows.append({"meeting": s, "title": project_title(s),
                     "project": (a.project or "") if a else "",
                     "not a project": bool(a and a.project is None),
                     "status": PROJECT_STATUS[a.confirmed] if a else "not sorted",
                     "why": a.reason if a else ""})
    return rows


def assignments_from_rows(rows, saved: dict[str, ProjectAssignment]
                          ) -> dict[str, ProjectAssignment]:
    """Saving the table confirms every row the user filled in. A row with no project
    that isn't marked "not a project" goes back to unsorted. Raises ValueError on a
    bad name."""
    result = {}
    for r in _records(rows):
        series, name = r["meeting"], (r.get("project") or "").strip()
        if r.get("not a project"):
            result[series] = ProjectAssignment(series=series, project=None, confirmed=True,
                                               reason=getattr(saved.get(series), "reason", ""))
        elif name:
            result[series] = ProjectAssignment(series=series, project=name, confirmed=True,
                                               reason=getattr(saved.get(series), "reason", ""))
    return result


def _records(rows) -> list[dict]:
    """A list of dicts, whether the editor handed back a list or a DataFrame."""
    if hasattr(rows, "to_dict"):
        return rows.to_dict("records")
    return list(rows)
