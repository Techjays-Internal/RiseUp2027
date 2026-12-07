"""Project health and the Today view: plain data, computed by domain rules."""
from dataclasses import dataclass
from datetime import date
from typing import Literal

from standup_copilot.domain.entities.reminder import Digest, DigestEntry

HealthStatus = Literal["on_track", "at_risk", "off_track"]

STATUS_LABELS: dict[HealthStatus, str] = {
    "on_track": "On track", "at_risk": "At risk", "off_track": "Off track"}


@dataclass(frozen=True)
class HealthSignal:
    """One reason the score is below 100: what was counted and what it cost."""
    label: str
    count: int
    penalty: int


@dataclass(frozen=True)
class ProjectHealth:
    """Health of MY work in one project, across all of its meeting series."""
    project: str  # project name (or a series slug while it is unsorted)
    score: int  # 0..100
    status: HealthStatus
    signals: tuple[HealthSignal, ...]  # only the ones that cost points, biggest first
    open_work: int  # my open actions, blockers and risks (decisions are records, not work)
    resolved: int  # mine, done
    meetings: int
    last_meeting: date | None
    series: tuple[str, ...] = ()
    others_open: int = 0  # other people's open work in the same project (shown, not scored)
    suggested: bool = False  # some series here were placed by the AI and not confirmed
    unsorted: bool = False  # a lone series nobody has placed in a project yet

    @property
    def early(self) -> bool:
        """Too few meetings for the stuck signal to mean much."""
        return self.meetings < 3


@dataclass(frozen=True)
class TodayView:
    today: date
    projects: tuple[ProjectHealth, ...]  # worst first
    mine: Digest  # my overdue / due today / due soon / stuck (no "new" section)
    unowned_blockers: tuple[DigestEntry, ...]  # in projects only
    overdue: int  # mine, every meeting
    open_blockers: int  # mine, every meeting
    other_meetings: tuple[DigestEntry, ...] = ()  # my open items from 1:1s and general meetings
    project_of: dict[str, str] | None = None  # series -> project name, for display
    awaiting_ok: tuple[DigestEntry, ...] = ()  # the agent says done; closing needs my OK

    @property
    def needs_attention(self) -> int:
        return sum(1 for p in self.projects if p.status != "on_track")
