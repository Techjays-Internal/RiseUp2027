import pytest

from standup_copilot.data.repositories.in_memory_project_store import InMemoryProjectStore
from standup_copilot.domain.entities.project import ProjectAssignment, SeriesSample
from standup_copilot.domain.repositories.project_store import ProjectSuggester
from standup_copilot.domain.rules.projects import (
    group_series, known_projects, merge_suggestions, mine_first)
from standup_copilot.domain.usecases.suggest_projects import SuggestProjects
from tests.domain.test_health import item


def a(series, project, confirmed=True):
    return ProjectAssignment(series=series, project=project, confirmed=confirmed)


def test_names_are_tidied_and_bounded():
    assert a("s", "  Acme   Corp ").project == "Acme Corp"
    assert a("s", "   ").project is None
    with pytest.raises(ValueError):
        a("s", "x" * 61)


def test_group_series_merges_case_variants_and_splits_other_and_unsorted():
    g = group_series(["b", "a", "one", "new"],
                     {"a": a("a", "Acme"), "b": a("b", "ACME", confirmed=False),
                      "one": a("one", None)})
    assert g.projects == {"Acme": ("a", "b")}
    assert (g.other, g.unsorted, g.suggested) == (("one",), ("new",), frozenset({"b"}))


def test_merge_never_overwrites_confirmed():
    saved = {"a": a("a", "Acme"), "b": a("b", "Old", confirmed=False)}
    merged = merge_suggestions(saved, [a("a", "Other", False), a("b", "New", True),
                                       a("c", None, False)])
    assert merged["a"].project == "Acme" and merged["a"].confirmed
    assert merged["b"].project == "New" and not merged["b"].confirmed
    assert merged["c"].project is None
    assert known_projects(merged) == ["Acme", "New"]


def test_mine_first_keeps_order_within_groups():
    items = [item(1, owner="Omar"), item(2, owner="Maya"), item(3), item(4, owner="Ana")]
    assert [i.id for i in mine_first(items, ["maya"])] == [2, 3, 1, 4]


class FakeSuggester(ProjectSuggester):
    def __init__(self):
        self.calls = []

    def suggest(self, samples, known):
        self.calls.append(([s.series for s in samples], known))
        return [a(s.series, "Acme" if "acme" in s.series else None, confirmed=True)
                for s in samples if s.series != "mystery"] + [a("not-asked", "X")]


def sample(series):
    return SeriesSample(series, series, "", ())


def test_suggest_only_new_series_and_keep_suggestions_unconfirmed():
    store = InMemoryProjectStore({"acme-standup": a("acme-standup", "Acme")})
    suggester = FakeSuggester()
    report = SuggestProjects(store, suggester).execute(
        [sample("acme-standup"), sample("acme-review"), sample("weekly-1on1"),
         sample("mystery")])
    assert suggester.calls == [(["acme-review", "weekly-1on1", "mystery"], ["Acme"])]
    assert [s.series for s in report.suggested] == ["acme-review", "weekly-1on1"]
    assert report.skipped == ["mystery"]
    saved = store.load()
    assert saved["acme-review"].project == "Acme" and not saved["acme-review"].confirmed
    assert saved["weekly-1on1"].project is None and "not-asked" not in saved


def test_suggest_with_nothing_to_do_makes_no_call():
    store = InMemoryProjectStore({"x": a("x", "X")})
    suggester = FakeSuggester()
    assert SuggestProjects(store, suggester).execute([sample("x")]).suggested == []
    assert suggester.calls == []
