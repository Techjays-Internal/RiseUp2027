"""Grounding rule: every source quote must appear in the transcript."""
import re

from standup_copilot.domain.entities.extraction import Extraction

_TRANSLATION = str.maketrans(
    {"‘": "'", "’": "'", "“": '"', "”": '"',
     "–": "-", "—": "-"}
)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().translate(_TRANSLATION)).strip()


def ungrounded_items(ex: Extraction, transcript: str) -> list[int]:
    haystack = normalize(transcript)
    return [
        i for i, item in enumerate(ex.items)
        if normalize(item.source_quote) not in haystack
    ]
