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
    assert tool.run(tool.args_model(query="x")) == {"items": []}


def test_tool_names():
    from standup_copilot.domain.usecases.tools import ListOpenItemsTool, ResolveDateTool

    r = InMemoryTrackerRepository()
    assert [t.name for t in (SearchTrackerTool(r), ListOpenItemsTool(r), ResolveDateTool())] == [
        "search_tracker", "list_open_items", "resolve_date"]
