"""Project health score: 100 minus capped, explainable penalties.

Scores MY work only (the user's items); other people's items are shown, not scored.
Only open work counts (actions, blockers, risks); decisions are records, not work.
Stuck = open and not mentioned in the last 5+ standups (reminders.is_stuck).
Every point lost is tied to a signal the user can see and act on, so the score
never says "at risk" without saying why.
"""
from collections.abc import Collection
from datetime import date

from standup_copilot.domain.entities.health import HealthSignal, HealthStatus, ProjectHealth
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules.reminders import NO_OWNER_WORDS, is_stuck, parse_due

WORK_TYPES = {"action", "blocker", "risk"}
OVERDUE_EACH, OVERDUE_CAP = 6, 30
BLOCKER_EACH, BLOCKER_CAP = 8, 24
RISK_EACH, RISK_CAP = 3, 12
STUCK_WEIGHT = 25  # times the share of open work that is stuck
ON_TRACK, AT_RISK = 75, 50


def status_for(score: int) -> HealthStatus:
    if score >= ON_TRACK:
        return "on_track"
    return "at_risk" if score >= AT_RISK else "off_track"


def has_owner(item: TrackerItem) -> bool:
    return item.owner.strip().casefold() not in NO_OWNER_WORDS


def is_overdue(item: TrackerItem, today: date) -> bool:
    due = parse_due(item.due_date)
    return item.state == "open" and due is not None and due < today


def open_work(items: Collection[TrackerItem]) -> list[TrackerItem]:
    return [i for i in items if i.state == "open" and i.type in WORK_TYPES]


def project_health(project: str, items_by_series: dict[str, list[TrackerItem]],
                   meeting_dates: dict[str, Collection[date]], today: date,
                   others_open: int = 0) -> ProjectHealth:
    """Score MY items in a project. ``items_by_series``: my items, by the meeting series
    they came from (stuck is judged against that series' own meetings)."""
    pairs = [(i, s) for s, items in items_by_series.items() for i in items]
    work = [(i, s) for i, s in pairs if i.state == "open" and i.type in WORK_TYPES]
    n = len(work)
    overdue = sum(is_overdue(i, today) for i, _ in work)
    blockers = sum(i.type == "blocker" for i, _ in work)
    risks = sum(i.type == "risk" for i, _ in work)
    stuck = sum(is_stuck(i, meeting_dates.get(s, ())) for i, s in work)
    candidates = [
        HealthSignal("overdue", overdue, min(OVERDUE_CAP, OVERDUE_EACH * overdue)),
        HealthSignal("open blocker", blockers, min(BLOCKER_CAP, BLOCKER_EACH * blockers)),
        HealthSignal("stuck", stuck, round(STUCK_WEIGHT * stuck / n) if n else 0),
        HealthSignal("open risk", risks, min(RISK_CAP, RISK_EACH * risks)),
    ]
    signals = tuple(sorted((s for s in candidates if s.penalty > 0),
                           key=lambda s: -s.penalty))
    score = max(0, 100 - sum(s.penalty for s in signals))
    dates = {d for s in items_by_series for d in meeting_dates.get(s, ())}
    return ProjectHealth(
        project=project, score=score, status=status_for(score), signals=signals,
        open_work=n, resolved=sum(i.state == "resolved" for i, _ in pairs),
        meetings=len(dates), last_meeting=max(dates) if dates else None,
        series=tuple(sorted(items_by_series)), others_open=others_open)


_PLURAL_NOUNS = {"open blocker", "open risk"}


def signal_text(signal: HealthSignal) -> str:
    """'2 open blockers', '1 open risk', '3 overdue'."""
    plural = signal.label in _PLURAL_NOUNS and signal.count != 1
    return f"{signal.count} {signal.label}{'s' if plural else ''}"


def explain(health: ProjectHealth) -> str:
    """One line: why the score is what it is."""
    if not health.signals:
        return "Nothing of yours overdue, blocked or stuck."
    return " · ".join(f"{signal_text(s)} (−{s.penalty})" for s in health.signals)
