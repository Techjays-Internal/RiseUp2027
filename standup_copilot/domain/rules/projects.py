"""Grouping meeting series into projects, and putting my items first."""
from collections.abc import Collection

from standup_copilot.domain.entities.project import ProjectAssignment, ProjectGroups
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.rules.reminders import is_mine


def group_series(series: Collection[str],
                 assignments: dict[str, ProjectAssignment]) -> ProjectGroups:
    projects: dict[str, list[str]] = {}
    other, unsorted, suggested = [], [], set()
    # Confirmed series first, so a confirmed spelling of a name wins over a suggested one.
    order = sorted(series, key=lambda s: (not getattr(assignments.get(s), "confirmed", True), s))
    for s in order:
        a = assignments.get(s)
        if a is None:
            unsorted.append(s)
            continue
        if not a.confirmed:
            suggested.add(s)
        if a.project is None:
            other.append(s)
        else:
            projects.setdefault(_canonical(a.project, projects), []).append(s)
    return ProjectGroups({p: tuple(sorted(v)) for p, v in sorted(projects.items())},
                         tuple(sorted(other)), tuple(sorted(unsorted)), frozenset(suggested))


def _canonical(name: str, existing: Collection[str]) -> str:
    """'acme' and 'Acme' are the same project: keep the first spelling seen."""
    return next((e for e in existing if e.casefold() == name.casefold()), name)


def known_projects(assignments: dict[str, ProjectAssignment]) -> list[str]:
    names: list[str] = []
    for a in assignments.values():
        if a.project and a.project.casefold() not in {n.casefold() for n in names}:
            names.append(a.project)
    return sorted(names, key=str.casefold)


def merge_suggestions(saved: dict[str, ProjectAssignment],
                      suggestions: Collection[ProjectAssignment]) -> dict[str, ProjectAssignment]:
    """Suggestions fill gaps and refresh unconfirmed ones; never overwrite a confirmed one."""
    merged = dict(saved)
    for s in suggestions:
        current = merged.get(s.series)
        if current is None or not current.confirmed:
            merged[s.series] = s.model_copy(update={"confirmed": False})
    return merged


def mine_first(items: list[TrackerItem], my_names: Collection[str]) -> list[TrackerItem]:
    """My items first; order within each group is kept."""
    return sorted(items, key=lambda i: not is_mine(i.owner, my_names))
