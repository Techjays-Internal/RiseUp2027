"""Validates the research agent's report: schema, and every citation is real.

It also rejects a contradiction: ``no_record`` set while the report cites meetings.
A citation is real when its meeting exists, its line exists, and its quote is an
exact substring of that line (case, whitespace and curly quotes normalised).
This is the guard that stops the agent inventing sources.
"""
from pydantic import ValidationError

from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.meeting_archive import MeetingArchiveReader
from standup_copilot.domain.rules.grounding import normalize

SUBMIT_REPORT_TOOL_NAME = "submit_report"
# Week 3 improvement 2: a report can't both cite meetings and say they hold nothing.
NO_RECORD_CONTRADICTION = (
    "no_record is true but the report cites meetings: set no_record to false when the "
    "meetings answer the question (even when the answer is 'no' or 'never'); use "
    "no_record only when they hold nothing on it")


class ReportValidator:
    def __init__(self, archive: MeetingArchiveReader,
                 report_type: type[ResearchReport] = ResearchReport) -> None:
        self._archive = archive
        self._type = report_type

    def schema(self) -> dict:
        schema = self._type.model_json_schema()
        schema.get("properties", {}).pop("question", None)
        if "required" in schema:
            schema["required"] = [r for r in schema["required"] if r != "question"]
        return schema

    def validate(self, raw: dict, question: str) -> tuple[ResearchReport | None, list[str]]:
        try:
            report = self._type.model_validate({**raw, "question": question})
        except ValidationError as e:
            return None, [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
        except Exception as e:  # noqa: BLE001 -- e.g. raw is not a mapping
            return None, [f"invalid report: {e}"]

        errors: list[str] = []
        if report.no_record and any(f.citations for f in report.findings):
            errors.append(NO_RECORD_CONTRADICTION)
        for fi, finding in enumerate(report.findings):
            for ci, citation in enumerate(finding.citations):
                problem = self._check(citation.meeting_id, citation.line, citation.quote)
                if problem:
                    errors.append(f"findings.{fi}.citations.{ci}: {problem}")
        if errors:
            return None, errors
        return report, []

    def _check(self, meeting_id: str, line: int, quote: str) -> str | None:
        try:
            lines = self._archive.read(meeting_id, line, line)
        except Exception as e:  # noqa: BLE001 -- report, never raise
            return f"could not be checked: {e}"
        if lines is None:
            return f"meeting '{meeting_id}' does not exist"
        if not lines:
            return f"meeting '{meeting_id}' has no line {line}"
        if normalize(quote) not in normalize(lines[0].text):
            return (f"quote not found on line {line} of {meeting_id}; "
                    f"that line says: {lines[0].text[:200]!r}")
        return None
