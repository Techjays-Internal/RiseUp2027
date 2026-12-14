from standup_copilot.data.repositories.in_memory_tracker_repository import InMemoryTrackerRepository
from standup_copilot.domain.repositories.tracker_repository import TrackerReader
from standup_copilot.domain.usecases.tools import SearchTrackerTool


class _ReaderStub(TrackerReader):
    def get(self, id):
        return None

    def search(self, query, type=None, limit=10):
        return []

    def list_open(self, type=None):
        return []

    def all(self):
        return []


def test_tools_depend_only_on_reader():
    tool = SearchTrackerTool(_ReaderStub())
    assert tool.run(tool.args_model(query="x"))["items"] == []


def test_tool_names():
    from standup_copilot.domain.usecases.tools import ListOpenItemsTool, ResolveDateTool

    r = InMemoryTrackerRepository()
    assert [t.name for t in (SearchTrackerTool(r), ListOpenItemsTool(r), ResolveDateTool())] == [
        "search_tracker", "list_open_items", "resolve_date"]


# --- Week 3 improvement 1: search by words, not only the exact phrase --------------
def _tracker(*summaries):
    from datetime import date
    from standup_copilot.data.repositories.in_memory_tracker_repository import (
        InMemoryTrackerRepository)
    from standup_copilot.domain.entities.tracker_item import TrackerItem
    repo = InMemoryTrackerRepository()
    d = date(2026, 12, 1)
    repo.seed([TrackerItem(id=n, type="action", summary=s, owner="Priya", state="open",
                           first_seen=d, last_seen=d, source_quote="q", meeting_date=d)
               for n, s in enumerate(summaries, start=1)])
    return repo


def _search(repo, query):
    from standup_copilot.domain.usecases.tools import SearchTrackerArgs, SearchTrackerTool
    return SearchTrackerTool(repo).run(SearchTrackerArgs(query=query))


def test_reordered_words_still_find_the_item():
    """Regression (dev d02): "search reindex" missed "Reindex search with the new analyzer"."""
    repo = _tracker("Fix the login redirect loop", "Reindex search with the new analyzer")
    assert [i["id"] for i in _search(repo, "search reindex")["items"]] == [2]


def test_exact_phrase_first_then_ranked_by_words_matched():
    repo = _tracker("Write the invoice export docs", "Export invoices as PDF",
                    "Invoice PDF export for Q4")
    ids = [i["id"] for i in _search(repo, "invoice PDF export")["items"]]
    assert ids[0] == 3 and set(ids) == {1, 2, 3}  # #3 matches all three words


def test_small_words_alone_do_not_match_everything():
    repo = _tracker("Fix the login loop", "Write the docs")
    assert _search(repo, "the")["items"] == []


def test_no_match_returns_an_actionable_hint():
    out = _search(_tracker("Resolve the sign-in redirect bug"), "login loop")
    assert out["items"] == [] and "list_open_items" in out["hint"]
