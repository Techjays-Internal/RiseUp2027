"""The Today view: my work per project (worst first), and what needs me today.

Projects come from the user's project assignments: a project's standups and client
meetings are scored together; 1:1s and general meetings ("not a project") are listed
but not scored; a series nobody has placed yet stands alone, marked unsorted.
"""
from collections.abc import Collection
from dataclasses import replace
from datetime import date

from standup_copilot.domain.entities.health import TodayView
from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.entities.reminder import DigestEntry
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules.health import has_owner, is_overdue, open_work, project_health
from standup_copilot.domain.rules.projects import group_series, mine_first
from standup_copilot.domain.rules.reminders import build_digest, is_mine


class BuildToday:
    """Pure: the caller loads trackers, meeting dates and assignments."""

    def execute(self, items_by_series: dict[str, list[TrackerItem]],
                meeting_dates: dict[str, list[date]], my_names: Collection[str],
                today: date,
                assignments: dict[str, ProjectAssignment] | None = None) -> TodayView:
        groups = group_series(items_by_series, assignments or {})
        members = dict(groups.projects) | {s: (s,) for s in groups.unsorted}
        mine = {s: [i for i in items if is_mine(i.owner, my_names)]
                for s, items in items_by_series.items()}

        healths = []
        for name, series in members.items():
            others = sum(len(open_work([i for i in items_by_series[s]
                                         if not is_mine(i.owner, my_names)]))
                         for s in series)
            h = project_health(name, {s: mine[s] for s in series}, meeting_dates, today,
                               others_open=others)
            healths.append(replace(h, suggested=any(s in groups.suggested for s in series),
                                   unsorted=name in groups.unsorted))
        healths.sort(key=lambda h: (h.score, -(h.last_meeting or date.min).toordinal(),
                                    h.project.casefold()))

        # since=today: nothing is "new"; Today is about what is due and stuck.
        digest = build_digest(items_by_series, my_names, today, today, meeting_dates)
        in_projects = [s for series in members.values() for s in series]
        unowned = tuple(DigestEntry(s, i) for s in sorted(in_projects)
                        for i in open_work(items_by_series[s])
                        if i.type == "blocker" and not has_owner(i))
        other = tuple(DigestEntry(s, i) for s in groups.other
                      for i in mine[s] if i.state == "open")
        awaiting = tuple(DigestEntry(s, i) for s in sorted(items_by_series)
                         for i in mine_first(items_by_series[s], my_names) if i.awaiting_ok)
        my_work = [i for items in mine.values() for i in open_work(items)]
        project_of = {s: name for name, series in members.items() for s in series}
        return TodayView(
            today=today, projects=tuple(healths), mine=digest, unowned_blockers=unowned,
            overdue=sum(is_overdue(i, today) for i in my_work),
            open_blockers=sum(i.type == "blocker" for i in my_work),
            other_meetings=other, project_of=project_of, awaiting_ok=awaiting)
