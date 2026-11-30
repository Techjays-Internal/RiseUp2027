"""Validates the agent's final answer: schema, grounding, tracker ids."""
from pydantic import ValidationError

from standup_copilot.domain.entities.extraction import Extraction
from standup_copilot.domain.repositories.tracker_repository import TrackerReader
from standup_copilot.domain.rules.grounding import ungrounded_items

SUBMIT_TOOL_NAME = "submit_extraction"


class SubmissionValidator:
    def __init__(self, reader: TrackerReader) -> None:
        self._reader = reader

    def schema(self) -> dict:
        return Extraction.model_json_schema()

    def validate(self, raw: dict, transcript: str) -> tuple[Extraction | None, list[str]]:
        try:
            extraction = Extraction.model_validate(raw)
        except ValidationError as e:
            return None, [f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()]
        except Exception as e:
            return None, [f"invalid submission: {e}"]

        errors = [
            f"item {i}: source_quote not found in transcript"
            for i in ungrounded_items(extraction, transcript)
        ]
        seen_ids: set[int] = set()
        for i, item in enumerate(extraction.items):
            if item.tracker_id is None:
                continue
            if item.tracker_id in seen_ids:  # one item may touch a tracker row once
                errors.append(f"item {i}: tracker_id {item.tracker_id} used more than once")
                continue
            seen_ids.add(item.tracker_id)
            try:
                found = self._reader.get(item.tracker_id)
            except Exception as e:
                errors.append(
                    f"item {i}: tracker_id {item.tracker_id} could not be checked: {e}"
                )
                continue
            if found is None:
                errors.append(f"item {i}: tracker_id {item.tracker_id} does not exist")
        if errors:
            return None, errors
        return extraction, []
