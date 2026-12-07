"""Read-only tools the research agent uses to investigate the meeting archive.
Each tool is its own class (open/closed); all read through MeetingArchiveReader."""
from datetime import date

from pydantic import BaseModel, Field

from standup_copilot.domain.repositories.meeting_archive import MeetingArchiveReader
from standup_copilot.domain.usecases.tools import Tool

MAX_READ_LINES = 80


def _line_dict(line) -> dict:
    return {"meeting_id": line.meeting_id, "date": line.meeting_date.isoformat(),
            "line": line.line, "text": line.text}


class ListMeetingsArgs(BaseModel):
    meeting_slug: str | None = Field(default=None, description="only this meeting series")
    since: date | None = Field(default=None, description="YYYY-MM-DD, inclusive")
    until: date | None = Field(default=None, description="YYYY-MM-DD, inclusive")


class SearchMeetingsArgs(BaseModel):
    query: str = Field(min_length=1, description="keywords; lines matching any word are returned")
    meeting_slug: str | None = None
    limit: int = Field(default=15, ge=1, le=40)


class ReadMeetingArgs(BaseModel):
    meeting_id: str = Field(min_length=1)
    start: int = Field(default=1, ge=1)
    end: int | None = Field(default=None, ge=1)


class ListMeetingsTool(Tool):
    name = "list_meetings"
    description = ("List archived meetings oldest first: id, date, title, number of "
                   "lines and who spoke. Use it to see what exists and which dates matter.")
    args_model = ListMeetingsArgs

    def __init__(self, archive: MeetingArchiveReader) -> None:
        self._archive = archive

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, ListMeetingsArgs)
        meetings = self._archive.list_meetings(args.meeting_slug, args.since, args.until)
        return {"meetings": [
            {"meeting_id": m.id, "date": m.meeting_date.isoformat(), "title": m.meeting_title,
             "lines": m.line_count, "speakers": m.speakers} for m in meetings]}


class SearchMeetingsTool(Tool):
    name = "search_meetings"
    description = ("Full-text search across every archived transcript. Returns matching "
                   "lines with meeting_id, date and line number, best matches first. "
                   "Search for synonyms too (e.g. 'Stripe' and 'payments').")
    args_model = SearchMeetingsArgs

    def __init__(self, archive: MeetingArchiveReader) -> None:
        self._archive = archive

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, SearchMeetingsArgs)
        hits = self._archive.search(args.query, args.meeting_slug, args.limit)
        result: dict = {"hits": [_line_dict(h) for h in hits]}
        if not hits:
            result["note"] = "no lines matched; try other words or list_meetings"
        return result


class ReadMeetingTool(Tool):
    name = "read_meeting"
    description = (f"Read lines of one meeting (1-based, inclusive; at most "
                   f"{MAX_READ_LINES} per call). Read around a search hit to get context "
                   "and the exact words to quote.")
    args_model = ReadMeetingArgs

    def __init__(self, archive: MeetingArchiveReader) -> None:
        self._archive = archive

    def run(self, args: BaseModel) -> dict:
        assert isinstance(args, ReadMeetingArgs)
        end = args.end if args.end is not None else args.start + MAX_READ_LINES - 1
        end = min(end, args.start + MAX_READ_LINES - 1)
        if end < args.start:
            return {"error": "end must be >= start"}
        lines = self._archive.read(args.meeting_id, args.start, end)
        if lines is None:
            return {"error": f"unknown meeting_id '{args.meeting_id}'; use list_meetings"}
        result: dict = {"meeting_id": args.meeting_id, "lines": [
            {"line": ln.line, "text": ln.text} for ln in lines]}
        if not lines:
            result["note"] = "no lines in that range"
        return result
