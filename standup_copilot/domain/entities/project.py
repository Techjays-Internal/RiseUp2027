"""Projects: real pieces of client work, each fed by one or more meeting series.

A meeting series (a tracker slug, e.g. ``acme-standup``) belongs to one project,
or to none: 1:1s and general meetings are "not a project". A project's standups
and client meetings share one project.
"""
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, field_validator

MAX_PROJECT_NAME = 60


def _clean_name(name: str | None) -> str | None:
    if name is None:
        return None
    name = " ".join(name.split())
    if not name:
        return None
    if len(name) > MAX_PROJECT_NAME:
        raise ValueError(f"project name longer than {MAX_PROJECT_NAME} characters")
    return name


class ProjectAssignment(BaseModel):
    """Which project a meeting series belongs to. ``project`` None: not a project.
    ``confirmed`` False: the AI suggested it and the user hasn't checked it yet."""
    model_config = ConfigDict(frozen=True)

    series: str
    project: str | None
    confirmed: bool = False
    reason: str = ""  # the AI's one-line why, for the user to check

    @field_validator("project")
    @classmethod
    def _name(cls, v: str | None) -> str | None:
        return _clean_name(v)


@dataclass(frozen=True)
class SeriesSample:
    """What the suggester sees of one meeting series."""
    series: str
    title: str
    opening: str  # the first lines of its latest archived meeting ("" if none)
    items: tuple[str, ...]  # a few item summaries from its tracker


@dataclass(frozen=True)
class ProjectGroups:
    """Series grouped for display. ``unsorted``: no assignment yet."""
    projects: dict[str, tuple[str, ...]]  # project name -> its series
    other: tuple[str, ...]  # 1:1s, general meetings
    unsorted: tuple[str, ...]
    suggested: frozenset[str]  # series whose assignment is not confirmed yet
