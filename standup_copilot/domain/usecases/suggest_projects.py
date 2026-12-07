"""Ask the suggester to place every meeting series that isn't confirmed yet."""
from dataclasses import dataclass, field

from standup_copilot.domain.entities.project import ProjectAssignment, SeriesSample
from standup_copilot.domain.repositories.project_store import ProjectStore, ProjectSuggester
from standup_copilot.domain.rules.projects import known_projects, merge_suggestions


@dataclass
class SuggestReport:
    suggested: list[ProjectAssignment] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # series the suggester left out


class SuggestProjects:
    def __init__(self, store: ProjectStore, suggester: ProjectSuggester) -> None:
        self._store = store
        self._suggester = suggester

    def execute(self, samples: list[SeriesSample], only_new: bool = True) -> SuggestReport:
        """``only_new``: only series with no assignment; otherwise every unconfirmed one."""
        saved = self._store.load()
        todo = [s for s in samples
                if s.series not in saved
                or (not only_new and not saved[s.series].confirmed)]
        if not todo:
            return SuggestReport()
        wanted = {s.series for s in todo}
        got = [a for a in self._suggester.suggest(todo, known_projects(saved))
               if a.series in wanted]
        self._store.save(merge_suggestions(saved, got))
        placed = {a.series for a in got}
        return SuggestReport(got, sorted(wanted - placed))
