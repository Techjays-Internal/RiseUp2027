from standup_copilot.data.mappers.openai_tools import to_openai_tools
from standup_copilot.data.repositories.in_memory_tracker_repository import (
    InMemoryTrackerRepository,
)
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator
from standup_copilot.domain.usecases.toolbox import Toolbox
from standup_copilot.domain.usecases.tools import (
    ListOpenItemsTool,
    ResolveDateTool,
    SearchTrackerTool,
)


def _tools():
    repo = InMemoryTrackerRepository()
    box = Toolbox([SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()])
    return to_openai_tools(box, SubmissionValidator(repo))


def test_mapper_includes_all_tools_and_submit():
    names = {t["function"]["name"] for t in _tools()}
    assert names == {"search_tracker", "list_open_items", "resolve_date", "submit_extraction"}


def test_mapper_parameters_are_json_schema_objects():
    for t in _tools():
        assert t["type"] == "function"
        assert t["function"]["description"]
        assert t["function"]["parameters"]["type"] == "object"


def test_submit_description_says_it_ends_the_run():
    submit = next(t for t in _tools() if t["function"]["name"] == "submit_extraction")
    assert "ends the run" in submit["function"]["description"]
