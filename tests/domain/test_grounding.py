from datetime import date

from standup_copilot.domain.entities.extraction import Extraction, ExtractedItem
from standup_copilot.domain.rules.grounding import ungrounded_items


def _ex(*quotes):
    return Extraction(
        meeting_date=date(2026, 12, 1),
        items=[
            ExtractedItem(type="blocker", summary="s", source_quote=q) for q in quotes
        ],
    )


def test_grounding_handles_curly_quotes_and_whitespace():
    transcript = "Dana said “I’ll ship  the API — by Friday”"
    assert ungrounded_items(_ex("I'll ship the API - by Friday"), transcript) == []


def test_grounding_flags_invented_quote():
    assert ungrounded_items(_ex("totally made up"), "Dana shipped the API") == [0]


def test_grounding_returns_only_bad_indexes():
    assert ungrounded_items(_ex("shipped", "nope"), "Dana shipped the API") == [1]
