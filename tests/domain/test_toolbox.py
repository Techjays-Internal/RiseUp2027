import json
from datetime import date

import pytest
from pydantic import BaseModel

from standup_copilot.data.repositories.in_memory_tracker_repository import InMemoryTrackerRepository
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.usecases.toolbox import Toolbox
from standup_copilot.domain.usecases.tools import (
    ListOpenItemsTool, ResolveDateTool, SearchTrackerTool, Tool)


def _box():
    repo = InMemoryTrackerRepository()
    repo.seed([TrackerItem(id=1, type="action", summary="Fix login", owner="Ana",
                           due_date="2026-01-02", state="open", first_seen=date(2026, 1, 1),
                           last_seen=date(2026, 1, 1), source_quote="q", meeting_date=date(2026, 1, 1))])
    return Toolbox([SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()])


def test_toolbox_runs_search():
    out = json.loads(_box().execute("search_tracker", {"query": "login"}))
    assert out["items"][0]["id"] == 1
    assert out["items"][0]["first_seen"] == "2026-01-01"


def test_toolbox_runs_list_open_and_resolve_date():
    assert len(json.loads(_box().execute("list_open_items", {}))["items"]) == 1
    out = json.loads(_box().execute("resolve_date", {"phrase": "tomorrow", "meeting_date": "2026-01-01"}))
    assert out == {"date": "2026-01-02"}


def test_toolbox_missing_arg_returns_error_json():
    assert "error" in json.loads(_box().execute("search_tracker", {}))


def test_toolbox_wrong_type_returns_error_json():
    assert json.loads(_box().execute("search_tracker", {"query": 5}))["error"].startswith("search_tracker:")


def test_toolbox_unknown_tool_returns_error_json():
    assert "error" in json.loads(_box().execute("nope", {}))


def test_toolbox_accepts_new_tool_without_modification():
    class EchoArgs(BaseModel):
        text: str

    class EchoTool(Tool):
        name = "echo"
        description = "Echo text."
        args_model = EchoArgs

        def run(self, args):
            return {"text": args.text}

    box = Toolbox([EchoTool()])
    assert json.loads(box.execute("echo", {"text": "hi"})) == {"text": "hi"}
    assert [t.name for t in box.specs()] == ["echo"]


def test_toolbox_rejects_duplicate_names():
    with pytest.raises(ValueError):
        Toolbox([ResolveDateTool(), ResolveDateTool()])


def test_toolbox_logs_and_returns_error_on_tool_crash(caplog):
    class Boom(Tool):
        name = "boom"
        description = "Always fails."
        args_model = ListOpenItemsTool.args_model

        def run(self, args):
            raise RuntimeError("kaput")

    with caplog.at_level("ERROR"):
        out = json.loads(Toolbox([Boom()]).execute("boom", {}))
    assert out["error"].startswith("boom:") and "kaput" in out["error"]
    assert any("boom" in r.getMessage() and r.exc_info for r in caplog.records)
